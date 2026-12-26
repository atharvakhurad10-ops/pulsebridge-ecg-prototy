"""Local pairing. The ESP32 receives profile data only over USB."""
import asyncio
import hashlib
import hmac
import ipaddress
import re
import secrets
import socket
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


def addresses():
    # Prefer the adapter Windows routes through. UDP connect sends no datagram.
    candidates = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect(("192.0.2.1", 9))
            candidates.append(route.getsockname()[0])
    except OSError:
        pass
    try:
        candidates.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    networks = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
    return [ip for ip in dict.fromkeys(candidates) if any(ipaddress.ip_address(ip) in n for n in networks)]


class ReceiverDiscovery(asyncio.DatagramProtocol):
    def __init__(self, key):
        self.key = key

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, peer):
        if not re.fullmatch(rb"PB1 [0-9a-f]{32}", data):
            return
        if not ipaddress.ip_address(peer[0]).is_private:
            return
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
                route.connect(peer)
                address = route.getsockname()[0]
            message = data + b" " + address.encode()
            proof = hmac.new(self.key.encode(), message, hashlib.sha256).hexdigest()
            self.transport.sendto(proof.encode(), peer)
        except OSError:
            return


async def start_discovery(folder):
    path = Path(folder) / ".pulsebridge-key"
    if not path.exists():
        with path.open("x", encoding="ascii") as out:
            out.write(secrets.token_hex(32))
    key = path.read_text(encoding="ascii").strip()
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Invalid local pairing key")
    transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
        lambda: ReceiverDiscovery(key), local_addr=("0.0.0.0", 38081))
    return transport, key


def pairing_info(request: Request):
    host = request.headers.get("host")
    if (host not in ("127.0.0.1:8971", "127.0.0.1:8003")
            or request.headers.get("origin") != "http://"+host
            or request.headers.get("x-pulsebridge") != "usb"
            or request.client.host != "127.0.0.1"):
        raise HTTPException(403, "Use the local PulseBridge launcher")
    key = getattr(request.app.state, "pairing_key", None)
    if not key:
        raise HTTPException(503, "Discovery is offline. Check UDP port 38081.")
    ips = addresses()
    if not ips:
        raise HTTPException(503, "Join a private Wi-Fi network first.")
    return JSONResponse({"key": key, "addresses": ips}, headers={"Cache-Control": "no-store"})
