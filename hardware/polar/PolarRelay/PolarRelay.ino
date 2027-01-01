// Display-only USB to UART bridge. No analog input, networking or storage.
void setup() {
  Serial.begin(115200);
  Serial2.begin(115200, SERIAL_8N1, 16, 17);
}
void loop() {
  static uint32_t last;
  if (millis()-last>=750) {
    Serial.println("PB-H10-DISPLAY-1");
    last=millis();
  }
  while (Serial.available()) Serial2.write((uint8_t)Serial.read());
  delay(1);
}