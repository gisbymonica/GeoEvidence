"""Serve the explorer and broker read-only GeoNeMo catalog searches on loopback."""
import argparse
import json
import math
import os
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

from seed import COLLECTION, fetch


class Explorer(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def response(self, payload, status=200):
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if urlsplit(self.path).path == "/api/config":
            return self.response({"catalogEnabled": True})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/catalog":
            return self.response({"error": "Not found"}, 404)
        # Same-origin only; local development credentials stay on the server.
        origin = self.headers.get("Origin")
        if origin and origin not in {f"http://127.0.0.1:{self.server.server_port}",
                                     f"http://localhost:{self.server.server_port}"}:
            return self.response({"error": "Origin not allowed"}, 403)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 2048:
                raise ValueError()
            data = json.loads(self.rfile.read(length))
            west, south, east, north = (float(n) for n in data["bbox"])
            if not (all(map(math.isfinite, (west, south, east, north))) and
                    -180 <= west < east <= 180 and -90 <= south < north <= 90 and
                    east - west <= 1 and north - south <= 1):
                raise ValueError()
            start, end = [date.fromisoformat(data[k]) for k in ("start", "end")]
            if end < start:
                raise ValueError()
        except (ValueError, TypeError, KeyError):
            return self.response({"error": "Select valid bounds and dates."}, 400)
        endpoint = os.environ.get("GEONEMO_URL", "http://127.0.0.1:8101").rstrip("/")
        headers = {"X-GeoNemo-Project-ID": "geo-evidence"}
        if token := os.environ.get("GEONEMO_TOKEN"):
            headers["Authorization"] = f"Bearer {token}"
        try:
            result = fetch(f"{endpoint}/v1/catalog/search", {
                "collection": COLLECTION, "bbox": [west, south, east, north],
                "when_from": f"{start.isoformat()}T00:00:00Z",
                "when_to": f"{end.isoformat()}T23:59:59.999999Z", "limit": 30,
            }, headers)
            hits = result if isinstance(result, list) else result["items"]
            self.response({"items": hits, "limit": 30})
        except HTTPError as exc:
            self.response({"error": f"GeoNeMo returned HTTP {exc.code}. Check the API and seed the catalog."}, 502)
        except (URLError, OSError, ValueError, KeyError):
            self.response({"error": "GeoNeMo catalog is unavailable. Check the toolkit API."}, 502)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    handler = partial(Explorer, directory=Path(__file__).resolve().parents[1] / "dist")
    print(f"Explorer: http://127.0.0.1:{args.port}", flush=True)
    bind = "0.0.0.0" if os.environ.get("GEO_EXPLORER_CONTAINER") == "1" else "127.0.0.1"
    ThreadingHTTPServer((bind, args.port), handler).serve_forever()
