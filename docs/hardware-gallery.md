# PulseBridge prototype gallery

Photos document the educational prototype and its local interface.

## Hardware setup

![AD8232, ESP32, Arduino Uno and TFT setup](images/hardware-setup.jpg)

The AD8232 single-lead ECG module connects to an ESP32. The ESP32 sends one-way display data over UART to the Arduino Uno and its 2.4-inch MCUFRIEND_kbv TFT shield. Exact GPIO assignments are in [hardware/wiring.md](../hardware/wiring.md).

## TFT display

![ECGenius TFT display](images/tft-display.jpg)

## Dashboard overview

![PulseBridge overview dashboard](images/dashboard-overview-live.png)

## Live monitor

![PulseBridge live ECG monitor](images/live-monitoring.png)

Dashboard screenshots show prototype values from a development session and illustrate the interface only. The readings and signal are not clinically validated and must not be used for diagnosis or treatment.
