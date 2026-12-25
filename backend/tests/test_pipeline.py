"""Offline integration tests. No real network data or recordings required."""
import asyncio
import hashlib
import hmac
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from app import main
from app.pairing import ReceiverDiscovery


class PipelineTest(unittest.IsolatedAsyncioTestCase):
    async def test_discovery(self):
        loop = asyncio.get_running_loop()
        key = "a" * 64
        listener, _ = await loop.create_datagram_endpoint(
            lambda: ReceiverDiscovery(key), local_addr=("127.0.0.1", 0))
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.setblocking(False)
                query = b"PB1 " + b"0" * 32
                sock.sendto(query, listener.get_extra_info("sockname"))
                proof = await asyncio.wait_for(loop.sock_recv(sock, 100), 2)
                expected = hmac.new(key.encode(), query + b" 127.0.0.1", hashlib.sha256)
                self.assertEqual(proof, expected.hexdigest().encode())
        finally:
            listener.close()

    async def test_tcp_session(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(main, "DB_PATH", Path(tmp)/"check.sqlite3"), patch.object(main, "TCP_ENABLED", False):
            async with main.lifespan(main.app):
                done = asyncio.Event()

                async def handle(reader, writer):
                    await main.serve_esp32(reader, writer)
                    done.set()

                async with await asyncio.start_server(handle, "127.0.0.1", 0) as listener:
                    _, out = await asyncio.open_connection(*listener.sockets[0].getsockname())
                    out.write(b"invalid\n")
                    for i in [1,2,5,6,7]:
                        out.write(f"{i},{i*2000},2048,5,1,70,850,94,{int(i==7)}\n".encode())
                    await out.drain()
                    out.close()
                    await out.wait_closed()
                    await asyncio.wait_for(done.wait(), 3)
                import json
                with main.connect_db() as con:
                    session = con.execute("SELECT * FROM recording_sessions").fetchone()
                    packets = [json.loads(r[0]) for r in con.execute("SELECT payload FROM packets ORDER BY id")]
                self.assertEqual(session["status"], "completed")
                self.assertEqual(session["sample_count"], 4)
                self.assertEqual([p["sequence_start"] for p in packets], [1,5])
                self.assertEqual(packets[1]["sequence_gaps"], 2)
