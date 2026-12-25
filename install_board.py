"""One-time installation for the classic ESP32 Dev Module."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parent
cli = shutil.which("arduino-cli") or next((str(p) for p in [
    Path(os.environ["LOCALAPPDATA"]) / "Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe",
    Path(os.environ["ProgramFiles"]) / "Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe"
] if p.exists()), None)
if not cli:
    raise SystemExit("Install Arduino CLI or Arduino IDE 2 with the Espressif ESP32 core first.")
print("For classic ESP32 Dev Module only. Disconnect electrodes. Close serial monitors.")
subprocess.run([cli, "board", "list"], check=True)
port = input("Enter the ESP32 USB port (example COM5), or Enter to cancel: ").strip().upper()
if not re.fullmatch("COM[1-9][0-9]*", port):
    raise SystemExit("Cancelled. No changes.")
with tempfile.TemporaryDirectory() as folder:
    sketch = Path(folder) / "PulseBridge"
    sketch.mkdir()
    shutil.copyfile(root / "hardware/ESP32_ECG_WebStream_Fixed.ino", sketch / "PulseBridge.ino")
    board = "esp32:esp32:esp32"
    build = str(Path(folder) / "build")
    subprocess.run([cli, "compile", "--fqbn", board, "--build-path", build, str(sketch)], check=True)
    if input(f"Replace the sketch on {port}? Type FLASH to confirm: ") != "FLASH":
        raise SystemExit("Cancelled.")
    subprocess.run([cli, "upload", "-p", port, "--fqbn", board, "--input-dir", build, str(sketch)], check=True)
print("Done. Open PulseBridge, then choose ESP32 setup.")
