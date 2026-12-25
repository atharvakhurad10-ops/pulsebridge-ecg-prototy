"""Regression checks for device-mode measurements and assistant context."""
import asyncio
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import main


class DeviceTests(unittest.IsolatedAsyncioTestCase):
    async def test_boundary_and_lead_off(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(main, "DB_PATH", Path(tmp)/"test.db"), patch.object(main, "TCP_ENABLED", False):
            async with main.lifespan(main.app):
                with patch.object(main.hub, "publish", new_callable=AsyncMock) as publish:
                    reader = asyncio.StreamReader()
                    for i in range(43, 302):
                        rate = 0 if i <= 100 else 72.4 if i <= 200 else 88.3
                        reader.feed_data(f"{i},{i*2000},2000,5,1,{rate},801,90,{int(i==301)}\n".encode())
                    reader.feed_eof()
                    from unittest.mock import Mock
                    writer = Mock(wait_closed=AsyncMock())
                    await main.serve_esp32(reader, writer)
                events = [call.args[1] for call in publish.await_args_list]
                data = [event["packet"] for event in events if event.get("source") == "esp32"]
                self.assertEqual([(p["sequence"],p["bpm"]) for p in data],
                                 [(100,None),(200,72.4),(300,88.3)])
                self.assertEqual(events[-1]["type"],"session_ended")
                self.assertFalse(main.health()["recording"])
                self.assertEqual(main.health()["hardware"],"waiting")

    def test_disjoint_recordings(self):
        a = {"sequence": 100, "session_id": "a", "sample_rate_hz": 500}
        b = dict(a, sequence_start=101, sequence=200)
        self.assertEqual(main.latest_window([a,b]),[a,b])
        for key, value in [("session_id","b"), ("sample_rate_hz",250), ("sequence_start",105), ("simulated",True)]:
            other = {**b,key:value}
            self.assertEqual(main.latest_window([a,other]),[other])

    def test_clock_and_consent_defaults(self):
        clock = datetime.fromisoformat(main.local_clock()["local_time"])
        self.assertIsNotNone(clock.utcoffset())
        self.assertFalse(main.ChatRequest(message="Hi").include_device)

    def test_ollama_unavailable(self):
        with patch.dict("os.environ", AI_BASE_URL="http://127.0.0.1:11434", AI_MODEL="local"), patch.object(main,"provider_is_configured",return_value=True), patch("urllib.request.build_opener",side_effect=TimeoutError):
            self.assertFalse(main.assistant_status()["available"])
