"""Local, synthetic regression loop. No board, Bluetooth, account or external service required."""
import argparse, json, os, subprocess, sys, tempfile, threading, time, webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
jobs=[
 ('PB-Bench dashboard',['node','hardware/bench/test.cjs']),
 ('Waveform classifier',['node','studio/loop_checks.cjs','classifier']),
 ('H10 and USB packets',['node','studio/loop_checks.cjs','packets']),
 ('Backend and private relay',[sys.executable,'-B','studio/test_bridge.py','-v']),
]
lock=threading.Condition()
state=dict(mode='running',cycle=0,passed=0,failed=0,next=0,history=[],lastFailure=None,
           rows=[dict(name=name,status='pending',detail='',ms=0) for name,_ in jobs])

def check(cmd):
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(os.environ,TMP=tmp,TEMP=tmp,TMPDIR=tmp,PYTHONUTF8='1')
        r=subprocess.run(cmd,cwd=ROOT,env=env,timeout=30,stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT,encoding='utf8',errors='replace')
        return r.returncode==0,r.stdout.strip()[-1500:]

def run():
    start=time.monotonic()
    with lock:
        state['cycle']+=1
        state['next']=0
        for row in state['rows']:row.update(status='pending',ms=0)
    for row,(_,cmd) in zip(state['rows'],jobs):
        with lock:row.update(status='testing',detail='')
        t=time.monotonic()
        try:ok,detail=check(cmd)
        except Exception as exc:ok,detail=False,str(exc)
        with lock:
            row.update(status='passed' if ok else 'failed',detail=detail,ms=round((time.monotonic()-t)*1000))
            if not ok:state['lastFailure']=dict(row,cycle=state['cycle'])
    with lock:
        ok=all(row['status']=='passed' for row in state['rows'])
        state['passed' if ok else 'failed']+=1
        state['history']=(state['history']+[dict(cycle=state['cycle'],ok=ok,
                         ms=round((time.monotonic()-start)*1000),at=int(time.time()))])[-60:]
        print('Cycle',state['cycle'],'PASS' if ok else 'FAIL',flush=True)
        if not ok:print(ascii(state['lastFailure']),flush=True)
    return ok

def worker():
    while True:
        with lock:
            lock.wait_for(lambda:state['mode']!='paused')
            if state['mode']=='stopping':break
        run()
        with lock:
            if state['mode']=='running':
                state['next']=time.time()+args.interval
                lock.wait_for(lambda:state['mode']!='running' or not state['next'],args.interval)
    server.shutdown()

class App(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,kind,data):
        self.send_response(200)
        self.send_header('Content-Type',kind)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.headers.get('Host')!=host:return self.send_error(403)
        if self.path=='/':return self.reply('text/html; charset=utf-8',(HERE/'loop.html').read_bytes())
        if self.path!='/state':return self.send_error(404)
        with lock:data=json.dumps(state).encode()
        self.reply('application/json',data)
    def do_POST(self):
        if self.headers.get('Host')!=host or self.headers.get('Origin')!='http://'+host:
            return self.send_error(403)
        action={'/pause':'paused','/resume':'running','/stop':'stopping'}.get(self.path)
        if not action:return self.send_error(404)
        with lock:
            if state['mode']!='stopping':
                state.update(mode=action,next=0)
                lock.notify_all()
        self.reply('application/json',b'{}')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--once',action='store_true')
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--interval',type=int,default=30)
    args=parser.parse_args()
    if args.once:sys.exit(0 if run() else 1)
    if args.interval<5:parser.error('Use a delay of at least 5 seconds')
    host='127.0.0.1:8977'
    url='http://'+host+'/'
    try:server=ThreadingHTTPServer(('127.0.0.1',8977),App)
    except OSError:sys.exit('Port 8977 busy. Check '+url)
    print('PulseBridge tests',url,'Ctrl+C to stop',flush=True)
    threading.Thread(target=worker,daemon=True).start()
    if not args.no_browser:threading.Timer(.35,webbrowser.open,args=(url,)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
