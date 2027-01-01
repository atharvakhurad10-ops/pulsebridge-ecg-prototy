import threading,unittest,json,http.client
from unittest.mock import patch
import serve


class Test(unittest.TestCase):
    def test_reject(self):
        for a in ['127.0.0.1','example.org','8.8.8.8','192.168.1.1:90','169.254.169.254','0.0.0.0']:
            with self.assertRaises(ValueError): serve.address(a)
        for d in [dict(seq=100,bpm=72,rr=1000,quality=92,wave=[0]*100),
                  dict(seq=100,bpm=60,rr=1000,quality=92,wave=[0]*80)]:
            with self.assertRaises(ValueError):serve.frame(json.dumps(d))

    def test_http(self):
        srv=serve.start()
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
