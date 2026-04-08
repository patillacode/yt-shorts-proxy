import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import cache
import notify
from detect import detect_short, resolve_channel

PORT = int(os.environ.get("PORT", "8080"))

tracker = notify.ErrorTracker()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # suppress noisy default access logging

    def send_json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        if parsed.path == "/health":
            self.send_json({"status": "ok"})

        elif parsed.path == "/videos":
            video_id = params.get("id", [""])[0]
            if not video_id:
                self.send_json({"error": "missing id"}, 400)
                return
            try:
                short = detect_short(video_id)
            except Exception as e:
                tracker.record_failure(video_id, str(e))
                short = False
            self.send_json({
                "items": [{
                    "id": video_id,
                    "short": {"available": short},
                    "contentDetails": {"duration": 0 if short else 999999},
                }]
            })

        elif parsed.path == "/channels":
            handle = params.get("handle", [""])[0]
            if not handle:
                self.send_json({"error": "missing handle"}, 400)
                return
            channel_id = resolve_channel(handle)
            if channel_id:
                self.send_json({"items": [{"id": channel_id}]})
            else:
                self.send_json({"items": []}, 404)

        else:
            self.send_json({"error": "not found"}, 404)


def make_server(port: int = PORT) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


if __name__ == "__main__":
    os.makedirs(os.path.dirname(cache.DB_PATH), exist_ok=True)
    cache.init_db()
    server = make_server()
    print(f"yt-shorts-proxy listening on :{PORT}", file=sys.stderr)
    server.serve_forever()
