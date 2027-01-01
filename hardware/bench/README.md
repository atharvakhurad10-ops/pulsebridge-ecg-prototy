# Sensor-free wireless display test

This pair uses generated values only. It does not read the AD8232. Keep the electrode cable unplugged throughout. Each upload replaces the selected board's sketch. Use only a classic ESP32 Dev Module and a classic Uno ATmega328P with the 320 x 240 MCUFRIEND shield.

## Use the web dashboard while keeping internet access

**Already running the original PB-Bench simulator?** Update only the ESP32 with the matching ZIP and installer below. Keep the current Uno display sketch. The first simulator release only created its own Wi-Fi access point. A new ESP32 image adds the shared-network option. After this update, network changes need no IDE, source edits, or uploads.

### First setup

1. Turn on a trusted 2.4 GHz WPA2 router or hotspot with internet access. Leave its name unchanged. For the shared dashboard, it must allow devices on that network to reach each other.
2. Join **PB-Bench** using the 12 characters shown on the TFT, without spaces. The key changes after each ESP32 reboot. For uninterrupted laptop internet, use a separate phone or tablet for this step. If the phone provides the hotspot, use another device or switch the laptop briefly.
3. Open **http://192.168.4.1/** on that setup device. Under **Connect or change network**, enter the Wi-Fi name and password for the internet-connected router or hotspot. Choose **Connect ESP32**. Keep the setup device on PB-Bench even if it says no internet. Allow up to 25 seconds. If the setup connection drops while the radio switches channels, rejoin PB-Bench and reopen the page.
4. Once connected, copy the displayed numeric address and the device-specific .local address. The laptop can now stay on the internet-connected Wi-Fi. Open the displayed link on that laptop. Bookmark the .local link if supported. If name resolution fails, use the numeric link instead. The IP can change after reboot.
5. Compare a sample using the TFT number. Verify internet access separately. Connected means the ESP32 has a local address, not that your provider has internet service.

### Limits and recovery

- PB-Bench remains a local fallback. It does not forward internet traffic. The ESP32 retries its single saved network after loss. An unsuccessful replacement preserves the old profile.
- A network using 192.168.4.x conflicts with the setup network. Use another trusted network. If the page works on PB-Bench but not the shared network, check hotspot client isolation.
- Settings are available only through the PB-Bench address. Wi-Fi credentials are sent locally over HTTP on the protected setup network and saved in ESP32 flash. This build does not enable flash encryption. Use **Forget saved Wi-Fi** on the setup page before sharing the device. The TFT key controls access to the setup network, not individual logins. Anyone on the shared network who can reach the device can view the synthetic dashboard. No personal data should be entered or published.
- The board serves only the simulator dashboard. The laptop FastAPI application, session database and AI are separate.

## Firmware installation

1. Get the [verified firmware archive](https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53161720548/artifacts/18411225097) while signed in. Leave it zipped in Downloads. Use the full project from this branch with Python 3.11+, AVR Boards and the ESP32 toolchain installed.
2. **Skip the Uno upload if the simulator TFT is already working.** Remove power and disconnect the battery and ESP32 TX jumper from Uno D0. Attach only the Uno by USB. Run **Flash-Bench.bat**, select UNO and enter its port. The uploader checks the signature and archive before asking to replace the sketch.
3. Power down. Disconnect the Uno. Attach only the ESP32 over USB and repeat with ESP32. For identification without writing, use `Flash-Bench.bat --check`.
4. With power off restore the one-way ESP32 GPIO17 TX to Uno D0 RX and shared ground. Leave Uno TX disconnected. Use the boards' supported power inputs. Never combine the external battery supply and programming USB. Keep all electrodes disconnected.
5. The ESP32 creates its own test network **PB-Bench**. The TFT shows a new key after each ESP32 reboot. Connect the laptop to that network, stay connected without internet, and open http://192.168.4.1/ . No local server, internet, or phone hotspot is required during the test.
6. Check 60 BPM / 1000 ms / 92%, 75 BPM / 800 ms / 88%, and 100 BPM / 600 ms / 96%. Each lasts 12 seconds. Enter one TFT sample number and its three values into the page. The web view keeps up to 120 received frames. A missing frame is unavailable. The comparison checks entered numbers and cannot prove what the TFT actually drew.

The trace is synthetic and uncalibrated. The web page uses the latest 1,500 generated samples. The TFT compresses them into 300 columns. Temporary Wi-Fi delays can offset refresh times. The page clears old readings after two seconds without a new frame. If the page is unavailable after a restart, reconnect using the new key.

Build from source with `python hardware/bench/generate.py out`. Use an empty output path. Compile out/BenchTFT for arduino:avr:uno and out/BenchESP for esp32:esp32:esp32. To test the browser logic use `node hardware/bench/test.cjs` from the project root.
