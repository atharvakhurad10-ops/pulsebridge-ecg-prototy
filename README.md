# PulseBridge ECG Prototype

PulseBridge is an educational ECG monitoring prototype built around an ESP32, an AD8232 single-lead ECG module, an Arduino TFT display, a FastAPI backend, and a React/TypeScript dashboard.

## PulseBridge Studio

**Start here for the simulator dashboard.** Use [the tested Windows package](https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53194429514/artifacts/18422613129) while signed in, or download the full branch. Extract the ZIP. The launcher and studio folder must stay together. The existing firmware and the earlier React and FastAPI project remain separate.

| Mode | How to open | What works |
| --- | --- | --- |
| Offline | Double-click `studio/PulseBridge-Studio.html` | Browser simulation, local classification, comparisons, journal, reports and snapshot import/export. |
| Laptop | Install Python 3.11+ on PATH and double-click `Open-Studio.bat` or run `python studio/serve.py` | All offline features plus local profiles and a local connection to PB-Bench. No dependency installation or IDE required. |
| Hosted | Deploy the private server described below | Simulation, server profiles and snapshot review in a web browser. No network access to private boards. |

### Continuous software checks

Extract the complete Studio ZIP, including the hardware folder. Install Python 3.11+ and Node.js 20+ on PATH. Double-click `Run-Tests.bat` or run `python -B studio/loop.py` from the project root. Open http://127.0.0.1:8977/ to see results, pause, resume or stop. Keep the runner console open. Each cycle waits 30 seconds after the last one completes. Use `--interval 60` for a longer delay or `--once` for a single terminal run. Restart manually after a reboot. History retains the last 60 cycles in memory.

The loop uses generated input, mocked PB-Bench responses and fresh temporary databases. It exercises the bench dashboard, 36 classifier windows, 10,000 signed samples and backend account boundaries each cycle. It never opens a physical device. GitHub Studio checks separately run the Chromium suite and host-compiled C++ tests on relevant changes.

### Polar H10 monitor

Use **Open-Polar.bat** on Windows with Python 3.11+ or run `python studio/serve.py --polar --port 8976`. Open http://127.0.0.1:8976/polar in a Bluetooth-enabled Chrome browser. The separate monitor can also be reached with **Polar H10** in a running Studio server. Standalone HTML does not include this feature.

**Direct mode** requires a Polar H10. Select **Connect H10** and choose the wearable in the browser picker. No account, Android app or ESP32 is needed for the laptop display. The H10 communicates wirelessly. Keep the AD8232 and all prototype electrodes disconnected. Stop before closing the tab.

**Phone to laptop** requires a private HTTPS Studio deployment reachable by both browsers. Localhost on a phone points to that phone. In Chrome on Android, sign in to the same private Studio profile as the laptop. Select **Polar H10** on each screen. On Android enable account relay before connecting the sensor and keep the tab in front. On desktop choose **Watch paired account**. All signed-in sessions of this account can receive the stream. The server uses a short in-memory buffer with a three-second validity window. No waveform is written to Studio profiles. Use a single server process. Host only in a trusted environment. Public hosting has not been set up.

**Optional display output** uses the separate [Polar display firmware](https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53169626422/artifacts/18414251270). Source sketches are under `hardware/polar`. PolarRelay targets an ESP32 Dev Module and PolarTFT targets an Uno with the 320×240 MCUFRIEND shield. These replace the simulator sketches only if deliberately flashed. Use the existing display UART link at 115200 baud. The ESP32 receives binary packets over USB serial and forwards them to the Uno. No analog inputs are used. Select **Link ESP32 display** on desktop Chrome and choose the relay port. The browser waits for the firmware signature before sending samples. Compare the sample number on both displays. The TFT uses 25 µV per pixel, one sample per column and clips the trace at the panel edges. Its time window differs from the browser. The USB status shows the sample number of the last completed browser write. The queue holds up to six packets including the active write. A full queue increments the skipped count. If the sample sequence jumps, the TFT clears its trace before drawing again. The serial path does not acknowledge drawing.

