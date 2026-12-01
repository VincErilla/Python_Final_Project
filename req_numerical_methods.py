
import csv
import math
import time
from datetime import datetime
import matplotlib.pyplot as plt


REQUIRED_COLUMNS = {"timestamp", "sensor_id", "temperature_c"}


def load_csv(filename):
    """Load and validate temperature measurements from a CSV file."""

    records = []
    errors = []

    try:
        with open(filename, "r", newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)

            if not reader.fieldnames:
                raise ValueError("CSV file is empty or has no header.")

            missing = REQUIRED_COLUMNS - set(reader.fieldnames)

            if missing:
                raise ValueError(
                    f"Missing required columns: {', '.join(sorted(missing))}"
                )

            for row_number, row in enumerate(reader, start=2):
                try:
                    timestamp_text = row["timestamp"].strip()
                    sensor_id = row["sensor_id"].strip()
                    temperature = float(row["temperature_c"])

                    if not timestamp_text:
                        raise ValueError("Missing timestamp.")

                    if not sensor_id:
                        raise ValueError("Missing sensor identifier.")

                    if not math.isfinite(temperature):
                        raise ValueError("Temperature must be finite.")

                    # Parse ISO 8601 timestamps.
                    timestamp = datetime.fromisoformat(
                        timestamp_text.replace("Z", "+00:00")
                    )

                    # Convert timestamp to seconds.
                    timestamp_seconds = timestamp.timestamp()

                    records.append({
                        "timestamp": timestamp_seconds,
                        "sensor_id": sensor_id,
                        "temperature": temperature
                    })

                except (ValueError, TypeError, AttributeError) as err:
                    errors.append(f"Row {row_number}: {err}")

    except FileNotFoundError:
        raise ValueError(f"Could not find CSV file: {filename}")

    except OSError as err:
        raise ValueError(f"Could not read CSV file: {err}")

    print(f"\nValid measurements loaded: {len(records)}")

    if errors:
        print(f"Invalid rows skipped: {len(errors)}")
        for error in errors:
            print(error)

    if not records:
        raise ValueError("No valid measurements were found.")

    return records


def select_sensor(records):
    """Allow the user to select a sensor."""

    sensor_ids = sorted(set(record["sensor_id"] for record in records))

    print("\nAvailable Sensors:")
    for sensor in sensor_ids:
        count = sum(r["sensor_id"] == sensor for r in records)
        print(f"{sensor}: {count} valid measurements")

    while True:
        selected = input("\nEnter sensor ID: ").strip()

        if selected in sensor_ids:
            break

        print("Invalid sensor ID. Please try again.")

    selected_records = [
        r for r in records if r["sensor_id"] == selected
    ]

    selected_records.sort(key=lambda r: r["timestamp"])

    # Remove duplicate timestamps because spline interpolation requires increasing time values.
    unique_records = []
    for record in selected_records:
        if (unique_records and
                record["timestamp"] == unique_records[-1]["timestamp"]):
            print("Duplicate timestamp skipped:", record["timestamp"])
            continue

        unique_records.append(record)

    if len(unique_records) < 20:
        raise ValueError(
            f"Sensor {selected} has fewer than 20 valid measurements."
        )

    # Convert timestamps to elapsed seconds.
    start_time = unique_records[0]["timestamp"]

    for record in unique_records:
        record["elapsed"] = record["timestamp"] - start_time

    return selected, unique_records


def select_window(records):
    """Select an optional elapsed-time measurement window."""

    first = records[0]["elapsed"]
    last = records[-1]["elapsed"]

    print(f"\nAvailable time range: {first:.2f} to {last:.2f} seconds")
    print("Enter a time range or press Enter to use all measurements.")

    start_input = input("Window start (seconds): ").strip()
    end_input = input("Window end (seconds): ").strip()

    if not start_input and not end_input:
        return records

    try:
        start = float(start_input) if start_input else first
        end = float(end_input) if end_input else last
    except ValueError:
        raise ValueError("Window boundaries must be numeric.")

    if not math.isfinite(start) or not math.isfinite(end):
        raise ValueError("Window boundaries must be finite.")

    if start >= end:
        raise ValueError("Window start must be before window end.")

    window = [
        r for r in records
        if start <= r["elapsed"] <= end
    ]

    if len(window) < 20:
        raise ValueError(
            f"The selected window contains only {len(window)} "
            "valid measurements. At least 20 are required."
        )

    return window


