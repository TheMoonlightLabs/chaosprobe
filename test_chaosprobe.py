import http.server
import threading
import unittest
from chaosprobe import probe


class _Handler(http.server.BaseHTTPRequestHandler):
    mode = "healthy"

    def do_GET(self):
        if self.mode == "flaky":
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b"Internal Server Error")
        else:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')

    def do_POST(self):
        self.send_response(400)
        self.end_headers()
        self.wfile.write(b'{"error":"bad request"}')

    def do_PUT(self):
        self.send_response(405)
        self.end_headers()

    def do_DELETE(self):
        self.send_response(405)
        self.end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def log_message(self, format, *args):
        pass


class TestChaosProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_healthy_endpoint_passes(self):
        _Handler.mode = "healthy"
        res = probe(f"http://127.0.0.1:{self.port}/health", requests_n=10, concurrency=4)
        self.assertEqual(res["sla"]["verdict"], "PASS")
        self.assertEqual(res["edge_fuzz"]["five_xx_count"], 0)
        self.assertEqual(res["burst_load"]["error_rate"], 0.0)

    def test_flaky_endpoint_fails(self):
        _Handler.mode = "flaky"
        res = probe(f"http://127.0.0.1:{self.port}/health", requests_n=10, concurrency=4)
        self.assertEqual(res["sla"]["verdict"], "FAIL")
        self.assertGreater(res["burst_load"]["error_rate"], 0.05)

    def test_invalid_probe_bounds_and_url_raise(self):
        with self.assertRaises(ValueError):
            probe(f"http://127.0.0.1:{self.port}/health", requests_n=0, concurrency=4)
        with self.assertRaises(ValueError):
            probe(f"http://127.0.0.1:{self.port}/health", requests_n=5, concurrency=0)
        with self.assertRaises(ValueError):
            probe("file:///etc/passwd", requests_n=5, concurrency=2)
        with self.assertRaises(ValueError):
            probe(f"http://127.0.0.1:{self.port}/health", max_error_rate=1.5)


if __name__ == "__main__":
    unittest.main()
