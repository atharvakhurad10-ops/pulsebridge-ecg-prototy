import threading,unittest,json,http.client
from unittest.mock import patch
import serve
import tempfile
from pathlib import Path


class Test(unittest.TestCase):
    def test_reject(self):
        for a in ['127.0.0.1','example.org','8.8.8.8','192.168.1.1:90','169.254.169.254','0.0.0.0']:
            with self.assertRaises(ValueError): serve.address(a)
        for d in [dict(seq=100,bpm=72,rr=1000,quality=92,wave=[0]*100),
                  dict(seq=100,bpm=60,rr=1000,quality=92,wave=[0]*80)]:
            with self.assertRaises(ValueError):serve.frame(json.dumps(d))

    def test_profiles(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        srv=serve.start(db=Path(folder.name)/'test.db')
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        def post(op,status,data=None,cookie='',origin=srv.origin):
            conn=http.client.HTTPConnection(srv.host,timeout=5)
            conn.request('POST','/api/'+op,json.dumps(data or {}),
                         {'Content-Type':'application/json','Cookie':cookie,'Origin':origin})
            r=conn.getresponse()
            body=json.loads(r.read())
            conn.close()
            self.assertEqual(r.status,status,body)
            return r.getheader('Set-Cookie','').split(';')[0],body
        user=dict(name='first',password='synthetic12345')
        post('register',403,user,origin='https://example.org')
        post('session',401)
        a,doc=post('register',200,user)
        doc['doc']['journal'].append(dict(day='2027-01-01',note='test',active='',sleep='',water=''))
        post('sync',200,doc,a)
        post('sync',409,doc,a)
        b,other=post('register',200,dict(user,name='second'))
        self.assertEqual(other['doc']['journal'],[])
        post('sync',409,doc,b)
        packet=dict(seq=3,bpm=78,rr=770,wave=[-1,0,1])
        post('publish',401,dict(name='first',packet=packet))
        post('publish',400,dict(name='first',packet=dict(packet,wave=[9000000])),a)
        post('publish',200,dict(name='first',packet=packet),a)
        post('watch',409,dict(name='first'),b)
        self.assertEqual(post('watch',200,dict(name='second'),b)[1]['packets'],[])
        self.assertEqual(post('watch',200,dict(name='first'),a)[1]['packets'],[packet])
        post('end',200,dict(name='first'),a)
        self.assertEqual(post('watch',200,dict(name='first'),a)[1]['packets'],[])
        post('logout',200,cookie=a)
        post('session',401,cookie=a)
        post('login',401,dict(user,password='incorrect1234'))
        self.assertEqual(post('login',200,user)[1]['doc'],doc['doc'])
        srv.hosted=True
        self.assertEqual(post('session',200,cookie=b)[1]['doc'],other['doc'])
        conn=http.client.HTTPConnection(srv.host,timeout=3)
        conn.request('POST','/pair','{}')
        self.assertEqual(conn.getresponse().status,404)
        conn.close()

    def test_wifi(self):
        import bench_wifi
        from xml.etree import ElementTree
        for key in ['bad','<>1234567890',None,123]:
            with self.assertRaises(ValueError):bench_wifi.profile(key)
        xml=ElementTree.fromstring(bench_wifi.profile('abc123def456'))
        self.assertEqual(xml.findtext('.//{*}keyMaterial'),'ABC123DEF456')
        self.assertEqual(xml.findtext('.//{*}SSID/{*}name'),'PB-Bench')
        with tempfile.TemporaryDirectory() as folder:
            srv=serve.start(db=Path(folder)/'test.db')
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            try:
                srv.can_join=True
                def post(payload,origin=srv.origin):
                    conn=http.client.HTTPConnection(srv.host,timeout=3)
                    conn.request('POST','/join-bench',json.dumps(payload),
                                 {'Content-Type':'application/json','Origin':origin})
                    r=conn.getresponse()
                    self.assertNotIn(b'ABC123DEF456',r.read())
                    conn.close()
                    return r.status
                d={'key':'ABC123DEF456'}
                with patch.object(bench_wifi,'join') as join:
                    self.assertEqual(post(d,'https://elsewhere.example'),403)
                    self.assertEqual(post(dict(d,ssid='other')),400)
                    join.assert_not_called()
                    self.assertEqual(post(d),202)
                    join.assert_called_once_with(d['key'])
                    join.side_effect=OSError('offline')
                    self.assertEqual(post(d),503)
                    srv.hosted=True
                    self.assertEqual(post(d),404)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_http(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        srv=serve.start(db=Path(folder.name)/'test.db')
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        def api(path,host=srv.host,origin='http://'+srv.host):
            conn=http.client.HTTPConnection(srv.host,timeout=3)
            conn.request('GET' if path=='/' else 'POST',path,'{"ip":"192.168.4.1"}',
                         {'Content-Type':'application/json','Origin':origin,'Host':host})
            r=conn.getresponse()
            result=(r.status,r.read())
            conn.close()
            return result
        self.assertIn(b'data-bridge="yes"',api('/')[1])
        self.assertEqual(api('/pair',origin='http://other')[0],403)
        self.assertEqual(api('/pair',host='unknown')[0],403)
        self.assertEqual(api('/read')[0],409)
        data=json.dumps(dict(seq=100,bpm=60,rr=1000,quality=92,wave=[0]*100))
        with patch.object(serve,'request',side_effect=[b'PulseBridge SIMULATION ONLY',data,data,OSError()]):
            self.assertEqual(api('/pair')[0],200)
            self.assertEqual(api('/read')[0],200)
            self.assertEqual(api('/read')[0],502)


if __name__=='__main__':unittest.main()
