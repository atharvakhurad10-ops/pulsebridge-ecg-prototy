# Legacy ECG hardware wiring

> This shared-ground reference is separate from the isolated UART bench concept. Do not combine the wiring plans. Studio requires no sensor or body connection. Keep electrodes disconnected. Neither design is verified for human use.

This guide documents the connections used by the project firmware: an AD8232 single-lead ECG module, an ESP32 Dev Module, an Arduino Uno, and a 2.4-inch MCUFRIEND_kbv TFT shield.

## AD8232 to ESP32

| AD8232 pin | ESP32 Dev Module | Purpose |
| --- | --- | --- |
| GND | GND | Shared ground |
| 3.3V | 3V3 | Sensor power |
| OUTPUT | GPIO32 | ECG analog input |
| LO+ | GPIO34 | Lead-off input |
| LO- | GPIO35 | Lead-off input |
| SDN | GPIO33 | Sensor shutdown control; firmware drives this high |

Connect the electrode cable to the AD8232 pads marked on the module. Follow the labels for the supplied electrode cable and the module documentation.

## ESP32 to Arduino Uno

| ESP32 | Arduino Uno | Notes |
| --- | --- | --- |
| GPIO17 / TX2 | D0 / RX | One-way display data at 115200 baud, 8-N-1 |
| GND | GND | Required common ground |
| GPIO16 / RX2 | Leave disconnected | The display stream is one-way; do not connect the Uno's 5V TX signal directly to an ESP32 input |

The ESP32 sends display packets from GPIO17. The Uno's D0/RX pin is shared with its USB serial interface. Disconnect the ESP32 TX wire from D0/RX while uploading the Uno sketch, then reconnect it after upload.

## Arduino Uno TFT shield

The display used by the Uno sketch is a 2.4-inch MCUFRIEND_kbv TFT shield. It plugs directly onto the Uno headers; the shield carries the TFT signal connections, so there is no separate jumper-wire pin map for the display. Confirm that the shield is seated in the correct orientation and that its header labels match the Uno before powering it.

## Power and signal notes

- Join the AD8232, ESP32, and Uno grounds.
- Power the AD8232 from the ESP32 3.3V pin as shown above. Do not connect the Uno 5V rail to the ESP32 3V3 pin.
- Keep the ESP32-to-Uno link one-way unless a suitable logic-level shifter is added for any 5V Uno output.
- USB connects the boards to the computer for power/programming. The ESP32-to-dashboard network stream is separate and uses the configured Wi-Fi network.
- Use **Install-ESP32.bat** once with a classic ESP32 Dev Module, then **Open-PulseBridge.bat → ESP32 setup**. The browser sends credentials to the ESP32 over USB. The board discovers the paired laptop over Wi-Fi. The old secrets.h file is no longer used.

These connections describe this prototype and are not a clinical-device wiring specification.
