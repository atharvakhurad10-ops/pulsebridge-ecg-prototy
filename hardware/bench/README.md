# Sensor-free wireless display test

This pair uses generated values only. It does not read the AD8232. Keep the electrode cable unplugged throughout. It replaces both existing sketches, so preserve your originals. Use only a classic ESP32 Dev Module and a classic Uno ATmega328P with the 320 x 240 MCUFRIEND shield.

1. Get the [verified firmware archive](https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53156314753/artifacts/18409075758) while signed in. Leave it zipped in Downloads. Use the full project from this branch with Python 3.11+, AVR Boards and the ESP32 toolchain installed.
2. Remove power and disconnect the battery and ESP32 TX jumper from Uno D0. Attach only the Uno by USB. Run **Flash-Bench.bat**, select UNO and enter its port. The uploader checks the signature and archive before asking to replace the sketch.
3. Power down. Disconnect the Uno. Attach only the ESP32 over USB and repeat with ESP32. For identification without writing, use `Flash-Bench.bat --check`.
4. With power off restore the one-way ESP32 GPIO17 TX to Uno D0 RX and shared ground. Leave Uno TX disconnected. Use the boards' supported power inputs. Never combine the external battery supply and programming USB. Keep all electrodes disconnected.
5. The ESP32 creates its own test network **PB-Bench**. The TFT shows a new key after each ESP32 reboot. Connect the laptop to that network, stay connected without internet, and open http://192.168.4.1/ . No local server, internet, or phone hotspot is required during the test.
6. Check 60 BPM / 1000 ms / 92%, 75 BPM / 800 ms / 88%, and 100 BPM / 600 ms / 96%. Each lasts 12 seconds. Enter one TFT sample number and its three values into the page. The web view keeps up to 120 received frames. A missing frame is unavailable. The comparison checks entered numbers and cannot prove what the TFT actually drew.

The trace is synthetic and uncalibrated. The web page uses the latest 1,500 generated samples. The TFT compresses them into 300 columns. Temporary Wi-Fi delays can offset refresh times. The page clears old readings after two seconds without a new frame. If the page is unavailable after a restart, reconnect using the new key.

Build from source with `python hardware/bench/generate.py out`. Use an empty output path. Compile out/BenchTFT for arduino:avr:uno and out/BenchESP for esp32:esp32:esp32. To test the browser logic use `node hardware/bench/test.cjs` from the project root.
