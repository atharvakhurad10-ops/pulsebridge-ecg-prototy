"""Install the two sensor-free bench sketches from a pinned Actions ZIP."""
from pathlib import Path
import hashlib, subprocess, sys, tempfile, time, webbrowser, zipfile
from flash_prebuilt import ports, reject_uno, tool, probe
from flash_uno import uploader

DIGEST = "9cf3babe9409007d36010eadf7d0eb2a1792fb2dfebd4cd6905070940681f5d6"
URL = "https://github.com/atharvakhurad10-ops/pulsebridge-ecg-prototy/actions/runs/53161720548/artifacts/18411225097"
ESP = [("0x1000","BenchESP.ino.bootloader.bin"),("0x8000","BenchESP.ino.partitions.bin"),
       ("0xe000","boot_app0.bin"),("0x10000","BenchESP.ino.bin")]


def package():
    for i in range(181):
        for folder in (Path(__file__).resolve().parent,Path.home()/"Downloads"):
            for path in folder.glob("PulseBridge-Synthetic-Bench*.zip"):
                try:
                    if path.stat().st_size<4000000:
                        data=path.read_bytes()
                        if hashlib.sha256(data).hexdigest()==DIGEST:
                            return data
                except OSError:
                    continue
        if not i:
            print("Sign in to GitHub and save the simulator ZIP to Downloads. Leave it zipped.",flush=True)
            webbrowser.open(URL)
        time.sleep(1)
    raise SystemExit("Verified simulator ZIP not found. No upload.")


def choose(board):
    detected=ports()
    print("Available ports",detected)
    while True:
        name=input(board+" port (e.g. COM6 or 6, Enter cancels): ").strip().upper()
        if not name:
            raise SystemExit("Cancelled")
        if name.isascii() and name.isdigit():
            name="COM"+name
        if name in detected and name.startswith("COM") and name[3:].isdigit():
            print("Selected",name)
            return name
        print("Choose a listed port or press Enter to cancel.")


def main():
    import io
    print("SIMULATOR ONLY. Disconnect all electrodes, sensor cable and battery.")
    print("Power off before changing wires. Disconnect ESP32 TX from D0 during upload.")
    print("Wi-Fi setup upgrade: choose ESP32 only if your simulator TFT already works.")
    choice=input("Connect one board only. Type UNO or ESP32 to select it: ").upper().strip()
    if choice not in ["UNO","ESP32"]:return
    port=choose(choice)
    if choice=="UNO":
        cmd=uploader()+["-p","atmega328p","-c","arduino","-P",port,"-b","115200"]
        subprocess.run(cmd+["-n"],check=True,timeout=25)
        write=["-D","-U","flash:w:BenchTFT.ino.hex:i"]
        names=["BenchTFT.ino.hex"]
    else:
        reject_uno(port)
        cmd=tool()+["--chip","esp32","--port",port,"--baud","115200"]
        probe(cmd,port)
        names=[name for _,name in ESP]
        write=["write-flash"]+[part for pair in ESP for part in pair]
    if "--check" in sys.argv:
        print("Identification passed. No changes made.")
        return
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(io.BytesIO(package())) as z:
            for name in names:
                (Path(tmp)/name).write_bytes(z.read(name))
        print("Simulator archive verified. This will replace the "+choice+" sketch on "+port+".")
        if input("Type FLASH "+choice+" to proceed: ")!="FLASH "+choice:return
        if port not in ports():raise SystemExit("Board disconnected")
        if choice=="ESP32":reject_uno(port)
        subprocess.run(cmd+write,cwd=tmp,check=True)
    print("Upload finished. Power off before switching boards or reconnecting UART.")


if __name__=="__main__":
    try:
        main()
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        raise SystemExit("Board operation failed. Close serial monitors and check the USB connection. " + str(exc))

