"""From backend, run python -m unittest discover -s tests -p test_conversation.py."""
import json
import sqlite3
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from pydantic import ValidationError

from app import main


class ConversationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE packets (id INTEGER PRIMARY KEY, device_id, payload);
            CREATE TABLE recording_sessions (
                device_id, started_at, ended_at, status, packet_count,
                sample_count, last_bpm, last_rr_ms, last_sqi
            );
        """)
        for seq in [1, 5, 6]:
            packet = dict(sequence=seq, sequence_start=seq, samples=[seq],
                          bpm=70 + seq, sqi=85, lead_status="connected",
                          timestamp=datetime.now(timezone.utc).isoformat())
            self.db.execute("INSERT INTO packets(device_id,payload) VALUES(?,?)",
                            (main.DEVICE_ID, json.dumps(packet)))
        self.connect = self.enterContext(patch.object(main, "connect_db", return_value=self.db))
        self.enterContext(patch.object(main, "provider_is_configured", return_value=True))
        provider = self.enterContext(patch.object(main, "get_provider"))
        self.complete = provider.return_value.complete
        self.complete.return_value = "Example"

    async def test_question_only(self):
        result = await main.ai_chat(main.ChatRequest(message="test", include_device=False))
        self.connect.assert_not_called()
        data = json.loads(self.complete.call_args.args[1])
        self.assertFalse(data["device_context"]["device_data_available"])
        self.assertEqual(data["previous"], [])
        self.assertEqual(result["graph_samples"], [])

    async def test_followup_and_gap(self):
        previous = [{"question": "prior", "answer": "example"}]
        await main.ai_chat(main.ChatRequest(message="test", previous=previous,
                                           include_device=True, style="engineering"))
        data = json.loads(self.complete.call_args.args[1])
        self.assertEqual(data["previous"], previous)
        window = data["device_context"]["contiguous_window"]
        self.assertEqual(window["packets"], 2)
        self.assertEqual(window["bpm"]["min"], 75)

    def test_history_limit(self):
        with self.assertRaises(ValidationError):
            main.ChatRequest(message="test", previous=[{"question": "a", "answer": "b"}] * 4)