def linear_reg(time_values, temperature):
    """Calculate slope, intercept, and R-squared."""

    n = len(time_values)

    if n != len(temperature) or n < 20:
        raise ValueError("Regression requires at least 20 matching samples.")

    t_avg = sum(time_values) / n
    temp_avg = sum(temperature) / n

    numerator = 0
    denominator = 0

    for i in range(n):
        numerator += (
            (time_values[i] - t_avg) *
            (temperature[i] - temp_avg)
        )

        denominator += (time_values[i] - t_avg) ** 2

    if denominator == 0:
        raise ValueError("All time values are identical.")

    slope = numerator / denominator
    intercept = temp_avg - slope * t_avg

    residual_SS = 0
    total_SS = 0

    for i in range(n):
        predicted = slope * time_values[i] + intercept

        residual_SS += (temperature[i] - predicted) ** 2
        total_SS += (temperature[i] - temp_avg) ** 2

    if total_SS == 0:
        r_squared = 1 if residual_SS == 0 else 0
    else:
        r_squared = 1 - residual_SS / total_SS

    return slope, intercept, r_squared


def tridiagonal(lower, diagonal, upper, rhs):
    """Solve a tridiagonal system using the Thomas algorithm."""

    n = len(diagonal)

    d = diagonal.copy()
    r = rhs.copy()
    u = upper.copy()
    l = lower.copy()

    # Forward elimination
    for i in range(1, n):
        if d[i - 1] == 0:
            raise ValueError("Zero pivot in tridiagonal system.")

        factor = l[i] / d[i - 1]

        d[i] -= factor * u[i - 1]
        r[i] -= factor * r[i - 1]

    if d[n - 1] == 0:
        raise ValueError("Zero pivot in tridiagonal system.")

    # Back substitution
    solution = [0.0] * n

    solution[n - 1] = r[n - 1] / d[n - 1]

    for i in range(n - 2, -1, -1):
        if d[i] == 0:
            raise ValueError("Zero pivot in tridiagonal system.")

        solution[i] = (
            r[i] - u[i] * solution[i + 1]
        ) / d[i]

    return solution


def spline_coefficients(time_values, temperature):
    """Calculate natural cubic spline coefficients."""

    n = len(time_values)

    if n < 20 or n != len(temperature):
        raise ValueError("Spline requires at least 20 matching samples.")

    if any(
        time_values[i] >= time_values[i + 1]
        for i in range(n - 1)
    ):
        raise ValueError("Time values must be strictly increasing.")

    h = [
        time_values[i + 1] - time_values[i]
        for i in range(n - 1)
    ]

    # Natural boundary conditions: M[0] = M[n-1] = 0
    M = [0.0] * n

    size = n - 2

    lower = [0.0] * size
    diagonal = [0.0] * size
    upper = [0.0] * size
    rhs = [0.0] * size

    # Construct the tridiagonal system.
    for i in range(1, n - 1):
        k = i - 1

        lower[k] = h[i - 1]
        diagonal[k] = 2 * (h[i - 1] + h[i])
        upper[k] = h[i]

        rhs[k] = 6 * (
            (temperature[i + 1] - temperature[i]) / h[i]
            - (temperature[i] - temperature[i - 1]) / h[i - 1]
        )

    interior = tridiagonal(lower, diagonal, upper, rhs)

    for i in range(1, n - 1):
        M[i] = interior[i - 1]

    # Calculate polynomial coefficients for every interval.
    coefficients = []

    for i in range(n - 1):
        a = temperature[i]

        b = (
            (temperature[i + 1] - temperature[i]) / h[i]
            - h[i] * (2 * M[i] + M[i + 1]) / 6
        )

        c = M[i] / 2

        d = (M[i + 1] - M[i]) / (6 * h[i])

        coefficients.append((a, b, c, d))

    return coefficients


def evaluate_spline(time_values, coefficients, query_time):
    """Evaluate the spline at a selected time."""

    if not time_values[0] <= query_time <= time_values[-1]:
        raise ValueError(
            "Query time must be inside the recorded time interval."
        )

    i = len(time_values) - 2

    for j in range(len(time_values) - 1):
        if time_values[j] <= query_time <= time_values[j + 1]:
            i = j
            break

    a, b, c, d = coefficients[i]

    u = query_time - time_values[i]

    return a + b * u + c * u**2 + d * u**3


def bisection(slope, intercept, start_time, target_temp,
            tolerance=1.0, max_steps=100):
    """Find a future threshold crossing using bisection."""

    if tolerance <= 0:
        raise ValueError("Tolerance must be positive.")

    if slope == 0:
        raise ValueError("Regression slope is zero.")

    def f(t):
        return slope * t + intercept - target_temp

    # Start at the last measured time.
    a = start_time
    f_a = f(a)

    if f_a == 0:
        return a

    # A future crossing requires the model to move toward zero.
    if slope * f_a >= 0:
        raise ValueError(
            "Regression model does not predict a future crossing."
        )

    # Expand the upper endpoint into the future.
    step = 10.0
    b = a + step
    f_b = f(b)

    steps = 0

    while f_a * f_b > 0 and steps < max_steps:
        step *= 2
        b = a + step
        f_b = f(b)
        steps += 1

    if f_a * f_b > 0:
        raise ValueError("Could not find a valid future bracket.")

    # Bisection iterations.
    low = a
    high = b

    for _ in range(max_steps):
        midpoint = (low + high) / 2
        f_mid = f(midpoint)

        if f_mid == 0:
            return midpoint

        if f(low) * f_mid < 0:
            high = midpoint
        else:
            low = midpoint

        if high - low <= tolerance:
            return (low + high) / 2

    raise ValueError("Bisection did not reach the required tolerance.")


