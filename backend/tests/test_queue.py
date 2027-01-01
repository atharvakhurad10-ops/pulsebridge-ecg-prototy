import asyncio
import unittest
from app.main import Hub


class QueueTests(unittest.IsolatedAsyncioTestCase):
    async def test_overflow_counts_only_evicted_messages(self):
        hub = Hub()
        client = object()
        hub.clients["demo"] = {client}
        queue = hub.outboxes[client] = asyncio.Queue(maxsize=2)
        for i in range(4):
            await hub.publish("demo", {"id": i})
        self.assertEqual(hub.dropped, 2)
        self.assertEqual([queue.get_nowait()["id"] for _ in range(2)], [2, 3])
