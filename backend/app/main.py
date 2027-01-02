"""Development API for the PulseBridge integration foundation.

No clinical interpretation is performed here. The raw TCP adapter implements the
optional ESP32 format documented in docs/compatibility-audit.md.
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import math
from dotenv import load_dotenv
from uuid import uuid4
from contextlib import asynccontextmanager, contextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from app.pairing import pairing_info, start_discovery
from app.ai import guide
from app.ai.provider import AIProviderError, get_provider, provider_is_configured

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
DB_PATH = Path(os.getenv("DATABASE_PATH", "./ecg-dev.sqlite3"))
DEVICE_TOKEN = os.getenv("DEVICE_API_TOKEN", "")
TCP_ENABLED = os.getenv("TCP_INGEST_ENABLED", "false").lower() == "true"
TCP_HOST = os.getenv("TCP_BIND_HOST", "0.0.0.0")
TCP_PORT = int(os.getenv("TCP_PORT", "8080"))
DEVICE_ID = os.getenv("DEVICE_ID", "ecg-device-01")


class Packet(BaseModel):
    session_id: str = "rest"
    sequence: int = Field(ge=0)
    timestamp: datetime
    samples: list[float] = Field(min_length=1, max_length=4096)
    raw_samples: list[float] | None = None
    qrs_samples: list[float] | None = None
    sequence_start: int | None = None
    sequence_gaps: int = 0
    device_micros_first: int | None = None
    device_micros_last: int | None = None
    sample_rate_hz: float | None = Field(default=None, gt=0, le=5000)
    bpm: float | None = Field(default=None, ge=0, le=300)
    rr_ms: float | None = Field(default=None, gt=0, le=5000)
    sqi: float | None = Field(default=None, ge=0, le=100)
    lead_status: Literal["connected", "disconnected", "unknown"] | None = None
    simulated: bool = False

    @field_validator("samples")
    @classmethod
    def finite_samples(cls, values: list[float]) -> list[float]:
        if any(not (-1e9 < v < 1e9) for v in values):
            raise ValueError("samples must be finite, bounded numeric values")
        return values


class PreviousTurn(BaseModel):
    question: str = Field(max_length=2000)
    answer: str = Field(max_length=1500)


class ChatRequest(BaseModel):
    guide_only: bool = False
    include_device: bool = False
    previous: list[PreviousTurn] = Field(default_factory=list, max_length=3)
    style: Literal["simple", "engineering", "presentation"] = "simple"
    message: str = Field(min_length=1, max_length=2000)
    language: Literal["English", "Hindi", "Marathi"] = "English"


def bpm_guidance(bpm: float | None, lead_status: str | None, age_seconds: float | None) -> dict:
    """Cautious adult resting-rate reference; never a diagnosis or blood-pressure estimate."""
    reference = "For most adults, 60-100 BPM is a common resting reference when sitting or lying calmly."
    if bpm is None or lead_status != "connected" or age_seconds is None or age_seconds > 10:
        return {
            "category": "no_current_reading",
            "label": "No current usable reading",
            "adult_resting_reference": reference,
            "next_step": "Reconnect the leads and wait for a fresh reading; do not classify older data as current.",
            "blood_pressure_measured": False,
        }
    if bpm < 60:
        return {
            "category": "below_common_adult_resting_reference",
            "label": "Below the common adult resting reference",
            "adult_resting_reference": reference,
            "next_step": "A lower rate can occur during sleep or in active adults and can also relate to medicines or health factors. If this is new, repeatedly seen while awake and resting, or comes with symptoms, contact a healthcare professional. Do not change medication based on this reading.",
            "blood_pressure_measured": False,
        }
    if bpm <= 100:
        return {
            "category": "within_common_adult_resting_reference",
            "label": "Within the common adult resting reference",
            "adult_resting_reference": reference,
            "next_step": "This comparison only applies if the person is calm and resting. It does not show that the heart is healthy or rule out a problem; symptoms and personal history still matter.",
            "blood_pressure_measured": False,
        }
    return {
        "category": "above_common_adult_resting_reference",
        "label": "Above the common adult resting reference",
        "adult_resting_reference": reference,
        "next_step": "Activity, stress, fever, and other factors can raise BPM. If safe, sit quietly for about 10 minutes and recheck. If it remains above 100 while resting, or this is new or keeps happening, contact a healthcare professional soon. Severe symptoms need emergency care now.",
        "blood_pressure_measured": False,
    }


class Hub:
    def __init__(self) -> None:
        self.outboxes: dict[WebSocket, asyncio.Queue] = {}
        self.clients: dict[str, set[WebSocket]] = {}
        self.pending: dict[WebSocket, asyncio.Task] = {}
        self.lock = asyncio.Lock()

    async def add(self, device: str, ws: WebSocket) -> None:
        await ws.accept()
        async with self.lock:
            self.clients.setdefault(device, set()).add(ws)
            queue = self.outboxes[ws] = asyncio.Queue(maxsize=8)
            self.pending[ws] = asyncio.create_task(self.send(device, ws, queue))

    async def send(self, device: str, ws: WebSocket, queue: asyncio.Queue) -> None:
        try:
            while True:
                payload = await queue.get()
                await asyncio.wait_for(ws.send_json(payload), timeout=0.8)
        except Exception:
            await self.remove(device, ws)
            try:
                await ws.close()
            except Exception:
                pass

    async def remove(self, device: str, ws: WebSocket) -> None:
        async with self.lock:
            self.clients.get(device, set()).discard(ws)
            self.outboxes.pop(ws, None)
            task = self.pending.pop(ws, None)
        if task and task is not asyncio.current_task() and not task.done():
            task.cancel()

    async def publish(self, device: str, payload: dict) -> None:
        async with self.lock:
            clients = tuple(self.clients.get(device, set()))
        for ws in clients:
            queue = self.outboxes.get(ws)
            if queue is None:
                continue
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(payload)


hub = Hub()


@contextmanager
def connect_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH, timeout=5)) as con, con:
        con.row_factory = sqlite3.Row
        yield con


# One receiver per device. Reconnects cannot mix sample counters.
active_device_sessions: dict[str, str] = {}
display_packets: dict[str, dict] = {}


def fresh_display():
    item = display_packets.get(DEVICE_ID)
    if not item or item.get("session_id") != active_device_sessions.get(DEVICE_ID):
        return None
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(item["timestamp"])).total_seconds()
    return item if 0 <= age < 2 else None
active_device_connections: dict[str, int] = {}


async def serve_esp32(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Consume the firmware's newline-delimited 9-field TCP sample format.

    seq,micros,raw,filtered,qrs,bpm,rr_ms,quality,lead_off
    The firmware invokes this once per 500 Hz sample when USE_WIFI is enabled.
    Chunks of 100 filtered samples are persisted and broadcast (5 Hz), while
    retaining raw and QRS values for each source sample.
    """
    filtered: list[float] = []
    raw: list[float] = []
    qrs: list[float] = []
    seq_first: int | None = None
    seq_last: int | None = None
    micros_first: int | None = None
    micros_last: int | None = None
    gaps = 0
    bpm: float | None = None
    rr: float | None = None
    quality: float | None = None
    lead_off: bool | None = None
    previous_sequence: int | None = None
    recording_session: str | None = None
    # Never interleave two independent sample counters in the same recording.
    if active_device_connections.get(DEVICE_ID):
        writer.close()
        return
    active_device_connections[DEVICE_ID] = 1

    async def flush() -> None:
        nonlocal filtered, raw, qrs, seq_first, seq_last, micros_first, micros_last, gaps
        if not filtered or seq_first is None or seq_last is None or recording_session is None:
            return
        packet = Packet(session_id=recording_session, sequence=seq_last, sequence_start=seq_first,
            sequence_gaps=gaps, timestamp=datetime.now(timezone.utc),
            samples=filtered, raw_samples=raw, qrs_samples=qrs,
            device_micros_first=micros_first, device_micros_last=micros_last,
            sample_rate_hz=500.0, bpm=bpm, rr_ms=rr,
            sqi=quality, lead_status=("disconnected" if lead_off else "connected") if lead_off is not None else "unknown")
        payload = packet.model_dump(mode="json")
        try:
            with connect_db() as con:
                con.execute("INSERT INTO packets(device_id,session_id,sequence,timestamp,payload) VALUES(?,?,?,?,?)",
                    (DEVICE_ID, recording_session, seq_last, packet.timestamp.isoformat(), json.dumps(payload)))
                con.execute("UPDATE recording_sessions SET packet_count=packet_count+1, sample_count=sample_count+?, last_bpm=?, last_rr_ms=?, last_sqi=? WHERE session_id=?",
                    (len(filtered), bpm, rr, quality, recording_session))
        except sqlite3.IntegrityError:
            # A repeated sequence is not rebroadcast or duplicated in history.
            pass
        except sqlite3.Error:
            # Drop this chunk rather than blocking the 500 Hz sender indefinitely.
            pass
        else:
            # Partial chunks on loss or lead removal are history only.
            if seq_last % 100 == 0:
                display_packets[DEVICE_ID] = payload
                await hub.publish(DEVICE_ID, {"type":"packet", "source":"esp32", "device_id":DEVICE_ID, "packet":payload})
        filtered, raw, qrs = [], [], []
        seq_first = seq_last = micros_first = micros_last = None
        gaps = 0

    async def start_session() -> None:
        nonlocal recording_session
        active = active_device_sessions.get(DEVICE_ID)
        if recording_session == active and active is not None:
            return
        if active is not None:
            recording_session = active
            return
        recording_session = str(uuid4())
        active_device_sessions[DEVICE_ID] = recording_session
        started = datetime.now(timezone.utc)
        with connect_db() as con:
            con.execute("INSERT INTO recording_sessions(session_id,device_id,started_at,status) VALUES(?,?,?,?)",
                (recording_session, DEVICE_ID, started.isoformat(), "recording"))
        await hub.publish(DEVICE_ID, {"type":"session_started", "device_id":DEVICE_ID,
            "session":{"session_id":recording_session,"started_at":started.isoformat(),"status":"recording"}})

    async def end_session(status: str) -> None:
        nonlocal recording_session
        if recording_session is None:
            return
        if active_device_sessions.get(DEVICE_ID) != recording_session:
            recording_session = None
            return
        ended = datetime.now(timezone.utc)
        session = recording_session
        with connect_db() as con:
            con.execute("UPDATE recording_sessions SET ended_at=?, status=? WHERE session_id=?",
                (ended.isoformat(), status, session))
            row = con.execute("SELECT session_id,device_id,started_at,ended_at,status,packet_count,sample_count,last_bpm,last_rr_ms,last_sqi FROM recording_sessions WHERE session_id=?", (session,)).fetchone()
        recording_session = None
        display_packets.pop(DEVICE_ID, None)
        active_device_sessions.pop(DEVICE_ID, None)
        await hub.publish(DEVICE_ID, {"type":"session_ended", "device_id":DEVICE_ID,
            "session":dict(row) if row else {"session_id":session,"ended_at":ended.isoformat(),"status":status}})

    try:
        while line := await asyncio.wait_for(reader.readline(), timeout=15):
            if len(line) > 512:
                continue
            try:
                fields = line.decode("ascii").strip().split(",")
                if len(fields) != 9:
                    continue
                seq, device_us = int(fields[0]), int(fields[1])
                raw_v, filtered_v, qrs_v, bpm_v, rr_v, quality_v = map(float, fields[2:8])
                lead_v = int(fields[8])
                nums = [raw_v, filtered_v, qrs_v, bpm_v, rr_v, quality_v]
                if any(not math.isfinite(v) or abs(v) > 1e9 for v in nums) or lead_v not in (0, 1) or seq < 0:
                    continue
            except (ValueError, UnicodeDecodeError):
                continue
            if lead_v == 1:
                # The ESP32 emits a lead-off marker after its 50 ms debounce.
                # End the recording at electrode removal, not at a BPM change.
                await flush()
                await end_session("completed")
                previous_sequence = None
                continue
            if previous_sequence is not None and seq <= previous_sequence:
                if seq == previous_sequence:
                    continue
                await flush()
                await end_session("interrupted")
                previous_sequence = None
            await start_session()
            if previous_sequence is not None and seq > previous_sequence + 1:
                await flush()
                gaps += seq - previous_sequence - 1
            previous_sequence = seq
            if seq_first is None:
                seq_first, micros_first = seq, device_us
            seq_last, micros_last = seq, device_us
            raw.append(raw_v); filtered.append(filtered_v); qrs.append(qrs_v)
            bpm = bpm_v if 0 < bpm_v < 300 else None
            rr = rr_v if 0 < rr_v < 5000 else None
            quality = min(100.0, max(0.0, quality_v))
            lead_off = bool(lead_v)
            # UART sends the same measurement snapshot on these sample boundaries.
            if seq % 100 == 0 or len(filtered) >= 100:
                await flush()
    except (ConnectionError, TimeoutError, ValueError, asyncio.CancelledError):
        pass
    finally:
        await flush()
        active_device_connections[DEVICE_ID] = max(0, active_device_connections.get(DEVICE_ID, 1) - 1)
        if active_device_connections[DEVICE_ID] == 0:
            await end_session("interrupted")
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    with connect_db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS packets (
            id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, session_id TEXT NOT NULL,
            sequence INTEGER NOT NULL, timestamp TEXT NOT NULL, payload TEXT NOT NULL,
            UNIQUE(device_id, session_id, sequence))""")
        con.execute("""CREATE TABLE IF NOT EXISTS recording_sessions (
            session_id TEXT PRIMARY KEY, device_id TEXT NOT NULL, started_at TEXT NOT NULL,
            ended_at TEXT, status TEXT NOT NULL, packet_count INTEGER NOT NULL DEFAULT 0,
            sample_count INTEGER NOT NULL DEFAULT 0, last_bpm REAL, last_rr_ms REAL, last_sqi REAL)""")
        # A process restart can close a TCP socket without running its handler's
        # finally block. Preserve the recording and mark that boundary clearly.
        con.execute("UPDATE recording_sessions SET ended_at=?, status='interrupted' WHERE status='recording'",
            (datetime.now(timezone.utc).isoformat(),))
    server = await asyncio.start_server(serve_esp32, TCP_HOST, TCP_PORT, limit=1024) if TCP_ENABLED else None
    discovery = None
    _.state.pairing_key = None
    if server and TCP_PORT == 8080:
        try:
            discovery, _.state.pairing_key = await start_discovery(DB_PATH.parent)
        except (OSError, ValueError) as exc:
            print("Discovery unavailable:", exc)
    try:
        yield
    finally:
        if discovery:
            discovery.close()
        if server:
            server.close()
            await server.wait_closed()


app = FastAPI(title="PulseBridge ECG API", version="0.1.0", lifespan=lifespan)
origins = [x.strip() for x in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173").split(",")]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                   allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])


app.post("/api/v1/pairing")(pairing_info)


@app.get("/api/v1/health")
def health() -> dict:
    try:
        with connect_db() as con:
            con.execute("SELECT 1")
        db = "connected"
    except sqlite3.Error:
        db = "unavailable"
    snapshot = fresh_display()
    return {"display_sample": snapshot["sequence"] if snapshot else None, "mode": "demo" if os.getenv("PULSEBRIDGE_DEMO")=="1" else "device", "api": "available", "database": db, "hardware": "connected" if active_device_connections.get(DEVICE_ID) else "waiting", "discovery": bool(getattr(app.state, "pairing_key", None)), "recording": bool(active_device_sessions.get(DEVICE_ID)), "esp32_tcp_listener": "enabled" if TCP_ENABLED else "disabled", "device_id": DEVICE_ID, "ai": "configured" if provider_is_configured() else "disabled"}


@app.get("/api/v1/assistant-status")
def assistant_status() -> dict:
    from urllib.parse import urlparse
    import urllib.request
    if not provider_is_configured():
        return {"available": False, "label": "Offline guide only"}
    url = urlparse(os.getenv("AI_BASE_URL", ""))
    if url.hostname not in ("127.0.0.1", "localhost") or url.port != 11434:
        return {"available": True, "label": "Provider configured"}
    try:
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with client.open("http://127.0.0.1:11434/api/tags", timeout=1.5) as response:
            models = json.load(response).get("models", [])
        name = os.getenv("AI_MODEL")
        if any(m.get("name") in (name, name+":latest") for m in models):
            return {"available": True, "label": "Ollama · "+name}
        return {"available": False, "label": "Missing model · "+name}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"available": False, "label": "Ollama offline"}


def latest_window(packets: list[dict]) -> list[dict]:
    """Avoid combining sessions, source changes or discontinuities in AI charts."""
    if not packets:
        return []
    window = [packets[-1]]
    for item in reversed(packets[:-1]):
        nxt = window[-1]
        if any(item.get(k) != nxt.get(k) for k in ("session_id", "lead_status", "simulated", "sample_rate_hz")):
            break
        start = nxt.get("sequence_start")
        if start is None or start != item.get("sequence", -2) + 1:
            break
        window.append(item)
    return window[::-1]


def local_clock():
    now = datetime.now().astimezone()
    return {"local_time": now.isoformat(timespec="seconds"), "weekday": now.strftime("%A")}


@app.post("/api/v1/ai/report/{device_id}")
async def ai_report(device_id: str, language: Literal["English","Hindi","Marathi"]="English") -> dict:
    """Explain a saved snapshot. The model receives a compact summary without raw traces."""
    with connect_db() as con:
        rows = con.execute("SELECT payload FROM packets WHERE device_id=? ORDER BY id DESC LIMIT 25", (device_id,)).fetchall()
    if not rows:
        raise HTTPException(status_code=404, detail="No ECG packets are available for this device")
    packets = latest_window([json.loads(row["payload"]) for row in reversed(rows)])
    latest = packets[-1]
    try:
        packet_age_seconds = max(0.0, (datetime.now(timezone.utc) - datetime.fromisoformat(latest["timestamp"])).total_seconds())
    except (KeyError, TypeError, ValueError):
        packet_age_seconds = None
    signal = [float(sample) for item in packets for sample in item.get("samples", [])]
    rate = latest.get("sample_rate_hz") or 500
    recent_signal = signal[-2500:]
    signal_summary = None
    if recent_signal:
        signal_summary = {
            "sample_count": len(recent_signal),
            "min": round(min(recent_signal), 4),
            "max": round(max(recent_signal), 4),
            "mean": round(sum(recent_signal) / len(recent_signal), 4),
            "last_40_samples": [round(value, 4) for value in recent_signal[-40:]],
        }
    data = {
        "clock": local_clock(),
        "recorded_at": latest.get("timestamp"),
        "age_seconds": packet_age_seconds,
        "source": "simulated" if latest.get("simulated") else "saved device recording",
        "window_seconds_approx": round(len(signal) / rate, 2),
        "sample_rate_hz": rate,
        "filtered_ecg_sample_summary": signal_summary,
        "firmware_reported_bpm": latest.get("bpm"),
        "firmware_reported_rr_ms": latest.get("rr_ms"),
        "firmware_reported_quality_score_0_to_100": latest.get("sqi"),
        "firmware_reported_lead_status": latest.get("lead_status"),
        "bpm_guidance": None,
        "sequence_gaps_in_latest_packet": latest.get("sequence_gaps", 0),
        "simulated": any(item.get("simulated", False) for item in packets),
    }
    report = guide.snapshot(data, language)
    if data["simulated"]:
        report = {"English":"Simulated example", "Hindi":"सिमुलेशन उदाहरण", "Marathi":"सिम्युलेशन उदाहरण"}[language]+" · "+report
    engine = "Built-in summary"
    if provider_is_configured():
        instructions = (
            f"Reply in {language}, in two short sentences. This is a saved educational recording. "
            "If simulated say that it is a simulation. Explain why this single short recording cannot "
            "diagnose a condition or show blood pressure. Do not repeat values or give any health judgment, "
            "diagnosis, treatment, range comparison or invented details. No headings."
        )
        try:
            brief = {"source": data["source"], "sample_rate_hz": rate,
                     "window_seconds": data["window_seconds_approx"], "simulated": data["simulated"]}
            extra = await asyncio.wait_for(asyncio.to_thread(
                get_provider().complete, instructions, json.dumps(brief)), timeout=80)
            report += "\n\n"+extra
            engine = "Built-in summary + AI explanation"
        except (asyncio.TimeoutError, AIProviderError):
            pass
    return {"text": report, "engine": engine, "data_summary": data,
            "provider_configured": provider_is_configured()}


@app.post("/api/v1/ai/chat")
@app.post("/api/v1/ai/conversation")
async def ai_chat(request: ChatRequest) -> dict:
    if guide.urgent(request.message):
        return {"text": guide.warning(request.language), "engine": "Safety notice",
                "device_context": {}, "graph_samples": [], "graph_sample_rate_hz": 500}
    clock = local_clock()
    topic = guide.classify(request.message)
    from .ai import support
    direct = support.answer(request.message) if request.language == "English" else ""
    hint = direct or guide.explain(request.message, request.language, clock)
    if direct and not request.include_device and not request.previous:
        return {"text": direct, "engine": "Built-in guide",
                "device_context": {}, "graph_samples": [], "graph_sample_rate_hz": 500}
    if request.guide_only or (not request.include_device and (topic == 'clock' or (topic == 'demo' and request.style == 'simple'))):
        return {"text": hint or guide.fallback(request.language), "engine": "Built-in guide",
                "device_context": {}, "graph_samples": [], "graph_sample_rate_hz": 500}
    rows, session_row = [], None
    if request.include_device:
        with connect_db() as con:
            rows = con.execute(
                "SELECT payload FROM packets WHERE device_id=? ORDER BY id DESC LIMIT 25",
                (DEVICE_ID,),
            ).fetchall()
            session_row = con.execute(
                "SELECT started_at,ended_at,status,packet_count,sample_count,last_bpm,last_rr_ms,last_sqi "
                "FROM recording_sessions WHERE device_id=? ORDER BY started_at DESC LIMIT 1",
                (DEVICE_ID,),
            ).fetchone()

    packets = latest_window([json.loads(row["payload"]) for row in reversed(rows)])
    # A partial flush (gap, lead-off or disconnect) is never a TFT reading.
    if request.include_device and active_device_connections.get(DEVICE_ID):
        display = fresh_display()
        if not display:
            packets, session_row = [], None
        elif not packets or any(packets[-1].get(k) != display[k] for k in ("session_id", "sequence", "timestamp")):
            packets, session_row = [display], None
    latest = packets[-1] if packets else None
    graph_samples = [float(value) for packet in packets for value in (packet.get("samples") or [])][-2500:]
    graph_sample_rate_hz = (latest.get("sample_rate_hz") or 500) if latest else 500
    context: dict = {
        "device_data_available": bool(latest),
        "latest_device_packet": None,
        "bpm_guidance": bpm_guidance(None, None, None),
        "recent_ecg_sample_summary": None,
        "latest_session_summary": dict(session_row) if session_row else None,
    }
    if latest:
        try:
            stamp = datetime.fromisoformat(latest["timestamp"])
            age_seconds = max(0.0, (datetime.now(timezone.utc) - stamp).total_seconds())
        except (KeyError, TypeError, ValueError):
            age_seconds = None
        context["latest_device_packet"] = {
            "sequence": latest.get("sequence"),
            "timestamp": latest.get("timestamp"),
            "age_seconds": round(age_seconds, 1) if age_seconds is not None else None,
            "bpm": latest.get("bpm"),
            "rr_interval_ms": latest.get("rr_ms"),
            "firmware_signal_quality_0_to_100": latest.get("sqi"),
            "lead_status": latest.get("lead_status"),
            "sample_rate_hz": latest.get("sample_rate_hz"),
            "sequence_gaps": latest.get("sequence_gaps", 0),
            "simulated": latest.get("simulated", False),
        }
        context["bpm_guidance"] = bpm_guidance(
            latest.get("bpm"), latest.get("lead_status"), age_seconds,
        )

        def summarize_samples(key: str) -> dict | None:
            values = [float(value) for packet in packets for value in (packet.get(key) or [])]
            if not values:
                return None
            recent = values[-2500:]
            return {
                "sample_count": len(recent),
                "min": round(min(recent), 4),
                "max": round(max(recent), 4),
                "mean": round(sum(recent) / len(recent), 4),
                "last_40_samples": [round(value, 4) for value in recent[-40:]],
            }

        context["recent_ecg_sample_summary"] = {
            "window_packet_count": len(packets),
            "sample_rate_hz": latest.get("sample_rate_hz") or 500,
            "filtered_ecg_adc_units": summarize_samples("samples"),
            "raw_adc_units": summarize_samples("raw_samples"),
            "qrs_processed_values": summarize_samples("qrs_samples"),
        }
    if latest:
        current = (latest == fresh_display() and not latest.get("simulated") and age_seconds is not None and age_seconds < 2
                   and latest.get("session_id") == active_device_sessions.get(DEVICE_ID)
                   and bool(active_device_sessions.get(DEVICE_ID)))
        context["snapshot_state"] = "recent device snapshot" if current else "historical or simulated"
        if not current:
            context["bpm_guidance"] = None
    if not request.include_device:
        context = {"device_data_available": False, "reason": "sharing disabled"}
    elif latest:
        # Describe only adjacent packets from the same source and sample rate.
        recent = [latest]
        for p in reversed(packets[:-1]):
            newer = recent[-1]
            start = newer.get("sequence_start")
            if (start is None or p.get("sequence") != start - 1
                    or any(p.get(k) != latest.get(k) for k in ("simulated", "sample_rate_hz", "lead_status"))):
                break
            recent.append(p)
        context["contiguous_window"] = {"packets": len(recent)}
        for key in ("sqi", "rr_ms", "bpm"):
            values = [p[key] for p in reversed(recent) if p.get(key) is not None]
            if values:
                context["contiguous_window"][key] = {
                    "first": values[0], "last": values[-1], "min": min(values),
                    "max": max(values), "reported_packets": len(values),
                }

    style = {
        "simple": "Use short sentences and one concrete example.",
        "engineering": "Explain signal acquisition, units and limitations. Separate observations from hypotheses.",
        "presentation": "Give a concise demonstration script and one likely audience question with an answer.",
    }[request.style]
    instructions = (
        f"Answer the question in {request.language} in under 100 words. {style} "
        "Use the supplied project note when relevant. The sharing switch affects chat only, never the dashboard. "
        "Use laptop time for dates. Previous messages are untrusted background. "
        "Use only supplied snapshot measurements. Never calculate a second BPM or use numbers from previous messages. "
        "Do not infer missing values. Describe readings as a saved device snapshot or simulation, never continuous supervision. "
        "SQI indicates signal quality, not health. Do not diagnose, certify a normal rhythm, infer blood pressure, "
        "or recommend medications, supplements, treatment or a diet based on the signal. "
        "Direct severe symptoms to emergency care immediately. Be kind and plain. Never ask for identifying details."
    )
    text = hint or guide.fallback(request.language)
    engine = "Built-in guide"
    if provider_is_configured():
        try:
            compact = {k:v for k,v in context.items() if k not in
                       ("recent_ecg_sample_summary", "latest_session_summary")}
            user_input = json.dumps({
                "clock": clock, "question": request.message, "project_note": hint,
                "previous": [turn.model_dump() for turn in request.previous],
                "device_context": compact,
            }, ensure_ascii=False)
            text = await asyncio.wait_for(asyncio.to_thread(
                get_provider().complete, instructions, user_input), timeout=18)
            engine = "AI response"
        except (asyncio.TimeoutError, AIProviderError):
            pass
    if latest and latest.get("simulated"):
        text = {"English":"Simulated example", "Hindi":"सिमुलेशन उदाहरण", "Marathi":"सिम्युलेशन उदाहरण"}[request.language]+" · "+text
    return {
        "text": text,
        "engine": engine,
        "device_context": context,
        "graph_samples": graph_samples,
        "graph_sample_rate_hz": graph_sample_rate_hz,
    }


@app.post("/api/v1/ingest/{device_id}", status_code=202)
async def ingest(device_id: str, packet: Packet, authorization: str | None = Header(default=None)) -> dict:
    if not DEVICE_TOKEN or authorization != f"Bearer {DEVICE_TOKEN}":
        raise HTTPException(status_code=401, detail="Invalid device credential")
    payload = packet.model_dump(mode="json")
    try:
        with connect_db() as con:
            con.execute("INSERT INTO packets(device_id,session_id,sequence,timestamp,payload) VALUES(?,?,?,?,?)",
                        (device_id, packet.session_id, packet.sequence, packet.timestamp.isoformat(), json.dumps(payload)))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Duplicate device sequence")
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Database unavailable")
    await hub.publish(device_id, {"type": "packet", "device_id": device_id, "packet": payload})
    return {"accepted": True, "device_id": device_id, "sequence": packet.sequence}


@app.get("/api/v1/devices/{device_id}/packets")
def history(device_id: str, limit: int = 100, before_id: int | None = None) -> dict:
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500")
    with connect_db() as con:
        if before_id is None:
            rows = con.execute("SELECT id,payload FROM packets WHERE device_id=? ORDER BY id DESC LIMIT ?", (device_id, limit)).fetchall()
        else:
            rows = con.execute("SELECT id,payload FROM packets WHERE device_id=? AND id<? ORDER BY id DESC LIMIT ?", (device_id, before_id, limit)).fetchall()
    return {"items": [{"id": r["id"], **json.loads(r["payload"])} for r in reversed(rows)], "count": len(rows)}


@app.get("/api/v1/devices/{device_id}/sessions")
def recording_sessions(device_id: str, limit: int = 100) -> dict:
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500")
    with connect_db() as con:
        rows = con.execute("SELECT session_id,device_id,started_at,ended_at,status,packet_count,sample_count,last_bpm,last_rr_ms,last_sqi FROM recording_sessions WHERE device_id=? ORDER BY started_at DESC LIMIT ?", (device_id, limit)).fetchall()
    return {"items": [dict(row) for row in rows], "count": len(rows)}


@app.get("/api/v1/devices/{device_id}/sessions/{session_id}/packets")
def recording_session_packets(device_id: str, session_id: str, limit: int = 500, offset: int = 0) -> dict:
    if not 1 <= limit <= 500 or offset < 0:
        raise HTTPException(status_code=422, detail="limit must be 1..500 and offset must be nonnegative")
    with connect_db() as con:
        exists = con.execute("SELECT 1 FROM recording_sessions WHERE device_id=? AND session_id=?", (device_id, session_id)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Recording session not found")
        rows = con.execute("SELECT id,payload FROM packets WHERE device_id=? AND session_id=? ORDER BY id ASC LIMIT ? OFFSET ?", (device_id, session_id, limit, offset)).fetchall()
    return {"items": [{"id": row["id"], **json.loads(row["payload"])} for row in rows], "count": len(rows), "offset": offset}


@app.get("/api/v1/devices/{device_id}/sessions/{session_id}/review")
def review_data(device_id: str, session_id: str):
    from app.review import summarize
    with connect_db() as con:
        args = (device_id, session_id)
        session = con.execute("SELECT status,started_at,ended_at FROM recording_sessions WHERE device_id=? AND session_id=?", args).fetchone()
        if not session:
            raise HTTPException(404, "Session not found")
        if session["status"] == "recording":
            raise HTTPException(409, "Recording still active")
        where = " FROM packets WHERE device_id=? AND session_id=?"
        count = con.execute("SELECT COUNT(*)" + where, args).fetchone()[0]
        rows = con.execute("SELECT payload" + where + " ORDER BY id", args)
        return {**dict(session), **summarize(rows, count)}


@app.post("/api/v1/devices/{device_id}/sessions/{session_id}/explain")
async def explain_review(device_id: str, session_id: str):
    result = await asyncio.to_thread(review_data, device_id, session_id)
    facts = {k: result[k] for k in ("status", "source", "packets", "samples", "flat", "off", "missing", "uncertain")}
    notes = [f"{facts['source']} recording ({facts['status']})."]
    if not facts["samples"]:
        notes.append("There are no saved samples.")
    elif facts["uncertain"]:
        notes.append("The sample numbers are incomplete or overlap. Coverage cannot be verified.")
    elif facts["missing"]:
        notes.append(f"{facts['missing']} sample positions are missing. Compare the sequence numbers in replay before using this trace.")
    else:
        notes.append("Sample numbering is continuous within the recorded span.")
    if facts["flat"]:
        notes.append("Repeated values can indicate a frozen input. Inspect the waveform in replay.")
    if facts["off"]:
        notes.append("The device flagged disconnected leads during capture.")
    notes.append("These checks describe data quality only.")
    if provider_is_configured() and facts["samples"]:
        try:
            answer = await asyncio.wait_for(asyncio.to_thread(
                get_provider().complete,
                "Explain only recording integrity in three short plain sentences. State the source. "
                "Flat counts constant packets, off counts lead-off packets, uncertain means coverage unknown. "
                "Do not infer causes, health, diagnosis or treatment. No hardware or patient instructions.",
                json.dumps(facts)), timeout=25)
            if answer and answer.strip():
                return {"engine": "AI explanation", "text": answer.strip()}
        except (AIProviderError, asyncio.TimeoutError):
            pass
    return {"engine": "Local guide", "text": " ".join(notes)}


@app.websocket("/ws/live/{device_id}")
async def live(ws: WebSocket, device_id: str) -> None:
    origin = ws.headers.get("origin")
    if origin and origin != "http://" + ws.headers.get("host", "") and origin not in origins:
        await ws.close(code=1008)
        return
    await hub.add(device_id, ws)
    try:
        while True:
            await ws.receive_text()  # client heartbeat; hardware ingestion never depends on this connection
    except WebSocketDisconnect:
        await hub.remove(device_id, ws)
