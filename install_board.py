"""One-time installation for the classic ESP32 Dev Module."""
import os
import winreg
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parent
cli = shutil.which("arduino-cli") or next((str(p) for p in [
    Path.home() / "AppData/Local/Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe",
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
# The Uno uses a separate sketch. Refuse a known Arduino Uno port.
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\USB") as devices:
    for i in range(winreg.QueryInfoKey(devices)[0]):
        device = winreg.EnumKey(devices, i)
        if not device.upper().startswith(("VID_2341&PID_0043", "VID_2A03&PID_0043", "VID_2341&PID_0001")):
            continue
        with winreg.OpenKey(devices, device) as variants:
            for j in range(winreg.QueryInfoKey(variants)[0]):
                try:
                    with winreg.OpenKey(variants, winreg.EnumKey(variants, j)+r"\Device Parameters") as settings:
                        if winreg.QueryValueEx(settings, "PortName")[0].upper()==port:
                            raise SystemExit("This is an Arduino Uno port. Connect the ESP32 with a USB data cable.")
                except OSError:
                    continue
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
