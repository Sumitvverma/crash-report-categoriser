"""Local HTTP interface. No package installation required."""
import argparse
import json
import sqlite3
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
from engine import Store


class Handler(BaseHTTPRequestHandler):
    def send(self, data, status=200, kind="application/json"):
        payload = json.dumps(data).encode() if kind == "application/json" else data
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        u = urlparse(self.path)
        db = Store(self.server.database)
        try:
            if u.path == "/":
                self.send(Path(__file__).with_name("index.html").read_bytes(), kind="text/html; charset=utf-8")
            elif u.path == "/api/issues":
                self.send(dict(issues=db.issues(), summary=db.summary(), history=db.history()))
            elif u.path == "/api/reports":
                q = parse_qs(u.query)
                issue = int(q["id"][0])
                offset = max(0, int(q.get("offset", ["0"])[0]))
                limit = min(100, max(1, int(q.get("limit", ["25"])[0])))
                total = db.db.execute("SELECT COUNT(*) FROM reports WHERE issue=?", (issue,)).fetchone()[0]
                if not total:
                    self.send({"error": "Issue not found"}, 404)
                else:
                    self.send(dict(reports=db.reports(issue, limit, offset), total=total, offset=offset, limit=limit))
            else:
                self.send({"error": "Not found"}, 404)
        except (ValueError, KeyError):
            self.send({"error": "Invalid query"}, 400)
        finally:
            db.close()

    def do_POST(self):
        db = Store(self.server.database)
        try:
            if self.headers.get("Origin") not in (None, "http://" + self.headers.get("Host", "")):
                self.send({"error": "Invalid origin"}, 403)
                return
            if self.path == "/api/reset":
                db.reset()
                self.send({"ok": True})
                return
            if self.path != "/api/import":
                self.send({"error": "Not found"}, 404)
                return
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 <= size <= 100 * 1024 * 1024:
                self.send({"error": "File must be at most 100 MB"}, 400)
                return
            payload = self.rfile.read(size)
            if len(payload) != size:
                self.send({"error": "Incomplete file upload"}, 400)
                return
            self.send(db.ingest(payload.decode("utf-8-sig", errors="replace"),
                                unquote(self.headers.get("X-Filename", "weekly.txt"))))
        except (ValueError, OSError) as e:
            self.send({"error": str(e)}, 400)
        except sqlite3.Error:
            self.send({"error": "Database operation failed; no partial import was committed."}, 500)
        finally:
            db.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--db", default="crashes.sqlite3")
    a = p.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    server.database = a.db
    print(f"Open http://127.0.0.1:{a.port}", flush=True)
    server.serve_forever()
