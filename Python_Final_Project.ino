#include <OneWire.h>
#include <DallasTemperature.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <esp_system.h>


constexpr int ONE_WIRE_BUS = 27; // D27 on ESP32 Feather V2

OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature sensors(&oneWire);

// Define OLED Paremeters
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);

String incomingLine = "";
String latestSummary = "Waiting for PC...";
unsigned long lastSampleMs = 0;
const unsigned long SAMPLE_INTERVAL_MS = 2000;
float latestTempC = DEVICE_DISCONNECTED_C;

void drawScreen(float tempC, String summary) {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setTextWrap(false);

  // Line 1: Live DS18B20 Temperature (y = 0)
  display.setCursor(0, 0);
  if (tempC != DEVICE_DISCONNECTED_C) {
    display.print("Temp: ");
    display.print(tempC, 2);
    display.print(" C");
  } 
  else {
    display.print("Temp: ERR");
  }

  // Subsequent lines: Split summary on '|' (starting at y = 14)
  int y = 16;
  int start = 0;
  int pipeIndex = summary.indexOf('|');

  while (pipeIndex != -1 && y <= 54) {
    String line = summary.substring(start, pipeIndex);
    line.trim();
    display.setCursor(0, y);
    display.print(line);
    y += 14;
    start = pipeIndex + 1;
    pipeIndex = summary.indexOf('|', start);
  }

  if (y <= 54) {
    String lastLine = summary.substring(start);
    lastLine.trim();
    if (lastLine.length() > 0) {
      display.setCursor(0, y);
      display.print(lastLine);
    }
  }

  display.display();
}


void setup() {
  Serial.begin(115200);
  // Inside setup(), right after Serial.begin(115200);
  Serial.print("Reset reason: ");
  Serial.println((int)esp_reset_reason());
  sensors.begin();
  sensors.setResolution(12); // Options: 9, 10, 11, or 12 bits

  if(!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)){
    for(;;){}
  }
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 0);
  display.println("OLED Ready");
  display.display();
}

void loop() {
  // Check for lines sent back
  while(Serial.available() > 0){
    char c = (char)Serial.read();
    if(c == '\n'){
      incomingLine.trim();
      if(incomingLine.length() > 0){
        latestSummary = incomingLine;
        drawScreen(latestTempC, latestSummary);
      }
      incomingLine = "";
    }
    else if(c != '\r'){
      incomingLine += c;
    }
  }

  // Periodically sample DS18B20 and refesh OLED
  unsigned long now = millis();
  if(now - lastSampleMs >= SAMPLE_INTERVAL_MS){
    lastSampleMs = now;
    sensors.requestTemperatures();
    float tempC = sensors.getTempCByIndex(0);
    latestTempC = tempC;

    if(tempC != DEVICE_DISCONNECTED_C){
      Serial.println(tempC, 4);
    }
    else{
      Serial.println("ERR");
    }
    drawScreen(tempC, latestSummary);
  }
  // sensors.requestTemperatures();
  // float tempC = sensors.getTempCByIndex(0);

  // if (tempC != DEVICE_DISCONNECTED_C) {
  //   Serial.println(tempC, 4); // Prints raw Celsius, e.g. 24.5000
  // } else {
  //   Serial.println("ERR");
  // }

  // delay(2000);
}