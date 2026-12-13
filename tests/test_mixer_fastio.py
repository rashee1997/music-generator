"""Mixer UI server speed: answers are gzipped for clients that accept it, one connection serves many requests
(HTTP/1.1 keep-alive), an error closes its connection, and HEAD answers a file's headers without its body."""
import gzip
import http.client
import os
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)


class FastIO(unittest.TestCase):
    def test_accepts_gzip(self):
        import fastio
        self.assertTrue(fastio.accepts_gzip('gzip, deflate, br'))
        self.assertTrue(fastio.accepts_gzip('br;q=1, gzip;q=0.5'))
        self.assertFalse(fastio.accepts_gzip('gzip;q=0'))
        self.assertFalse(fastio.accepts_gzip(''))
        self.assertFalse(fastio.wants_gzip('gzip', 'audio/wav', 10 ** 6))
        self.assertFalse(fastio.wants_gzip('gzip', 'application/json', 10))
        self.assertTrue(fastio.wants_gzip('gzip', 'text/javascript; charset=utf-8', 5000))

    def test_gzip_file_cached_per_version(self):
        import fastio
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as fh:
            fh.write('x' * 5000)
        try:
            a = fastio.gzip_file(fh.name, '"1"')
            self.assertIs(a, fastio.gzip_file(fh.name, '"1"'))
            self.assertEqual(gzip.decompress(a), b'x' * 5000)
        finally:
            os.unlink(fh.name)


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        from http.server import ThreadingHTTPServer
        cls.web = tempfile.mkdtemp()
        with open(os.path.join(cls.web, 'big.js'), 'w') as fh:
            fh.write('// code\n' * 2000)
        server.WEB['dir'] = cls.web
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_keepalive_gzip_head(self):
        c = http.client.HTTPConnection('127.0.0.1', self.port)
        c.request('GET', '/big.js', headers={'Accept-Encoding': 'gzip'})
        r = c.getresponse(); body = r.read()
        self.assertEqual(r.status, 200)
        self.assertEqual(r.getheader('Content-Encoding'), 'gzip')
        self.assertEqual(gzip.decompress(body), b'// code\n' * 2000)
        sock = c.sock
        c.request('GET', '/big.js')                       # same connection, no gzip asked
        r = c.getresponse(); body = r.read()
        self.assertIs(c.sock, sock)
        self.assertIsNone(r.getheader('Content-Encoding'))
        self.assertEqual(len(body), 16000)
        c.request('HEAD', '/big.js')
        r = c.getresponse(); body = r.read()
        self.assertEqual((r.status, body, r.getheader('Content-Length')), (200, b'', '16000'))
        c.request('GET', '/missing.js')
        r = c.getresponse(); r.read()
        self.assertEqual((r.status, r.getheader('Connection')), (404, 'close'))


if __name__ == '__main__':
    unittest.main()