**Automated display check.** The Polar firmware workflow runs the browser encoder through both production sketches with mock serial ports and a mock display. It checks signed values, metric labels, invalid checksums, incomplete packets, gaps, 10,000 additional samples and clearing on timeout. The test exercises software behavior without measuring physical throughput.

**Limits.** ECG packets carry signed microvolts at 130 Hz. Heart rate and the latest RR interval come from separate Bluetooth heart-rate notifications. They are shown together at packet arrival without claiming beat-level synchronization. A dash means unavailable. Reconnect after a disconnect. The monitor has no simulator fallback, storage, AI inference, clinical analysis or diagnostic alerts. Protocol reference is the [Polar H10 feature guide](https://github.com/polarofficial/polar-ble-sdk/blob/master/documentation/products/PolarH10.md). This implementation uses browser Bluetooth, not the native mobile SDK. Browser tests use mock notifications. Physical BLE compatibility, latency, UART delivery and display timing remain to be measured.

### Try it without hardware

1. Start in **Signal monitor**. Freeze the trace and select two peaks to measure elapsed time. Freeze holds the waveform, numerical tiles and snapshot at the same sample. Resume returns to the newest available frame. Choose **Use example** then **Compare**. Change one number to see a mismatch.
2. Choose **Change source** and try noise, clipping, flat signal, drift and interference. Inspect the local classifier in **Signal analysis**.
3. Save two different snapshots and open **Recordings**. Compare frame averages, open a report, choose **Print / Save PDF**, or export CSV for metric rows and JSON for a full snapshot. Browser snapshots contain up to 120 metric frames and up to three seconds of waveform. CSV is not a raw ECG export. A report freezes the selected data while monitoring continues.
4. Guest work stays in browser storage. In laptop or hosted mode use **Sign in → Create account** for a separate workspace on that server. A local laptop account and a hosted account are separate. Move recordings with JSON export and import. Notes stay out of reports. Use fictional data only. The database and guest records are unencrypted at rest.
5. Wait for **Saved to profile** before closing. Sessions last eight hours. If two tabs conflict, export unsaved snapshots and copy pending notes before reloading. Each profile supports up to 50 snapshots and 1,000 notes subject to the 4 MB request limit. On Windows back up the database in `%LOCALAPPDATA%\PulseBridge` with Studio stopped. Sign out on shared computers.

### Replay a recorded ECG locally

Open **Recordings → Replay ECG file**. Try **Synthetic example → Play** first. For a de-identified recording, choose a CSV or text file with one numeric amplitude per line and an optional first line of `value`. Enter the sample rate from the recording metadata, then choose **Load → Play**. The file must have a uniform integer sample rate of 1–2,000 Hz, 2–500,000 samples and at most 4 MB. Timestamp columns, multiple channels and missing samples are rejected. Use the slider to seek. The five-second trace scales vertically to the visible samples.

Playback stays in the browser. Closing the dialog clears the loaded samples. The simulator continues separately. Its values and classifier results do not describe your file. Playback does not send data to boards, save it to profiles or support live sensor input.

### When ready for a bench test

Keep the electrode cable disconnected. The simulator generates all data. The existing PB-Bench direct firmware works without a new upload. For simultaneous internet follow [shared network setup](hardware/bench/README.md) with the matching upgraded firmware. On Windows, double-click `Open-Studio.bat` and open http://127.0.0.1:8978/start. Choose **TFT key**. Enter only the current 12 hexadecimal characters from the display and select **Join PB-Bench and open monitor**. Spaces are accepted. Each ESP32 reboot generates a new key. Studio passes the key to the local Windows WLAN service using a temporary profile. The site does not store it in the profile database. Never enter your home or hotspot password in this field.

Direct mode can interrupt internet access. With multiple Wi-Fi adapters, or if Windows declines the connection, join PB-Bench manually in Windows and click **Already connected? Check display**. The monitor switches from generated browser data only after receiving a valid simulator frame. To keep internet access, use the shared-network firmware and choose **Shared Wi-Fi** with the board's current LAN address. The Windows Wi-Fi controls are available only through the local server. The test loop link requires a running `Run-Tests.bat` session.

Start the laptop mode and keep its console open. On the same private network as the simulator choose **Change source**, **PB-Bench**, then enter the board's numeric IPv4 address. Direct mode uses 192.168.4.1. With shared Wi-Fi use the address shown during network setup. Keep the laptop connected to the same hotspot as the ESP32. The bridge verifies the simulator page marker and expected test sequence, not the physical board's identity. Local HTTP is unencrypted. Do not expose the bridge or ESP32 to the internet.

The local start page leaves the tiles blank until you connect or choose **Browser demo**. Once paired, the **TFT frame** panel follows the latest Wi-Fi frame. Its 300-column preview uses the same five-sample envelopes and vertical scaling as the Uno. The preview assumes uninterrupted drawing starting from sample one. The TFT sweep position can differ if the Uno started later or missed data.

Type the number next to **METRIC SAMPLE** into **Sample #** and choose **Show frame**. Studio holds the matching waveform, metrics and report from its last 120 received frames. Choose **Latest** to resume. A missing number stays unavailable. Restart or connection timeout clears the buffer. Enter the TFT sample number, BPM, RR and quality from one frame in **TFT comparison**. Missing frames remain unavailable. The TFT does not acknowledge what it drew. Compare the same sample ID, not refresh times. Compare at each of the three rates, then check that readings disappear after two seconds without a new frame. Record physical results separately from software checks.

### Model scope

The embedded neural network uses eight waveform features and two hidden layers (18 and 10 units). It scores six simulated signal patterns in three-second windows of 1,500 samples and abstains below a top score of 0.8. Scores are model outputs, not calibrated probabilities. The source quality value is scripted separately.

Training used 2,400 synthetic windows. The same generator with a different seed yielded 597 correct and 3 uncertain out of 600. A modified pulse shape yielded 582 correct, 11 uncertain and 7 incorrect out of 600. Only 88 of the 100 clean windows in this second set were recognized correctly. These are development checks with generated data. The model has no validation for medical use, disease prediction or treatment advice.

To reproduce training, install NumPy in a development environment and run `python studio/train.py`. It prints JSON containing weights, scaling and confusion matrices in label order, with an extra column for uncertain results. The browser already includes these parameters and performs inference offline.

### Private hosting

Use Docker Compose with a server and a domain pointing to it. Reserve ports 80 and 443 for Caddy. Caddy requires a shared entry password before individual Studio profiles can be created. Anyone with that password can register. Limit access to trusted testers. The hosted backend disables board access. The following commands run on the deployment host.

1. In the studio directory run `docker run --rm -it caddy:2-alpine caddy hash-password` and enter a new demo password when prompted.
2. Set STUDIO_DOMAIN to the bare site hostname and STUDIO_HASH to the resulting bcrypt hash in the deployment environment. Quote the hash with single quotes in a shell. Never put secrets in Git.
3. Run `docker compose config --quiet` then `docker compose up -d`. Open the HTTPS address and sign in as `studio` with the password. Verify that a signed-out browser requires authentication. Use `docker compose down` to stop the service. Back up the profiles volume while stopped. Removing that volume deletes all profiles.

### Tests

Run `python studio/test_bridge.py`. The Studio checks workflow also validates the Caddy configuration and runs Chromium tests at desktop and mobile widths, including simulated connection loss and recovery. The [preview archive](https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53194429514/artifacts/18422818047) contains desktop and mobile screenshots and the sample PDF from the tested build. GitHub Actions downloads expire. The source remains in the branch.

## Wireless simulator with no sensor input

Use [the separate bench instructions](hardware/bench/README.md) and **Flash-Bench.bat** for the generated TFT and Wi-Fi demonstration. This test runs its own web page on the ESP32. The device firmware below is a different pair.

## TFT waveform on the classic Uno

Use a bench simulator only. Keep all body leads disconnected. Download the project from **this branch** and use both matching firmware ZIPs below. The previous ESP32 firmware only sends numerical frames and will leave the plot empty.

The ESP32 filters at 500 Hz. Each complete group of five consecutive samples contributes a 10 ms column with its first, highest, lowest and last screen coordinates. The Uno updates a 300-column sweep directly on the 320 × 240 MCUFRIEND shield. This shows about three seconds of filtered data. The vertical scale is 8 filtered ADC counts per pixel, without millivolt calibration. Yellow marks the plot limits. The plot is a compressed preview. Use the laptop recording for the individual samples.

The new serial line is W followed by 8 uppercase hex digits for the last sample number, then 2 digits each for the first, top, bottom and last pixel offsets (0–100), then 2 digits for CRC-8 (polynomial 0x07, initial zero over the eight decoded bytes) and LF. The existing ECG numerical message is unchanged. Lost columns leave blank space. The trace clears after 250 ms without new trace packets. Numeric readings expire independently after 2 seconds. The metric sample ID refers to the numerical values, not the moving edge.

### Bench acceptance checks

1. Use the matching pair below. With a simulator, check the sweep without Wi-Fi first. Watch several passes for flicker, missing columns or spurious vertical lines on wrap. Confirm that a stable 60 BPM simulator input gives roughly three cycles per full sweep after startup.
2. Interrupt the simulated signal using the simulator's lead-off function. Confirm the trace and numbers clear and recover. Check the cadence and visible clipping at two more simulator rates.
3. Connect the receiver and compare numeric sample IDs across the two displays. Log discrepancies and missing IDs separately. The Uno has no acknowledgement channel.
4. For the host test, run `python hardware/test_trace.py` with a C++17 g++ compiler. This checks the firmware functions against simulated serial and graphics interfaces. Display refresh time, electrical behavior and the analog front end still need hardware testing.

## Match the TFT and dashboard

Update **both** boards using the matching pair below. Neither installer requires compiling on Windows. Use a bench ECG simulator only. Keep all body leads disconnected. Download the two ZIPs while signed in to GitHub and leave them zipped in Downloads.

1. **Classic ESP32 Dev Module** — [ESP32 firmware ZIP](https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53152514129/artifacts/18407501114). Connect the ESP32 alone. Run **Flash-ESP32.bat**, select its COM port, check the chip and type **FLASH** to replace the firmware.
2. **Classic Uno ATmega328P with MCUFRIEND TFT** — [Uno firmware ZIP](https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53152514119/artifacts/18407510639). With power removed, disconnect the ESP32 TX jumper from Uno D0. Connect the Uno alone. Run **Flash-Uno.bat**, select its COM port and type **FLASH UNO** after the signature check. Requires Python and the avrdude uploader from Arduino AVR Boards. Do not use this firmware on an Uno R4 or a different display.
3. Power down before reconnecting the UART as shown in [wiring](hardware/wiring.md). Start **Open-PulseBridge.bat** and pair the ESP32 if needed. Open **Live monitoring → Compare a TFT sample**. Enter the number shown after # on the Uno to retrieve that same frame from the last 120 received frames in the current session.

At each 100th sample the ESP32 sends the same sequence, one-decimal BPM, one-decimal RR in milliseconds and whole-number quality over UART and Wi-Fi. The Uno reads the complete line `ECG,sequence,filtered,bpm,quality,leadOff,rr`. It never estimates RR from BPM. Missing rates and intervals show dashes. The new Uno will request an ESP32 update if it receives the old six-field format. Compare equal sample numbers. Refresh times can differ, missing Wi-Fi frames cannot be recovered from the display and the one-way UART has no acknowledgement.

## Windows shortcut if the ESP32 compiler fails

For a **classic ESP32 Dev Module** only. Use a bench simulator and disconnect all body leads. Unplug the Uno USB and close any serial monitors before starting.

1. Extract the repository, then double-click **Flash-ESP32.bat**. Python 3.11+ and esptool 5 are required. The script uses the copy included with the installed Arduino ESP32 core if available. Otherwise run `python -m pip install "esptool>=5,<6"` once.
2. Enter the ESP32 port when prompted. The installer checks chip communication first. To check only, run `.\Flash-ESP32.bat --check` in PowerShell. This can reset the board but never writes firmware. If a restricted session denies the port, run the check from your normal desktop PowerShell window. The installer retries temporary access failures up to six times.
3. The installer opens the [GitHub firmware ZIP](https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53152514129/artifacts/18407501114) if needed. Sign in to GitHub and save it in Downloads without extracting it. If your downloads are elsewhere, drag the ZIP onto the batch file.
4. Check the chip identification and type **FLASH** only if you want to replace its firmware. If access is denied, close Arduino Serial Monitor and browser tabs using the port, reconnect the USB cable and check the port number again. After upload, run **Open-PulseBridge.bat** and choose ESP32 setup.

The installer checks the archive SHA-256 and compares its firmware source with your local sketch. It writes four images at the classic ESP32 offsets without a full-chip erase. [Build 9](https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53152514129) was built with Arduino ESP32 core 3.3.12. GitHub currently lists April 1, 2027 as the artifact expiry. Save a copy. If the source changes or that ZIP is unavailable, use the local build instructions below. The workflow also saves binaries for future firmware builds. The installer accepts only the pinned build.

## Quick start on a Windows laptop

**Use a bench ECG simulator. Keep the electrode cable disconnected from people.** This project has no verified electrical isolation or clinical validation.

1. Select **Code → Download ZIP**, extract everything and install [Python 3.11+](https://www.python.org/downloads/windows/) and [Node.js LTS](https://nodejs.org/). Enable Python on PATH. Internet access is needed for first-time dependency installation.
2. Double-click **Open-PulseBridge.bat**. Leave the window open. The launcher checks the server and opens [the device dashboard](http://127.0.0.1:8971/) in your desktop browser. A dash is expected before a fresh reading arrives.
3. **New board or old firmware?** Use the [one-time ESP32 installation](#connect-a-classic-esp32-dev-module) below. In Chrome or Edge, choose **Pair ESP32**, enter the network details and choose the ESP32 USB port. Never select the Uno display port.
4. On future visits, run **Open-PulseBridge.bat** and power the paired ESP32 on the same private Wi-Fi. The board looks for the receiver automatically. A new computer requires USB pairing. Powering the board alone cannot start a closed Windows application.

**No board?** After installing the dependencies, run **Show-Demo.bat** for a separate example recording. Its fixed 75 BPM is synthetic. Use **Ctrl+C** in the launcher window to stop either mode.

### Home router or phone hotspot

1. Connect the laptop to a trusted **2.4 GHz WPA2 Personal** network first. A phone can supply the hotspot. Enable 2.4 GHz or compatibility mode and allow devices to communicate. The classic ESP32 cannot join a 5 GHz-only network. This setup does not support captive portals, enterprise credentials or open networks.
2. From the extracted project folder run `.\Open-PulseBridge.bat` in PowerShell. For the new two-network support, install this firmware once using `.\Flash-ESP32.bat` or the local compiler with `.\Install-ESP32.bat` in a second window. Use the ESP32 data port, never the Uno port. If the board is already updated, skip installation.
3. With the dashboard running, open [ESP32 setup](http://127.0.0.1:8971/setup.html) in desktop Edge or Chrome. Choose the network, enter its password, then select the ESP32 port. Leave the address on Automatic unless a VPN or another adapter takes priority. Check for **Receiver connected**. Saving alone does not verify connectivity.
4. To add a second network, join it on the same laptop and repeat USB setup with its credentials. The newest SSID is primary, the previous distinct SSID is backup. Updating the same SSID replaces its password. If joining fails the board retries after about 20 seconds. If it joins but cannot find the receiver it tries the other profile after about 45 seconds. A working stream stays on its current network.
5. For subsequent **bench simulator** runs, use the board's supported USB power input from a PC or compatible supply. Power the Uno/TFT as required by the wiring guide. Keep all body leads disconnected. USB power from a PC or charger does not establish patient isolation. Start the launcher on the paired laptop. A phone hotspot alone does not run the app.

**Check synchronization.** The receiver link stays open during idle periods without creating fake readings. Use Live monitoring and the assistant's local strip to compare sample numbers. When you enable device sharing, the answer shows a frozen snapshot from question time. The ESP supplies BPM, RR and quality. A new answer can arrive after the TFT has changed. The display has no return channel to confirm which frame the Uno actually drew. Missing or stale frames are unavailable. History and reports describe saved measurements.

## Compare two recordings

Open **Session review** and select a finished recording A. Optionally choose B, switch between BPM, RR interval and signal quality, and move the inspection slider. Each series spans its own packet order. Points represent averages of up to the indicated number of packets. This is not synchronized time. Missing readings stay blank. Coverage measures sample numbering between the first and last recorded positions. Overlaps or missing indices make it unavailable.

In the simulation, compare the newest recording with the older example. The older example deliberately skips 100 samples and contains one constant packet. Both are synthetic. These checks cannot establish heart health.

**Explain A** shares source, recording status and technical counts with the configured AI provider on request. It excludes IDs, dates, waveform data and vital values. The local guide works without a provider. Exported JSON includes timestamps and measured trends. Keep it private.

### What the monitor shows

- The ESP32 calculates the rate once. The receiver publishes measurements at the same 100-sample boundaries used by the UART display. At 500 Hz this targets five updates per second. Bluetooth is not needed. Network delays and TFT refresh timing may differ.
- The live view accepts only fresh receiver events, ignores saved values on page load and clears readings when the session ends or data expires. Select a measurement for an explanation. Freeze pauses the trace while the live tiles keep updating.
- The laptop clock supplies the local date, time zone and greeting. English, Hindi and Marathi offline guides remain available without a model.
- If only **Arduino Uno** appears in Device Manager, the ESP32 is not yet available for pairing. Check the data cable and port. Resolve any USB errors before flashing. Inspect the bench setup with no body contact.

## Earlier dashboard screenshot

![PulseBridge dashboard overview](docs/images/dashboard-overview.jpg)

*Captured in standby with no ECG device connected; no patient readings are shown.*

## Project photos and interface

These photos show the assembled prototype and software screens. Live dashboard screenshots include development-session values for interface illustration; they are not clinical measurements or diagnostic results.

| Component | Photo |
| --- | --- |
| AD8232, ESP32, Arduino Uno, and TFT setup | ![PulseBridge hardware setup](docs/images/hardware-setup.jpg) |
| 2.4-inch TFT running ECGenius | ![ECGenius TFT display](docs/images/tft-display.jpg) |
| PulseBridge overview dashboard | ![PulseBridge dashboard overview](docs/images/dashboard-overview-live.png) |
| PulseBridge live ECG monitor | ![PulseBridge live monitor](docs/images/live-monitoring.png) |

See [hardware/wiring.md](hardware/wiring.md) for the AD8232-to-ESP32 pin map, ESP32-to-Uno UART connection, shared ground, and TFT shield notes.

> **Not for diagnosis or treatment.** This prototype is not clinically validated. It does not diagnose conditions or measure blood pressure. Do not use it to make medical decisions. Seek professional care for health concerns; severe symptoms require urgent local emergency care.

## Features

- ESP32 ECG acquisition and processing at 500 Hz.
- Optional ESP32-to-backend TCP streaming, with packet storage and WebSocket updates.
- Automatic recording sessions based on electrode lead status.
- Session history with CSV samples and SVG ECG diagrams.
- Patient-friendly AI chat and report explanations when a provider is configured.
- BPM reference guidance uses a broad adult resting reference and includes context cautions; it is not a diagnosis.
- Single-window Windows launcher and browser-based USB setup.

## Interactive dashboard

- Press Ctrl+K or Command+K to jump to a tool. The bell shows stream, packet, database and AI status. Settings lets you shorten the graph.
- On Overview or Live monitoring, choose a 1, 3, 5 or 10 second window. The actual duration depends on available packets. Freeze holds only the plot while live tiles and backend recording continue. Raw adds a second trace if supplied. Missing sample indices break the trace.
- Window CSV exports the displayed ADC channels and sample timing for the replay lab. It omits other firmware measurements. Keep it private and retain the simulated filename prefix when applicable.
- With no hardware, use Launch synthetic demo. The connection guide in the assistant also works without an AI provider.
- For provider chat, select simple, engineering or presentation mode. Ctrl+Enter sends a question. Device sharing and follow-up history start off. They are independent. Previously shared readings may appear in earlier answers. Turn both off for a question alone. Share latest device data uses the backend's most recent records, even when the display is frozen.
- The assistant retains up to 12 exchanges in the current view. Follow-ups send at most three prior questions with up to 1,500 characters of each answer. Clear chat or navigate away to discard the local conversation. This cannot delete data already delivered to a provider.

## Replay lab

Open **ECG sessions → Open replay lab** or open [frontend/public/replay.html](frontend/public/replay.html) directly in a browser after downloading the project. The standalone lab needs no server or hardware.

1. In the synthetic demo, inspect the shaded break near 3 seconds. The generator omits 100 indices at 500 Hz. Coverage measures the share of expected indices received between the first and last samples. It says nothing about clinical signal quality.
2. Click two successive filtered peaks (near 0.26 and 1.06 seconds) to measure about 800 ms. Zoom to a one-second window for finer placement. Marks snap to samples. The time difference includes any gaps between marks.
3. Toggle raw data to inspect noise. Play at 0.25× to 4×, or drag the slider to move the window. Playback stops when the last sample is visible. Select a shorter window if the recording already fits.
4. For a saved recording, use **View graph → CSV samples**, then **Open session CSV** in the lab. Use an unchanged PulseBridge export up to 16 MiB with strictly increasing timestamps and indices. Files stay in browser memory. **Save trace PNG** downloads the visible plot, which may contain sensitive data. Keep exports private.

## Start on Windows

Use the complete repository. Install Python 3.11+ and Node.js LTS. Double-click **Open-PulseBridge.bat**. On first use, the launcher installs dependencies and builds the local dashboard. Keep the window open. The generated web files are temporary and are rebuilt on startup. Open http://127.0.0.1:8971/ in Chrome or Edge if the browser does not appear.

To stop, wait for the session to finish, then press Ctrl+C in the launcher. Device-mode recordings stay in %LOCALAPPDATA%\PulseBridge\recordings.sqlite3. Old backend/ecg-dev.sqlite3 files are left in place. Back up that file after shutdown before replacing the project. The older Stop script applies only to the previous two-service launcher.

## Connect a classic ESP32 Dev Module

1. Disconnect electrodes and use a USB data cable. Install Arduino CLI with the Espressif esp32 core, or Arduino IDE 2 with that core already installed. You do not need to open the IDE. Close other serial monitors.
2. Run **Install-ESP32.bat** once. Check the COM port and board type before confirming the firmware replacement. The installer targets esp32:esp32:esp32 only. If compilation fails, nothing is flashed. The Uno needs its separate update above.
3. On the same laptop, open **ESP32 setup** in the dashboard. Enter a trusted 2.4 GHz network name and password, then select the correct serial port. The browser waits for PulseBridge firmware before sending the profile directly over USB. The board stores the profile in flash. USB setup is separate from recording.
4. The laptop must be reachable from the board on the same private network. The dashboard shows the TCP connection separately from recording. A successful save alone does not confirm association. To change networks or pair another computer, repeat step 3. Use **Forget both networks and laptop** before transferring it.

Each installation creates a private %LOCALAPPDATA%\PulseBridge\.pulsebridge-key. Keep it out of Git. If it is lost, pair over USB again. The board tries the previous address and a local broadcast on UDP 38081. It checks a keyed reply from the receiver before opening TCP 8080. DHCP address changes normally need no intervention. Guest isolation, firewall rules, a VPN or blocked broadcasts can prevent discovery. Try pairing again on the same network. Do not forward ports to the internet. The TCP sample stream itself remains unencrypted and does not authenticate senders. Use only a trusted private network.

The sketch no longer reads hardware/secrets.h. Existing firmware must be replaced once. The new launcher serves the setup page and API together. The split development servers below are for developers and do not provide the same USB pairing origin.

## Manual development setup

### Backend

```powershell
cd backend
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Set `TCP_INGEST_ENABLED=true` in `backend/.env` when using ESP32 TCP streaming, then start:

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8003
```

API health: `http://127.0.0.1:8003/api/v1/health`. Interactive API docs: `http://127.0.0.1:8003/docs`.

### Frontend

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://localhost:5173/`.

## Built-in assistant and optional Ollama

**Health assistant → Built-in guide only** runs without an AI service. The guide uses a small supervised nearest-neighbour text classifier. It fits TF-IDF word and character features to 92 original labeled questions in nine categories when first used. The examples and training code are in [guide.py](backend/app/ai/guide.py). The guide retrieves short English, Hindi and Marathi explanations and declines uncertain matches. Its topics cover ECG basics, BPM and RR, signal quality, sampling, ADC filtering, pairing, replay, the demo and local time.

The classifier only routes text questions. It does not learn from your chat history, analyze ECGs or detect medical emergencies. Keyword notices cannot recognize every symptom. Never wait for this app in an emergency.

With Ollama available, full chat uses Gemma's existing weights. The local adapter calls the native loopback chat endpoint directly, disables thinking, uses CPU inference and keeps the model warm for ten minutes. On a failed or incomplete answer, PulseBridge labels its fallback as the built-in guide. Saved reports format measurements locally and request only a short educational explanation using the source, sampling rate and duration. A local summary remains available if inference fails.

### Model setup

Offline explanations work immediately. For optional local chat and report generation, install [Ollama](https://ollama.com/) on the laptop and run `ollama pull gemma4:e2b` once if you want that model. The download uses disk space and network data. The Windows launcher detects Ollama and attempts to start a loopback-only server. The model list check confirms availability, not successful inference.

To use an existing model, copy backend/.env.example to backend/.env, set AI_ENABLED=true and AI_MODEL to its exact installed name. Keep any provider keys on the backend. A hosted provider may charge for requests.

Full chat may send the current question, laptop time and selected context to the configured provider. Conversation history and device context default to off. Generating a report includes a snapshot from the latest recording. Restart both frontend and backend after updating. Avoid adding patient names or identifying information. AI output is educational and may be wrong.

## Privacy and repository hygiene

The root `.gitignore` excludes local `.env` files, `hardware/secrets.h`, SQLite recordings and backups, logs, Python virtual environments, and frontend dependencies/build output. Review `git status --ignored` before publishing. Never commit real patient recordings, Wi-Fi passwords, provider keys, or device-specific network addresses.

## Current limitations

- Development build with SQLite, no patient/clinician authentication, role controls, or production audit trail.
- Single-lead ECG prototype and firmware-generated BPM/RR/quality values; no validated clinical classifier.
- Lead status, sample quality, and measurements may be wrong or missing; signal quality is a firmware heuristic.
- Wi-Fi TCP stream is unauthenticated and unencrypted.
- Hardware connections and results can vary by board, sensor, and wiring.

Use this repository for education and prototyping only, not clinical care.
