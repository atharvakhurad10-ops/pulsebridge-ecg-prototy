"""Loopback-only simulator bridge. No serial access or third-party packages."""
import argparse
import http.client
import ipaddress
import json
import math
import os
from pathlib import Path
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
NETWORKS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")]


def address(raw):
    ip = ipaddress.IPv4Address(raw)
    if not any(ip in n for n in NETWORKS) or ip.packed[-1] in (0,255):
        raise ValueError("Use a private IPv4 board address")
    return str(ip)


def request(ip, path):
    conn = http.client.HTTPConnection(address(ip),80,timeout=2)
    try:
        conn.request("GET", path,headers={"Connection":"close"})
        r=conn.getresponse()
        if r.status!=200:
            raise ValueError("Board unavailable")
        data=r.read(16385)
        if len(data)>16384:
            raise ValueError("Response too large")
        return data
    finally:
        conn.close()


def frame(raw):
    d=json.loads(raw)
    seq=d["seq"]
    if type(seq)!=int or not 0<seq<2**32 or seq%100:
        raise ValueError("Unexpected sample number")
    expected=[(60,1000,92),(75,800,88),(100,600,96)][((seq-1)//6000)%3]
    if (d["bpm"],d["rr"],d["quality"])!=expected:
        raise ValueError("Not the bench test sequence")
    wave=d["wave"]
    if not isinstance(wave,list) or len(wave)!=min(1500,seq) or not all(
        type(v)==int and -400<=v<=400 for v in wave):
        raise ValueError("Invalid bench waveform")
    return {k:d[k] for k in ("seq","bpm","rr","quality","wave")}


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self,status,obj,kind="application/json"):
        buf=obj if isinstance(obj,bytes) else json.dumps(obj,separators=(",",":")).encode()
        self.send_response(status)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(buf)))
        self.end_headers()
        self.wfile.write(buf)

    def allowed(self):
        return self.headers.get("Host")==self.server.host

    def do_GET(self):
        if self.allowed() and self.path in ("/","/index.html"):
            body=(ROOT/"PulseBridge-Studio.html").read_bytes()
            self.reply(200,body.replace(b'data-bridge="no"',b'data-bridge="yes"',1),"text/html; charset=utf-8")
        else:
            self.reply(404,{})

    def do_POST(self):
        if (not self.allowed() or self.headers.get("Origin")!="http://"+self.server.host
            or self.headers.get("Content-Type")!="application/json"
            or self.path not in ("/pair","/read")):
            return self.reply(403,{})
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<200:
                raise ValueError
            ip=address(json.loads(self.rfile.read(size))["ip"])
            if self.path=="/pair":
                page=request(ip,"/")
                if b"PulseBridge" not in page or b"SIMULATION ONLY" not in page:
                    raise ValueError
                f=frame(request(ip,"/frame"))
                self.server.paired=ip
            elif ip==self.server.paired:
                f=frame(request(ip,"/frame"))
            else:
                return self.reply(409,{})
        except (OSError,ValueError,TypeError,KeyError,http.client.HTTPException):
            return self.reply(502,{"error":"Check the PB-Bench simulator address and Wi-Fi."})
        self.reply(200,f)


def start(port=0):
    srv=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    srv.paired=None
    srv.host="127.0.0.1:"+str(srv.server_port)
    return srv


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8975)
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args()
    try:
        server=start(args.port)
    except OSError:
        raise SystemExit("Port busy. Close the earlier Studio window or choose --port 8976.")
    url="http://"+server.host+"/"
    print("PulseBridge Studio | Synthetic signals only\n"+url+"\nLeave this window open. Ctrl+C to stop.",flush=True)
    if not args.no_browser:
        threading.Timer(.35,webbrowser.open,args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
