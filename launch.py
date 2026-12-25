"""Start dashboard and API in one local process. No sensor data in launcher logs."""
from pathlib import Path
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
FRONT = ROOT / "frontend"
BACK = ROOT / "backend"
URL = "http://127.0.0.1:8003"
legacy = Path.home() / "Downloads" / "ecg-platform-run"
reuse = "--reuse-local" in sys.argv and legacy.is_dir()
test = "--check" in sys.argv


def available(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=.45):
            return True
    except OSError:
        return False


def browser():
    for _ in range(40):
        try:
            with urllib.request.urlopen(URL + "/api/v1/health", timeout=1) as response:
                if "discovery" in json.load(response):
                    webbrowser.open(URL)
                    return
        except (OSError, ValueError):
            time.sleep(.25)


def build():
    target = FRONT / "dist"
    inputs = [p for folder in ("src", "public") for p in (FRONT / folder).rglob("*") if p.is_file()]
    inputs.extend([FRONT / "index.html", FRONT / "package.json", ROOT / "launch.py"])
    if (target / "index.html").exists() and all(
            p.stat().st_mtime <= (target / "index.html").stat().st_mtime for p in inputs):
        return target
    modules = (legacy if reuse else ROOT) / "frontend" / "node_modules"
    if not (modules / "vite/bin/vite.js").exists():
        npm = shutil.which("npm.cmd") or shutil.which("npm")
        if not npm:
            raise RuntimeError("Install Node.js LTS, then reopen PulseBridge.")
        subprocess.run([npm, "ci" if (FRONT / "package-lock.json").exists() else "install"],
                       cwd=FRONT, check=True)
        modules = FRONT / "node_modules"
    print("Building the dashboard...")
    script = """
const n=process.env.PB_MODULES;
const alias=Object.fromEntries(['react','react-dom','lucide-react','recharts'].map(k=>[k,n+'/'+k]));
import(require('url').pathToFileURL(n+'/vite/dist/node/index.js'))
.then(({build})=>build({resolve:{alias},envDir:false}))
.catch(e=>{console.error(e.message);process.exitCode=1});
"""
    subprocess.run(["node", "-e", script], cwd=FRONT, check=True,
                   env={**os.environ, "PB_MODULES": modules.as_posix(), "VITE_API_URL": URL})
    return target


def main():
    if not test and available(8003):
        with urllib.request.urlopen(URL + "/api/v1/health", timeout=3) as response:
            if "discovery" not in json.load(response):
                raise RuntimeError("Stop the previous backend before opening PulseBridge.")
        webbrowser.open(URL)
        return
    if not test and available(8080):
        raise RuntimeError("Port 8080 is busy. Stop the older receiver first.")
    from dotenv import load_dotenv
    import uvicorn
    from fastapi.staticfiles import StaticFiles
    if reuse and not test:
        load_dotenv(legacy / "backend/.env")
    os.environ.update(TCP_INGEST_ENABLED="true", TCP_PORT="8080",
                      DEVICE_ID="ecg-device-01", DATABASE_PATH=str(BACK / "ecg-dev.sqlite3"))
    if test:
        os.environ.update(TCP_INGEST_ENABLED="false", AI_ENABLED="false")
    target = build()
    sys.path.insert(0, str(BACK))
    from app.main import app
    app.mount("/", StaticFiles(directory=target, html=True), name="dashboard")
    if test:
        print("Dashboard and backend import OK")
        return
    from urllib.parse import urlparse
    ai = urlparse(os.getenv("AI_BASE_URL", ""))
    ollama = None
    if (os.getenv("AI_ENABLED", "").lower()=="true" and ai.hostname in ("localhost","127.0.0.1")
            and ai.port == 11434 and not available(11434) and shutil.which("ollama")):
        print("Starting the configured local Ollama service...")
        ollama = subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env={**os.environ, "OLLAMA_HOST":"127.0.0.1:11434"})
    print("Dashboard:", URL, "\nUse a trusted private network. Press Ctrl+C here to stop.")
    print("Recordings:", BACK / "ecg-dev.sqlite3")
    threading.Thread(target=browser, daemon=True).start()
    try:
        uvicorn.run(app, host="127.0.0.1", port=8003, access_log=False)
    finally:
        if ollama and ollama.poll() is None:
            ollama.terminate()


if __name__ == "__main__":
    main()
