import http.client
import socket
import threading
import unittest

from agentic_smart_home import server as app


class SimulatedIngress(app.PreviewHandler):
    allowed_peer = "127.0.0.1"


class TestIngressPreview(unittest.TestCase):
    def request(self, handler, path="/", method="GET", headers=None):
        with app.IngressServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            try:
                conn.request(method, path, headers=headers or {})
                response = conn.getresponse()
                return response.status, dict(response.getheaders()), response.read()
            finally:
                conn.close()
                server.shutdown()
                thread.join()

    def test_real_handler_rejects_direct_client_even_with_spoofed_header(self):
        self.assertEqual(app.PreviewHandler.allowed_peer, "172.30.32.2")
        status, _, body = self.request(
            app.PreviewHandler, headers={"X-Forwarded-For": "172.30.32.2"}
        )
        self.assertEqual(status, 403)
        self.assertNotIn(b"Agentic Smart Home", body)

    def test_sidebar_root_displays_preview_and_not_connected(self):
        status, headers, body = self.request(SimulatedIngress, "/?sidebar=1")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'self'", headers["Content-Security-Policy"])
        self.assertIn(b"App is running", body)
        self.assertIn(b"No devices or AI providers are connected", body)

    def test_health_is_read_only_and_head_has_no_body(self):
        handler = SimulatedIngress
        self.assertEqual(self.request(handler, "/healthz")[2], b'{"status":"ok"}\n')
        status, headers, body = self.request(handler, "/healthz", "HEAD")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(body, b"")
        self.assertGreaterEqual(self.request(handler, "/", "POST")[0], 400)

    def test_unknown_paths_are_not_served(self):
        self.assertEqual(self.request(SimulatedIngress, "/missing")[0], 404)

    def test_get_and_head_share_ingress_headers_without_echoing_queries(self):
        handler = SimulatedIngress
        for route in ("/", "/healthz"):
            with self.subTest(route=route):
                target = route + "?token=private-marker"
                status, headers, body = self.request(handler, target)
                head_status, head, empty = self.request(handler, target, "HEAD")
                self.assertEqual((status, head_status, empty), (200, 200, b""))
                self.assertEqual(int(head["Content-Length"]), len(body))
                self.assertNotIn(b"private-marker", body)
                for field in ("Content-Type", "Cache-Control", "X-Content-Type-Options",
                              "Content-Length", "Content-Security-Policy"):
                    self.assertEqual(headers[field], head[field])
        self.assertEqual(self.request(handler, "fake://[broken/")[0], 400)
        self.assertEqual(self.request(app.PreviewHandler, "/healthz", "HEAD")[0], 403)

    def test_incomplete_client_does_not_block_health(self):
        accepted = threading.Event()

        class Handler(SimulatedIngress):
            def setup(self):
                super().setup()
                accepted.set()

        with app.IngressServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.02,))
            thread.start()
            try:
                with socket.create_connection(("127.0.0.1", server.server_port), timeout=10):
                    self.assertTrue(accepted.wait(10))
                    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
                    try:
                        conn.request("GET", "/healthz")
                        self.assertEqual(conn.getresponse().read(), b'{"status":"ok"}\n')
                    finally:
                        conn.close()
            finally:
                server.shutdown()
                thread.join()
