"""Read-only ingress preview. Does not talk to Core or Supervisor APIs."""
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import signal
import sys
from threading import BoundedSemaphore
from urllib.parse import urlsplit

INGRESS_PEER = "172.30.32.2"
PAGE = Path(__file__).with_name("index.html").read_bytes()


class IngressServer(ThreadingHTTPServer):
    """Keep stalled requests independent without creating unbounded threads."""

    def __init__(self, address, handler):
        self._slots = BoundedSemaphore(16)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


class PreviewHandler(BaseHTTPRequestHandler):
    allowed_peer = INGRESS_PEER

    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.client_address[0] != self.allowed_peer:
            self.send_error(HTTPStatus.FORBIDDEN)
            return False
        return True

    def log_message(self, *_args):
        # Avoid recording request URLs and headers, including ingress metadata.
        pass

    def _serve(self, *, body):
        try:
            route = urlsplit(self.path).path
        except ValueError:
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        if route == "/":
            content_type, payload = "text/html; charset=utf-8", PAGE
        elif route == "/healthz":
            content_type, payload = "application/json", b'{"status":"ok"}\n'
        else:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'self'")
        self.end_headers()
        if body:
            self.wfile.write(payload)

    def do_GET(self):
        self._serve(body=True)

    def do_HEAD(self):
        self._serve(body=False)


def main():
    signal.signal(signal.SIGTERM, lambda *_args: sys.exit(0))
    with IngressServer(("0.0.0.0", 8099), PreviewHandler) as server:
        print("Agentic Smart Home preview is ready for HA ingress.", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
