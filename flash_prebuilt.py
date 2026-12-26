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
DOWNLOAD = "https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/51974403417/artifacts/17922441072"
DIGEST = "9d60f3c09c893bd7ecfcb04bf7e1459756fa60bccfd4df782425045e25c16435"
SOURCE = "ESP32_ECG_WebStream_Fixed.ino"
FILES = (("0x1000", "PulseBridge.ino.bootloader.bin"), ("0x8000", "PulseBridge.ino.partitions.bin"),
         ("0xe000", "boot_app0.bin"), ("0x10000", "PulseBridge.ino.bin"))


def archive(name=ARCHIVE, digest=DIGEST, url=DOWNLOAD):
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    for attempt in range(181):
        for folder in (ROOT, Path.home() / "Downloads"):
            for path in folder.glob(name + "*.zip"):
                if path.stat().st_size < 4_000_000 and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
                    return path
        if attempt == 0:
            print("Sign in to GitHub if prompted. Save the ZIP in Downloads without extracting it.")
            print(url, flush=True)
            webbrowser.open(url)
        time.sleep(1)
    raise SystemExit("Matching ZIP not found. Drag the original ZIP onto the matching Flash batch file to retry.")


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


def probe(command, port):
    """Retry only the identification step. Never repeat an interrupted write."""
    for attempt in range(1, 7):
        if port not in ports():
            raise SystemExit(f"{port} disconnected. Reconnect the board and select its current port.")
        reject_uno(port)
        print(f"Checking {port} ({attempt}/6)...", flush=True)
        result = subprocess.run(command + ["--connect-attempts", "3", "flash-id"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace")
        output = result.stdout or ""
        if result.returncode == 0:
            print(output)
            print(f"{port} opened and the ESP32 answered. No firmware was written.")
            return
        lower = output.lower()
        if any(x in lower for x in ("access is denied", "permissionerror", "access denied", "port is busy")):
            if attempt == 1:
                print("Windows denied the port. Close any browser tab using USB serial and other serial tools.")
            if attempt < 6:
                time.sleep(3)
                continue
            print(output)
            raise SystemExit(f"Windows still denies {port}. Unplug and reconnect the board, then retry. "
                             "If it persists, open Resource Monitor > CPU > Associated Handles. "
                             "Search for the serial device name (for example VCP0) and close the owning application normally.")
        if attempt == 1 and ("failed to connect" in lower or "no serial data" in lower):
            print(output)
            print("The port opened but the chip did not respond. If your board has BOOT and EN, "
                  "hold BOOT and tap EN. Release BOOT when the chip responds.")
            if input("Type RETRY to check the chip again: ").strip().upper() == "RETRY":
                continue
        raise SystemExit(output)


def main():
    print("Classic ESP32 Dev Module only. Disconnect body leads and the Uno USB.")
    uploader = tool()
    subprocess.run(uploader + ["version"], check=True)
    available = ports()
    if not available:
        raise SystemExit("No COM port found. Connect the ESP32 using a data cable and retry.")
    print("Detected ports", ", ".join(available))
    port = input("ESP32 port (never the Uno), or Enter to cancel: ").strip().upper()
    if not re.fullmatch(r"COM[1-9]\d*", port) or port not in available:
        raise SystemExit("Cancelled.")
    command = uploader + ["--chip", "esp32", "--port", port, "--baud", "115200"]
    probe(command, port)
    if sys.argv[1:] == ["--check"]:
        return
    with tempfile.TemporaryDirectory() as tmp:
        files = unpack(archive(), Path(tmp))
        print("Verified GitHub firmware and matching local source.")
        if input("Replace the firmware on " + port + "? Type FLASH to continue: ") != "FLASH":
            raise SystemExit("Cancelled.")
        if port not in ports():
            raise SystemExit("Board disconnected. Run the installer again.")
        reject_uno(port)
        subprocess.run(command + ["write-flash", *files], check=True)
    print("Upload complete. Run Open-PulseBridge.bat and choose ESP32 setup.")


if __name__ == "__main__":
    main()
