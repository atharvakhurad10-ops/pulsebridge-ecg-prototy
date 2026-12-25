# PulseBridge ECG Prototype

PulseBridge is an educational ECG monitoring prototype built around an ESP32, an AD8232 single-lead ECG module, an Arduino TFT display, a FastAPI backend, and a React/TypeScript dashboard.

## Dashboard screenshot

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
- Windows launch and stop scripts for a local development setup.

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

Install Python 3, Node.js LTS, and Git first. Connect the ESP32 to the same 2.4 GHz Wi-Fi network as the computer. From PowerShell, run:

```powershell
& "$env:USERPROFILE\Downloads\ecg-platform-run\Start-PulseBridge.bat"
```

If the project is in another folder, open that folder in PowerShell and run `Start-PulseBridge.bat`.

The first launch creates a Python virtual environment and installs missing dependencies. It starts FastAPI on `127.0.0.1:8003`, starts Vite on `127.0.0.1:5173`, then opens the dashboard. The backend stores recordings in `backend/ecg-dev.sqlite3`. `Stop-PulseBridge.bat` makes a timestamped SQLite backup before stopping launcher-managed services. Remove an electrode and wait for the session to show **Completed** before stopping.

The app remains local to this computer. Do not expose it or TCP port 8080 to the public internet.

## Hardware setup

The firmware source is in [`hardware/ESP32_ECG_WebStream_Fixed.ino`](hardware/ESP32_ECG_WebStream_Fixed.ino). Upload the appropriate firmware to each board once; sketches run automatically when the boards power up. Re-upload only after changing firmware.

See the complete board-to-board and sensor pin map in [`hardware/wiring.md`](hardware/wiring.md). It covers the AD8232-to-ESP32 connections, ESP32-to-Uno UART, and the 2.4-inch MCUFRIEND_kbv TFT shield.

The ESP32 receives ECG data from the AD8232, sends display packets to the Arduino over UART, and can stream samples to the PC over Wi-Fi. USB powers/programs the boards; the dashboard feed uses Wi-Fi.

The ESP32 Wi-Fi name, password, backend IP, and TCP port are stored in `hardware/secrets.h`, which is intentionally ignored by Git. On a fresh clone, copy `hardware/secrets.example.h` to `hardware/secrets.h` and set your local values. Set the server IP to the computer's reachable address on the shared Wi-Fi, then upload the sketch again. The launcher checks whether that address matches an active IPv4 address and warns if it does not.

The current TCP packet format is documented in [`docs/compatibility-audit.md`](docs/compatibility-audit.md). The stream has no authentication or encryption. Restrict port 8080 to a trusted local network and firewall; never expose it publicly.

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

## Optional AI provider

AI is disabled by default. Copy `backend/.env.example` to `backend/.env` and configure a compatible provider. A local Ollama server can use the OpenAI-compatible chat-completions format. A hosted provider may incur charges; keep its API key in the backend `.env`, never in frontend files or source control.

The dashboard sends the current question and selected context to the configured provider. AI reports and legacy chat API requests without an explicit sharing setting include device context. Restart both frontend and backend after updating. Avoid adding patient names or identifying information. AI output is educational and may be wrong.

## Privacy and repository hygiene

The root `.gitignore` excludes local `.env` files, `hardware/secrets.h`, SQLite recordings and backups, logs, Python virtual environments, and frontend dependencies/build output. Review `git status --ignored` before publishing. Never commit real patient recordings, Wi-Fi passwords, provider keys, or device-specific network addresses.

## Current limitations

- Development build with SQLite, no patient/clinician authentication, role controls, or production audit trail.
- Single-lead ECG prototype and firmware-generated BPM/RR/quality values; no validated clinical classifier.
- Lead status, sample quality, and measurements may be wrong or missing; signal quality is a firmware heuristic.
- Wi-Fi TCP stream is unauthenticated and unencrypted.
- Hardware connections and results can vary by board, sensor, and wiring.

Use this repository for education and prototyping only, not clinical care.
