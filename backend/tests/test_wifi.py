"""Bench-only integration tests for Wi-Fi discovery and display snapshots."""
import asyncio
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from app import main, pairing


class NetworkTests(unittest.IsolatedAsyncioTestCase):
    def test_hint(self):
        with patch.object(pairing.socket, "socket") as udp, patch.object(
                pairing.socket, "gethostbyname_ex", return_value=("pc", [], [
                    "127.0.0.1", "169.254.1.3", "192.168.1.5", "172.20.10.3"])):
            udp.return_value.__enter__.return_value.getsockname.return_value = ("172.20.10.3", 5000)
            self.assertEqual(pairing.addresses(), ["172.20.10.3", "192.168.1.5"])

    async def test_display_chat_and_loss(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(main, "DB_PATH", Path(folder)/"bench.db"), \
                patch.object(main, "TCP_ENABLED", False), patch.object(main, "provider_is_configured", return_value=False):
            async with main.lifespan(main.app):
                reader = asyncio.StreamReader()
                writer = Mock(wait_closed=AsyncMock())
                event = asyncio.Event()

                async def publish(_, message):
                    if message["type"] in ("packet", "session_ended"):
                        event.set()

                async def ask():
                    result = await main.ai_chat(main.ChatRequest(message="Explain my current signal", include_device=True))
                    return result["device_context"]["latest_device_packet"]

                with patch.object(main.hub, "publish", publish):
                    task = asyncio.create_task(main.serve_esp32(reader, writer))
                    try:
                        reader.feed_data(b"PB1:IDLE\n")
                        await asyncio.sleep(.05)
                        self.assertFalse(main.health()["recording"])
                        self.assertIsNone(main.health()["display_sample"])
                        for i in range(1, 101):
                            reader.feed_data(f"{i},{2000*i},2100,10,1,83.2,721,89,0\n".encode())
                        await asyncio.wait_for(event.wait(), 3)
                        self.assertEqual(main.health()["display_sample"], 100)
                        snapshot = await ask()
                        self.assertEqual((snapshot["sequence"], snapshot["bpm"], snapshot["rr_interval_ms"],
                                          snapshot["firmware_signal_quality_0_to_100"]), (100, 83.2, 721, 89))
                        event.clear()
                        reader.feed_data(b"101,202000,2000,10,1,97,619,85,0\n103,206000,2000,10,1,95,631,89,0\n")
                        await asyncio.sleep(.05)
                        self.assertEqual((await ask())["bpm"], 83.2)
                        main.display_packets[main.DEVICE_ID]["timestamp"] = (
                            datetime.now(timezone.utc)-timedelta(seconds=3)).isoformat()
                        self.assertIsNone(main.health()["display_sample"])
                        self.assertIsNone(await ask())
                        reader.feed_data(b"104,208000,2000,10,1,0,0,0,1\n")
                        await asyncio.wait_for(event.wait(), 3)
                        self.assertIsNone(await ask())
                    finally:
                        reader.feed_eof()
                        await task
                    self.assertFalse(main.fresh_display())
