
import serial
import time

print("Opening COM5...")

ser = serial.Serial(
    port="COM5",
    baudrate=115200,
    timeout=5,
    dsrdtr=False,
    rtscts=False
)

# Explicitly disable control signals
ser.dtr = False
ser.rts = False

print("Serial connection opened.")

time.sleep(3)

print("Reading serial data...")

for i in range(15):
    raw = ser.readline()
    print(f"Received: {raw!r}")

ser.close()
