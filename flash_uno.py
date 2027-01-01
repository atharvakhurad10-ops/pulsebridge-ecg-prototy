"""Flash only a classic Uno with the matching TFT firmware."""
import hashlib
import re
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile
from flash_prebuilt import ROOT, archive, ports

DIGEST = "a3df6c3a86cacdbd08123d1993f7b8180898aa9ddb51508fe07591646795837c"
URL = "https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53152514119/artifacts/18407510639"
SOURCE = "ECGenius_UNO_TFT_DASHBOARD.ino"


def unpack(path, folder):
    if path.stat().st_size >= 4_000_000 or hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise SystemExit("Wrong Uno ZIP. No changes made.")
    with ZipFile(path) as package:
        local = (ROOT / "hardware" / SOURCE).read_text(encoding="utf-8-sig").rstrip()
        if package.read(SOURCE).decode("utf-8-sig").replace("\r\n", "\n").rstrip() != local:
            raise SystemExit("TFT source and release differ. No changes made.")
        target = folder / "PulseTFT.ino.hex"
        target.write_bytes(package.read(target.name))
        return target


def uploader():
    root = Path.home() / "AppData/Local/Arduino15/packages/arduino/tools/avrdude"
    for exe in sorted(root.glob("*/bin/avrdude.exe"), reverse=True):
        config = exe.parents[1] / "etc/avrdude.conf"
        if config.is_file():
            return [str(exe), "-C", str(config)]
    raise SystemExit("Install Arduino AVR Boards using Boards Manager first.")


def main():
    print("Classic Uno ATmega328P only. Use a simulator. Remove body leads.")
    print("Disconnect ESP32 USB and its TX jumper from Uno D0. Connect only the Uno USB.")
    command = uploader()
    available = ports()
    if not available:
        raise SystemExit("No serial ports detected.")
    print("Detected ports", ", ".join(available))
    port = input("Uno port (never the ESP32), or Enter to cancel: ").strip().upper()
    if port not in available or not re.fullmatch("COM[1-9][0-9]*", port):
        raise SystemExit("Cancelled.")
    command += ["-p", "atmega328p", "-c", "arduino", "-P", port, "-b", "115200"]
    with tempfile.TemporaryDirectory() as tmp:
        image = unpack(archive("PulseBridge-Uno", DIGEST, URL), Path(tmp))
        subprocess.run(command + ["-n"], check=True)
        if input(f"Replace Uno sketch on {port}? Type FLASH UNO to continue: ") != "FLASH UNO":
            raise SystemExit("Cancelled.")
        subprocess.run(command + ["-D", "-U", f"flash:w:{image.name}:i"], cwd=tmp, check=True)
    print("Uno upload complete. Power down both boards before reconnecting UART.")


if __name__ == "__main__":
    main()
