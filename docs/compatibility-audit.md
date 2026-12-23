# Existing project compatibility audit

## Files inspected

- `ECGenius_Arduino_UNO_TFT_ULTRA_STABLE_V2.ino`
- `FINALESPCODE_c_copy_20261023114158.ino`

These source files were inspected in place. No firmware modifications have been made yet; the findings below should guide the smallest safe integration changes.

## Hardware and data flow found in source

The ESP32 owns the AD8232 acquisition and ECG processing. It reads ECG output on GPIO32, lead-off pins on GPIO34/35, and drives SDN on GPIO33. The Arduino Uno receives display data over hardware UART RX (D0) from ESP32 GPIO17 / TX2 with common ground. Both sides configure 115200 baud, 8N1. ESP32 `Serial2` uses RX GPIO16 and TX GPIO17. Acquisition is scheduled at 500 Hz using a 2,000 microsecond sample period. The Uno/TFT update path sends a decimated ECG line every 100 samples (5 Hz).

## Exact UART protocol

The ESP32 sends newline-terminated display packets in this format:

```text
ECG,<sampleCounter>,<filtered>,<bpm>,<quality>,<leadOff>
```

`sampleCounter` increments per 500 Hz sample; `filtered` is the main filtered ECG value; BPM is the current firmware estimate; quality is its 0–100 score; `leadOff` is `1` for lead off and `0` for connected. The Uno parser consumes the six fields and updates its waveform and status. Separate newline status records include `STATE=...`, `BPM=...`, `RR=...`, `QUALITY=...`, and `RHYTHM=...`. Its parser intentionally ignores unrecognized status lines. It updates its packet timeout only on ECG lines. UART protocol should be preserved.

## ECG processing found in ESP32 source

- ADC resolution: 12 bit; pin attenuation configured to `ADC_11db`.
- Acquisition timing: 500 Hz.
- Main ECG path: 50 Hz notch biquad followed by four configured biquad sections documented in source as a 0.5–40 Hz ECG band-pass.
- QRS path: three configured biquad sections documented as 5–20 Hz, then first difference, squaring, and a 38-sample moving window integration (76 ms).
- Detector: two-second learning window, adaptive signal/noise threshold, 3-sample local maximum, 280 ms refractory period, 300–2000 ms plausible RR bounds, and a nine-value median RR history. BPM is derived from median RR once enough accepted intervals are available. This is the source's implementation; no claim is made that it is a complete classical Pan–Tompkins implementation.
- Quality: every 250 processed samples, a heuristic score is computed from mean absolute filtered amplitude and mean absolute sample difference and constrained to 0–100. This score is not shown as clinically validated SQI.
- Lead-off and ADC saturation require 25 consecutive samples before the firmware latches the fault and resets processing.

## Wi-Fi protocol and current integration blocker

`USE_WIFI` is `0` in the supplied ESP32 source, so the hardware does not transmit to the backend until explicitly enabled. When enabled, the firmware uses station Wi-Fi and a raw TCP client to a configured IPv4 address on port `8080`. It writes one newline-terminated record per 500 Hz source sample:

```text
<sampleCounter>,<micros>,<rawADC>,<filtered>,<qrs>,<bpm>,<rr_ms>,<quality>,<leadOff>
```

This is **not HTTP** and cannot be consumed by a REST route. The backend now has an opt-in raw TCP listener (`TCP_INGEST_ENABLED=true`) that accepts this nine-field format, validates values, groups 100 source samples, persists each group and broadcasts it at 5 Hz. It stores raw, filtered and QRS arrays together. Backend receive time is used as the packet timestamp; ESP32 `micros()` is retained separately because it is relative to boot and wraps.

The TCP wire format has no authentication or encryption. Enable it only on a trusted, firewall-restricted network or behind a secure tunnel. Do not expose TCP port 8080 publicly. The firmware also contains Wi-Fi configuration values in source; rotate/replace any real credentials and avoid committing secrets.

## Reliability risk requiring careful firmware change

The optional `sendPythonPacket()` function is called in the 500 Hz loop. If Wi-Fi is disconnected, the loop can attempt a TCP connection; if connected, synchronous socket writes may block while the network is slow or unavailable. That could delay ECG sampling despite the comments saying Wi-Fi cannot stop processing. Keep Wi-Fi disabled for local acquisition tests. Before using Wi-Fi in a live session, add a bounded non-blocking queue/transport or move networking to a separate task/core, then measure loop timing and packet loss on hardware. Do not silently reduce the 500 Hz acquisition rate to accommodate network transport.

## Compatibility mapping

| Firmware field | Meaning | Backend record | UI |
|---|---|---|---|
| sequence / `sampleCounter` | 500 Hz sample index | `sequence_start`, `sequence`, `sequence_gaps` | packet number and loss metadata |
| `micros` | ESP32 boot-relative microseconds | first/last device micros | retained in packet metadata; not displayed as wall time |
| `rawADC` | raw ADC count | `raw_samples[]` | retained for review |
| `filtered` | main ECG filter output | `samples[]` | waveform |
| `qrs` | QRS branch/integrator value | `qrs_samples[]` | retained for review |
| `bpm` | firmware BPM estimate | `bpm` | BPM only when supplied |
| `rr_ms` | firmware median RR estimate | `rr_ms` | RR only when supplied |
| `quality` | firmware heuristic quality score | `sqi` | displayed as firmware quality, not diagnostic SQI |
| `leadOff` | 1=off, 0=connected | `lead_status` | lead status |

## Risks and requirements not satisfied yet

No physical hardware test has been performed. Actual Wi-Fi credentials, IP reachability, TCP reconnect behavior, and data quality need local bench testing. The existing frontend/backend did not exist in the workspace. Authentication, patient/doctor authorization, durable clinical session entities, production PostgreSQL/migrations, encryption, consent, audit logs, provider-backed AI, reports/PDF, and production deployment are still outstanding. The current platform must not be used for clinical decisions.
