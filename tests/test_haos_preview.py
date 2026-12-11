import http.client
import importlib.util
from pathlib import Path
import threading
import unittest

PATH = Path(__file__).resolve().parents[1] / "agentic_smart_home" / "server.py"
SPEC = importlib.util.spec_from_file_location("haos_preview", PATH)
app = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(app)


class TestIngressPreview(unittest.TestCase):
    def request(self, handler, path="/", method="GET", headers=None):
        with app.HTTPServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
            try:
                conn.request(method, path, headers=headers or {})
                response = conn.getresponse()
                return response.status, dict(response.getheaders()), response.read()
            finally:
                conn.close()
                server.shutdown()
                thread.join()

    def ingress_handler(self):
        class SimulatedIngress(app.PreviewHandler):
            allowed_peer = "127.0.0.1"
        return SimulatedIngress

    def test_real_handler_rejects_direct_client_even_with_spoofed_header(self):
        self.assertEqual(app.PreviewHandler.allowed_peer, "172.30.32.2")
        status, _, body = self.request(
            app.PreviewHandler, headers={"X-Forwarded-For": "172.30.32.2"}
        )
        self.assertEqual(status, 403)
        self.assertNotIn(b"Agentic Smart Home", body)

    def test_sidebar_root_displays_preview_and_not_connected(self):
        status, headers, body = self.request(self.ingress_handler(), "/?sidebar=1")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'self'", headers["Content-Security-Policy"])
        self.assertIn(b"App is running", body)
        self.assertIn(b"No devices or AI providers are connected", body)

    def test_health_is_read_only_and_head_has_no_body(self):
        handler = self.ingress_handler()
        self.assertEqual(self.request(handler, "/healthz")[2], b'{"status":"ok"}\n')
        status, headers, body = self.request(handler, "/healthz", "HEAD")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(body, b"")
        self.assertGreaterEqual(self.request(handler, "/", "POST")[0], 400)

    def test_unknown_paths_are_not_served(self):
        self.assertEqual(self.request(self.ingress_handler(), "/missing")[0], 404)
