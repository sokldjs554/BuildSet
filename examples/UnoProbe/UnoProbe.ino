// UNO R3, only this USB-powered passive divider, no external sources.
// Connect after upload with USB disconnected. A1 = upper resistor end,
// A0 = tap, A2 = lower resistor end. All pins are high-impedance inputs.
#include <Arduino.h>

void setup() {
  pinMode(A0, INPUT);
  pinMode(A1, INPUT);
  pinMode(A2, INPUT);
  analogReference(DEFAULT);
  Serial.begin(9600);
}

float samplePin(uint8_t pin) {
  analogRead(pin);  // discard first sample after switching channels
  delay(2);
  unsigned long sum = 0;
  for (byte i = 0; i < 32; ++i) {
    sum += analogRead(pin);
    delay(2);
  }
  return sum / 32.0f;
}

void loop() {
  const float tap = samplePin(A0);
  const float top = samplePin(A1);
  const float bottom = samplePin(A2);
  Serial.print(F("A0="));
  Serial.print(tap, 2);
  Serial.print(F(" A1="));
  Serial.print(top, 2);
  Serial.print(F(" A2="));
  Serial.println(bottom, 2);
  delay(780);
}
