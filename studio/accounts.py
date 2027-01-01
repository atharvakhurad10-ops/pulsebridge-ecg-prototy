"""Private simulator profiles. The per-user document is revision checked."""
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from http.cookies import SimpleCookie
from pathlib import Path

MAX_BODY=4_000_000


def connect(path):
    return sqlite3.connect(path,timeout=5)


def initialize(path):
    Path(path).parent.mkdir(exist_ok=True,parents=True)
    with closing(connect(path)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            name TEXT PRIMARY KEY, salt BLOB, digest BLOB,
            version INTEGER NOT NULL DEFAULT 0,
            data TEXT NOT NULL DEFAULT '{"saved":[],"journal":[]}'
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token BLOB PRIMARY KEY, name TEXT, expires INTEGER
        );
        """)


def derive(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=2**15,r=8,p=3,maxmem=64*1024*1024)


def validate(doc):
    if not isinstance(doc,dict) or set(doc)!={'saved','journal'}:
        return False
    if not isinstance(doc['saved'],list) or len(doc['saved'])>50:
        return False
    if not isinstance(doc['journal'],list) or len(doc['journal'])>1000:
        return False
    def number(x,lo,hi):
        return type(x) in (int,float) and lo<=x<=hi
    for s in doc['saved']:
        if not isinstance(s,dict) or s.get('format')!='pb-studio-1' or not number(s.get('date'),0,9e12):
            return False
        wave,frames=s.get('wave'),s.get('frames')
        if not isinstance(wave,list) or not 100<=len(wave)<=1500 or not all(number(x,-1000,1000) for x in wave):
            return False
        if not isinstance(frames,list) or not 1<=len(frames)<=120:
            return False
        prev=0
        for f in frames:
            if not isinstance(f,dict):return False
            seq=f.get('seq')
            if type(seq)!=int or not prev<seq<2**32 or seq%100:return False
            if any(not number(f.get(key),0,limit) for key,limit in [('rr',5000),('quality',100),('bpm',300)]):
                return False
            prev=seq
    return all(isinstance(e,dict) and set(e)=={'day','sleep','water','active','note'} and
               all(isinstance(v,str) and len(v)<=300 for v in e.values()) for e in doc['journal'])


def session_key(raw):
    return hashlib.sha256(raw.encode()).digest()


def handle(handler,op):
    srv=handler.server
    def send(status,message):
        return handler.reply(status,{"message":message})
    if handler.headers.get("Origin")!=srv.origin or handler.headers.get("Content-Type")!="application/json":
        return send(403,'Request blocked')
    try:
        length=int(handler.headers.get('Content-Length','0'))
        if length<2 or length>MAX_BODY:return send(413,'Workspace exceeds the storage limit')
        data=json.loads(handler.rfile.read(length))
        if not isinstance(data,dict):raise ValueError
        cookie=SimpleCookie(handler.headers.get("Cookie","")).get("pb_session")
        key=session_key(cookie.value if cookie else "")
    except (ValueError,RecursionError):
        return send(400,"Invalid data")
    now=int(time.time())
    with closing(connect(srv.db)) as db,db:
        if op in ('register','login'):
            name=data.get('name')
            password=data.get('password')
            if not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{3,32}',name) or not isinstance(password,str) or not 12<=len(password)<=128:
                return send(400,'Use a 3–32 character username and a 12–128 character password.')
            name=name.lower()
            with srv.guard:
                srv.attempts=[t for t in srv.attempts if t>now-60]
                if len(srv.attempts)>=20:return send(429,'Please wait a minute and retry.')
                srv.attempts.append(now)
                if op=='register':
                    salt=secrets.token_bytes(16)
                    try:
                        db.execute('INSERT INTO users(name,salt,digest) VALUES(?,?,?)',(name,salt,derive(password,salt)))
                    except sqlite3.IntegrityError:
                        return send(409,'Username unavailable')
                else:
                    row=db.execute('SELECT salt,digest FROM users WHERE name=?',(name,)).fetchone()
                    check=derive(password,row[0] if row else bytes(16))
                    if not row or not hmac.compare_digest(check,row[1]):
                        return send(401,'Sign-in failed')
            token=secrets.token_urlsafe(32)
            db.execute('DELETE FROM sessions WHERE expires<=? OR token=?',(now,key))
            db.execute('INSERT INTO sessions VALUES(?,?,?)',(session_key(token),name,now+28800))
            db.commit()
            handler.new_cookie='pb_session='+token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800'+('; Secure' if srv.hosted else '')
        elif op=='logout':
            db.execute('DELETE FROM sessions WHERE token=?',(key,))
            db.commit()
            handler.new_cookie='pb_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'+('; Secure' if srv.hosted else '')
            return send(200,'Signed out')
        else:
            row=db.execute('SELECT name FROM sessions WHERE token=? AND expires>?',(key,now)).fetchone()
            if not row:return send(401,'Sign in to continue')
            name=row[0]
        if op in ('publish','watch','end'):
            if data.get('name')!=name:return send(409,'Account changed')
            return polar(handler,op,name,key,data,send)
        if op=='sync':
            if name!=data.get('name') or type(data.get('version'))!=int:
                return send(409,'Account changed. Export your work and reload.')
            if not validate(data.get('doc')):return send(400,'Invalid records or journal limit reached')
            payload=json.dumps(data['doc'],ensure_ascii=False,separators=(',',':'),allow_nan=False)
            if len(payload.encode())>MAX_BODY-1024:return send(413,'Workspace exceeds the storage limit')
            updated=db.execute('UPDATE users SET data=?,version=version+1 WHERE name=? AND version=?',
                               (payload,name,data['version']))
            if updated.rowcount!=1:return send(409,'Another tab saved changes. Export your work and reload.')
            db.commit()
            return handler.reply(200,{'version':data['version']+1})
        payload,version=db.execute('SELECT data,version FROM users WHERE name=?',(name,)).fetchone()
        return handler.reply(200,{'name':name,'version':version,'doc':json.loads(payload)})


def polar(handler,op,name,key,data,send):
    """Optional private relay. Retain up to three seconds in RAM only."""
    srv=handler.server
    with srv.stream_lock:
        now=time.monotonic()
        stream=srv.streams.get(name)
        if stream and now-stream[-1][0]>=3:
            srv.streams.pop(name,None)
            stream=None
        if op=='watch':
            packets=[f for t,owner,f in stream or [] if now-t<3]
            return handler.reply(200,{'packets':packets})
        if op=='end':
            if stream and stream[-1][1]==key:srv.streams.pop(name,None)
            return send(200,'Stopped')
        f=data.get('packet')
        if not isinstance(f,dict) or set(f)!={'seq','bpm','rr','wave'}:
            return send(400,'Invalid packet')
        def within(n,limit):
            return type(n)==int and 0<=n<=limit
        wave=f['wave']
        if not (isinstance(wave,list) and 1<=len(wave)<=100 and
                all(type(v)==int and -8388608<=v<8388608 for v in wave) and
                within(f['seq'],4294967295) and f['seq']>=len(wave) and
                within(f['bpm'],65535) and within(f['rr'],65535)):
            return send(400,'Invalid samples')
        if stream and (stream[-1][1]!=key or stream[-1][2]['seq']>=f['seq']):
            return send(409,'Another stream is active. Stop it and wait three seconds.')
        srv.streams[name]=[(t,k,v) for t,k,v in stream or [] if now-t<3][-15:]+[(now,key,f)]
        if not stream:
            def expire():
                with srv.stream_lock:
                    items=srv.streams.get(name)
                    if not items:return
                    current=time.monotonic()
                    items=[item for item in items if current-item[0]<3]
                    if not items:
                        srv.streams.pop(name,None)
                        return
                    srv.streams[name]=items
                    threading.Timer(3-(current-items[0][0]),expire).start()
            timer=threading.Timer(3,expire)
            timer.daemon=True
            timer.start()
    return send(200,'Accepted')
