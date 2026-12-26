"""Local demo with a synthetic recording and no board input."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import json
import math
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.request
import time
import webbrowser
import launch
import uvicorn
from fastapi.staticfiles import StaticFiles

launch.reuse = (launch.legacy / "frontend/node_modules/vite").is_dir() and not (launch.FRONT/"node_modules/vite").is_dir()
with socket.socket() as probe:
    probe.bind(("127.0.0.1",0))
    port=probe.getsockname()[1]
launch.URL=f"http://127.0.0.1:{port}"
tmp = tempfile.TemporaryDirectory()
target = launch.build(os.path.join(tmp.name, "dashboard"))
sys.path.insert(0, str(launch.BACK))
os.environ.update(PULSEBRIDGE_DEMO="1", DATABASE_PATH=os.path.join(tmp.name, "demo.sqlite3"),
    TCP_INGEST_ENABLED="false", DEVICE_ID="ecg-device-01", DEVICE_API_TOKEN=secrets.token_hex(),
    AI_ENABLED="true", AI_API_STYLE="chat_completions", AI_API_KEY="",
    AI_BASE_URL="http://127.0.0.1:11434", AI_MODEL="gemma4:e2b")
from app import main

@asynccontextmanager
async def demo(app):
    async with main.lifespan(app):
        end = datetime.now(timezone.utc)
        start = end - timedelta(seconds=6)
        with main.connect_db() as db:
            earlier = end - timedelta(minutes=12)
            db.execute("INSERT INTO recording_sessions VALUES(?,?,?,?,?,?,?,?,?,?)",
                ("example-b", main.DEVICE_ID, earlier.isoformat(), (earlier+timedelta(seconds=12)).isoformat(),
                 "completed", 59, 5900, 80, 750, 90))
            for j in range(60):
                if j == 22:
                    continue  # Intentional 100-sample gap for the review exercise.
                ts = earlier + timedelta(seconds=(j+1)/5)
                signal = [round(2000+510*math.exp(-((((100*j+i)/500)%.75-.26)/.013)**2))
                          + round(15*math.sin((100*j+i)/45)) for i in range(100)]
                if j == 31:
                    signal = [2000]*100
                packet = main.Packet(session_id="example-b", sequence_start=j*100, sequence=j*100+99,
                    sequence_gaps=100 if j==23 else 0, timestamp=ts, samples=signal, raw_samples=signal,
                    sample_rate_hz=500, bpm=80, rr_ms=750, sqi=0 if j==31 else 65 if 20<=j<=35 else 90,
                    lead_status="connected", simulated=True)
                db.execute("INSERT INTO packets(device_id,session_id,sequence,timestamp,payload) VALUES(?,?,?,?,?)",
                    (main.DEVICE_ID,"example-b",packet.sequence,ts.isoformat(),packet.model_dump_json()))
            db.execute("INSERT INTO recording_sessions VALUES(?,?,?,?,?,?,?,?,?,?)",
                ("demo",main.DEVICE_ID,start.isoformat(),end.isoformat(),"completed",30,3000,75,800,92))
            for j in range(30):
                ts = start + timedelta(seconds=(j+1)/5)
                times = [(j*100+i)/500 for i in range(100)]
                signal = [round(2000+3*math.sin(21*t)+520*math.exp(-((t%0.8-.26)/.013)**2)
                    -120*math.exp(-((t%0.8-.29)/.016)**2)+130*math.exp(-((t%0.8-.48)/.07)**2)) for t in times]
                packet = main.Packet(session_id="demo", sequence_start=j*100,sequence=j*100+99,
                    timestamp=ts,samples=signal,raw_samples=[round(y+42*math.sin(314*t)) for y,t in zip(signal,times)],
                    sample_rate_hz=500,bpm=75,rr_ms=800,sqi=92,lead_status="connected",simulated=True)
                db.execute("INSERT INTO packets(device_id,session_id,sequence,timestamp,payload) VALUES(?,?,?,?,?)",
                    (main.DEVICE_ID,"demo",packet.sequence,ts.isoformat(),packet.model_dump_json()))
        yield

main.app.router.lifespan_context=demo
main.app.router.routes[:]=[r for r in main.app.router.routes if not r.path.startswith(("/api/v1/ingest","/api/v1/pairing"))]
main.app.mount("/",StaticFiles(directory=target,html=True))
ollama=None
if not launch.available(11434) and shutil.which("ollama"):
    ollama=subprocess.Popen(["ollama","serve"],env={**os.environ,"OLLAMA_HOST":"127.0.0.1:11434"},
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
print(f"SIMULATED DATA ONLY | {launch.URL}/ | Ctrl+C to stop",flush=True)
def open_verified_demo():
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(30):
        try:
            with client.open(launch.URL+"/api/v1/health",timeout=2) as response:
                status=json.load(response)
            with client.open(launch.URL+"/",timeout=2) as response:
                page=response.read()
            if status.get("esp32_tcp_listener")=="disabled" and b"PulseBridge" in page:
                break
        except OSError:
            pass
        time.sleep(.3)
    else:
        print("Dashboard connection check failed. Keep this window open for troubleshooting.",flush=True)
        return
    print("DASHBOARD READY  "+launch.URL+"/",flush=True)
    for folder in ("ProgramFiles(x86)","ProgramFiles","LOCALAPPDATA"):
        for path in ("Microsoft/Edge/Application/msedge.exe","Google/Chrome/Application/chrome.exe"):
            exe=os.path.join(os.environ.get(folder,""),path)
            if os.path.isfile(exe):
                try:
                    subprocess.Popen([exe,launch.URL+"/"])
                    return
                except OSError:
                    continue
    webbrowser.open(launch.URL+"/")

threading.Thread(target=open_verified_demo,daemon=True).start()
try:
    uvicorn.run(main.app,host="127.0.0.1",port=port,access_log=False)
finally:
    if ollama and ollama.poll() is None:
        ollama.terminate()
    tmp.cleanup()
