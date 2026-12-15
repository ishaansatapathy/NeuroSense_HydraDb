/*
 * ==========================================================================
 *  ESP32 Rehab Glove: flex sensors in, feedback out
 * ==========================================================================
 *
 *  IN  : up to 5 flex sensors (one per finger), read on ADC1 pins and sent to the
 *        laptop over USB serial (115200 baud), 20 times a second, as one line:
 *            F,<pin34>,<pin35>,<pin32>,<pin33>,<pin39>
 *        Values are 0..4095 (12-bit). Unconnected pins float: ignore them.
 *
 *  OUT : single-character commands from the laptop
 *            '0' off   '1' moderate (~55%)   '2' strong (100%)
 *        drive the onboard LED (GPIO 2) and, if fitted, a vibration motor (GPIO 18).
 *
 *  Wiring, per flex sensor (a voltage divider):
 *      3V3 ── flex sensor ──┬── GPIO 34 (or 35 / 32 / 33 / 39)
 *                           └── resistor (10k–47k) ── GND
 *  Bending the sensor raises its resistance, so the reading falls as the finger bends.
 *  ADC1 pins only: ADC2 pins stop working when WiFi is on.
 *
 *  Board package: esp32:esp32 2.0.x (uses ledcSetup / ledcAttachPin).
 * ==========================================================================
 */

const int LED_PIN   = 2;    // onboard LED on most ESP32 DevKit boards
const int MOTOR_PIN = 18;   // optional vibration motor (through a transistor or driver)

const int FLEX_PINS[] = {34, 35, 32, 33, 39};
const int N_FLEX = sizeof(FLEX_PINS) / sizeof(FLEX_PINS[0]);

const int CH_MOTOR = 0;
const int CH_LED   = 1;
const int PWM_FREQ = 5000;
const int PWM_RES  = 8;     // duty 0..255

const int LEVEL_OFF = 0, LEVEL_MODERATE = 140, LEVEL_STRONG = 255;
const unsigned long SEND_EVERY_MS = 50;   // 20 Hz
const int SAMPLES = 8;                    // averaged per reading to calm ADC noise

unsigned long lastSend = 0;

void setOutput(int duty) {
  ledcWrite(CH_MOTOR, duty);
  ledcWrite(CH_LED, duty);
}

int readFlex(int pin) {
  long sum = 0;
  for (int i = 0; i < SAMPLES; i++) sum += analogRead(pin);
  return (int)(sum / SAMPLES);
}

void setup() {
  ledcSetup(CH_MOTOR, PWM_FREQ, PWM_RES);
  ledcAttachPin(MOTOR_PIN, CH_MOTOR);
  ledcSetup(CH_LED, PWM_FREQ, PWM_RES);
  ledcAttachPin(LED_PIN, CH_LED);
  setOutput(LEVEL_OFF);

  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);   // full 0..3.3 V range

  Serial.begin(115200);

  // Three blinks: the board is alive and running this firmware.
  for (int i = 0; i < 3; i++) {
    setOutput(LEVEL_STRONG); delay(150);
    setOutput(LEVEL_OFF);    delay(150);
  }
  Serial.println("ESP32 Rehab Glove ready. Flex pins: 34,35,32,33,39");
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '2')      setOutput(LEVEL_STRONG);
    else if (c == '1') setOutput(LEVEL_MODERATE);
    else if (c == '0') setOutput(LEVEL_OFF);
    // anything else (newlines etc.) is ignored
  }

  unsigned long now = millis();
  if (now - lastSend >= SEND_EVERY_MS) {
    lastSend = now;
    Serial.print("F");
    for (int i = 0; i < N_FLEX; i++) {
      Serial.print(',');
      Serial.print(readFlex(FLEX_PINS[i]));
    }
    Serial.println();
  }
}
