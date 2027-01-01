# PulseBridge Simulator

Open **index.html** locally in Edge or Chrome and choose **Start presentation**. No installation, API, network, electrodes or boards are required. The simulator has no connection to the ECG receiver or TFT.

Use the scenario selector to compare the 75 and 100 BPM references, 50 Hz interference, a 200 ms dropout, flat input and timing jitter. The generator creates 12 seconds at a nominal 500 Hz. Signal lab uses illustrative filters and a Hann-window FFT. All rates are generator settings.

Use **Report** to print or save a PDF. **Export CSV** downloads all 6,000 positions, including blank measurements for lost samples.

Run **Diagnostics → Run simulation suite** or `node simulator/test.cjs` from the repository root. These checks cover synthetic data only. They cannot establish hardware timing, TFT synchronization or clinical accuracy.