def observed_crossing(all_records, target_temp, predicted_time, window_end):
    """Find observed crossing intervals after the analysis window / predicted time."""
    later_records = [r for r in all_records if r["elapsed"] >= window_end]
    if len(later_records) < 2:
        print("\nNo post-window measurements available to verify an observed crossing.")
        return

    candidates = []
    for i in range(len(later_records) - 1):
        t1 = later_records[i]["elapsed"]
        t2 = later_records[i + 1]["elapsed"]
        temp1 = later_records[i]["temperature"]
        temp2 = later_records[i + 1]["temperature"]

        if (temp1 - target_temp) * (temp2 - target_temp) <= 0 and temp1 != temp2:
            # Linear interpolation within the bracketing interval
            frac = (target_temp - temp1) / (temp2 - temp1)
            crossing_t = t1 + frac * (t2 - t1)
            # if crossing_t >= predicted_time - 1e-9 or t2 >= predicted_time: Commented, because we want to find the closest observed crossing, not just those after predicted_time
            candidates.append((t1, t2, crossing_t))

    if not candidates:
        print("\nNo observed threshold-crossing interval found after the window.")
        return

    t1, t2, observed_time = min(
        candidates, key=lambda item: abs(item[2] - predicted_time)
    )
    difference = abs(predicted_time - observed_time)

    print("\nObserved Crossing Results:")
    print("--------------------------")
    print(f"Observed crossing interval: {t1:.2f} to {t2:.2f} seconds")
    print(f"Estimated observed crossing time: {observed_time:.2f} seconds")
    print(f"Predicted crossing time: {predicted_time:.2f} seconds")
    print(f"Absolute time difference: {difference:.2f} seconds")


def plot_temperature(sensor_id, records):
    time_values = [r["elapsed"] for r in records]
    temperature = [r["temperature"] for r in records]

    plt.figure(figsize=(10, 5))

    plt.plot(
        time_values,
        temperature,
        marker="o",
        linestyle="-",
        label="Measured Temperature"
    )

    plt.xlabel("Elapsed Time (seconds)")
    plt.ylabel("Temperature (°C)")
    plt.title(f"Temperature vs. Time - Sensor {sensor_id}")
    plt.grid(True)
    plt.legend()
    plt.tight_layout()
    plt.show()



def main():

    filename = input("Enter CSV filename: ").strip()

    try:
        records = load_csv(filename)

        sensor_id, sensor_records = select_sensor(records)

        # Select the analysis window.
        window = select_window(sensor_records)

        time_values = [r["elapsed"] for r in window]
        temperature = [r["temperature"] for r in window]

        print(f"\nAnalyzing Sensor: {sensor_id}")
        print(f"Valid samples in window: {len(window)}")

        # Plot the measurement window.
        plot_temperature(sensor_id, window)

        # Linear regression.
        slope, intercept, r2 = linear_reg(
            time_values, temperature
        )

        print("\nLinear Regression Results:")
        print("--------------------------")
        print(f"Equation: T(t) = {slope:.6f}t + {intercept:.6f}")
        print(f"Slope: {slope:.6f} °C/s")
        print(f"Intercept: {intercept:.6f} °C")
        print(f"R-squared: {r2:.6f}")

        # Cubic spline interpolation.
        coefficients = spline_coefficients(
            time_values, temperature
        )

        query_time = float(
            input("\nEnter interpolation time (seconds): ")
        )

        estimated_temp = evaluate_spline(
            time_values, coefficients, query_time
        )

        print("\nCubic Spline Results:")
        print("---------------------")
        print(f"Estimated temperature at {query_time:.2f}s: " f"{estimated_temp:.3f} °C")

        # Bisection prediction.
        target_temp = float(
            input("\nEnter target temperature (°C): ")
        )

        try:
            predicted_time = bisection(
                slope,
                intercept,
                time_values[-1],
                target_temp,
                tolerance=1.0
            )

            print("\nBisection Results:")
            print("------------------")
            print(f"Target temperature: {target_temp:.2f} °C")
            print(f"Predicted crossing time: {predicted_time:.2f} seconds")

            # Use the complete selected sensor dataset,
            # including measurements outside the analysis window.
            observed_crossing(
                sensor_records,
                target_temp,
                predicted_time,
                time_values[-1]
            )

        except ValueError as err:
            print(f"\nBisection prediction unavailable: {err}")

    except (ValueError, OSError) as err:
        print(f"\nProgram error: {err}")


if __name__ == "__main__":
    main()
