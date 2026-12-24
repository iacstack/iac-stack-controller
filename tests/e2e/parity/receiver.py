"""Disposable metadata-only Alertmanager receiver; no forwarding capability."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import datetime
import json
import threading

events = []
lock = threading.Lock()


class Receiver(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, value, status=200):
        payload = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/healthz":
            return self.answer({"ok": True})
        if self.path == "/events":
            with lock:
                return self.answer({"events": events})
        self.answer({"error": "not found"}, 404)

    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        if self.path != "/alerts" or size < 1 or size > 1048576:
            return self.answer({"error": "invalid request"}, 400)
        try:
            data = json.loads(self.rfile.read(size))
        except (ValueError, UnicodeDecodeError):
            return self.answer({"error": "invalid json"}, 400)
        clean = []
        for alert in data.get("alerts", [])[:100]:
            labels = alert.get("labels", {})
            clean.append(
                {
                    "status": alert.get("status"),
                    "labels": {
                        k: labels[k]
                        for k in ["alertname", "severity", "cluster", "job", "namespace", "stack", "fixture"]
                        if k in labels
                    },
                }
            )
        with lock:
            events.append(
                {
                    "receivedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "status": data.get("status"),
                    "alerts": clean,
                }
            )
            del events[:-100]
        self.answer({"accepted": len(clean)})


ThreadingHTTPServer(("0.0.0.0", 8080), Receiver).serve_forever()
