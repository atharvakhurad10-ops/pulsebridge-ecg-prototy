"""Install a verified PulseBridge Actions archive without invoking a compiler."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import webbrowser
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
ARCHIVE = "PulseBridge-ESP32"
DOWNLOAD = "https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/51945000242/artifacts/17910737064"
DIGEST = "323798b1eee08787d11b2893b7b179309c5b6c544768a6e334e10aad323637c4"
SOURCE = "ESP32_ECG_WebStream_Fixed.ino"
FILES = (("0x1000", "PulseBridge.ino.bootloader.bin"), ("0x8000", "PulseBridge.ino.partitions.bin"),
         ("0xe000", "boot_app0.bin"), ("0x10000", "PulseBridge.ino.bin"))


def archive():
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    for attempt in range(181):
        for folder in (ROOT, Path.home() / "Downloads"):
            for path in folder.glob(ARCHIVE + "*.zip"):
                if path.stat().st_size < 4_000_000 and hashlib.sha256(path.read_bytes()).hexdigest() == DIGEST:
                    return path
        if attempt == 0:
            print("Sign in to GitHub if prompted. Save the ZIP in Downloads without extracting it.")
            print(DOWNLOAD, flush=True)
            webbrowser.open(DOWNLOAD)
        time.sleep(1)
    raise SystemExit("Matching ZIP not found. Drag the original ZIP onto Flash-ESP32.bat to retry.")


def unpack(path, directory):
    if path.stat().st_size >= 4_000_000 or hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise SystemExit("Unexpected firmware ZIP. No changes made.")
    with ZipFile(path) as z:
        local = (ROOT / "hardware" / SOURCE).read_text(encoding="utf-8-sig").rstrip()
        source = z.read(SOURCE).decode("utf-8-sig").replace("\r\n", "\n").rstrip()
        if local != source:
            raise SystemExit("Firmware source differs from this build. Use Install-ESP32.bat to compile it.")
        args = []
        for offset, name in FILES:
            data = z.read(name)
            target = directory / name
            target.write_bytes(data)
            args.extend([offset, str(target)])
        return args


def tool():
    base = Path.home() / "AppData/Local/Arduino15/packages/esp32/tools/esptool_py"
    for exe in sorted(base.glob("5.*/esptool.exe"), reverse=True):
        if re.fullmatch(r"5\.\d+\.\d+", exe.parent.name):
            return [str(exe)]
    from importlib.metadata import version, PackageNotFoundError
    try:
        if version("esptool").startswith("5."):
            return [sys.executable, "-m", "esptool"]
    except PackageNotFoundError:
        pass
    raise SystemExit('Install the uploader once with python -m pip install "esptool>=5,<6"')


def ports():
    import winreg
    result = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
            for i in range(winreg.QueryInfoKey(key)[1]):
                result.append(winreg.EnumValue(key, i)[1].upper())
    except FileNotFoundError:
        pass
    return result


def reject_uno(port):
    import winreg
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


def main():
    print("Classic ESP32 Dev Module only. Disconnect body leads and the Uno USB. Close serial monitors.")
    uploader = tool()
    subprocess.run(uploader + ["version"], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        files = unpack(archive(), Path(tmp))
        print("Verified GitHub firmware and matching local source.")
        available = ports()
        if not available:
            raise SystemExit("No COM port found. Connect the ESP32 using a data cable and retry.")
        print("Detected ports", ", ".join(available))
        port = input("ESP32 port (never the Uno), or Enter to cancel: ").strip().upper()
        if not re.fullmatch(r"COM[1-9]\d*", port) or port not in available:
            raise SystemExit("Cancelled.")
        reject_uno(port)
        command = uploader + ["--chip", "esp32", "--port", port, "--baud", "115200"]
        subprocess.run(command + ["flash-id"], check=True)
        if input("Replace the firmware on " + port + "? Type FLASH to continue: ") != "FLASH":
            raise SystemExit("Cancelled.")
        subprocess.run(command + ["write-flash", *files], check=True)
    print("Upload complete. Run Open-PulseBridge.bat and choose ESP32 setup.")


if __name__ == "__main__":
    main()
