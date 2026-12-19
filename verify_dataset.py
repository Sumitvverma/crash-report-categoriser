"""Run a full HTTP integration check on the official data directory."""
import argparse
import json
import tempfile
import threading
from collections import Counter
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from app import Handler
from engine import Store, parse
from evaluate import evaluate


def main():
    p = argparse.ArgumentParser()
    p.add_argument("data_directory", type=Path)
    a = p.parse_args()
    directory = a.data_directory
    labels = {r["id"]: r["issue_id"] for r in parse((directory / "labelled-sample.txt").read_text(encoding="utf-8-sig"))[0]
              if r.get("issue_id")}
    with tempfile.TemporaryDirectory() as temp:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.database = str(Path(temp) / "verify.sqlite3")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"

        def request(path, data=None, headers=None):
            with urlopen(Request(base + path, data=data, headers=headers or {}), timeout=90) as response:
                return response.read() if path == "/" else json.load(response)

        try:
            assert b"Crash Atlas" in request("/")
            for n in range(1, 5):
                file = directory / f"reports-week{n}.txt"
                stats = request("/api/import", file.read_bytes(), {"X-Filename": file.name})
                state = request("/api/issues")
                counts = Counter(i["status"] for i in state["issues"])
                print(file.name, stats, "issues:", len(state["issues"]), "statuses:", dict(counts))
                assert len(state["history"]) == n
                # Independently verify count conservation from the supplied file.
                with file.open(encoding="utf-8-sig") as f:
                    boundaries = sum(1 for line in f if line.lstrip().startswith("=== report"))
                assert sum(stats.values()) == boundaries
                if n == 1:
                    assert all(i["status"] == "new" for i in state["issues"])
            store = Store(server.database)
            try:
                verdict = evaluate(store, labels)
                assert verdict["labelled_reports"] == len(labels)
                print("Labelled sample within full import:", verdict)
            finally:
                store.close()
            issue = state["issues"][0]
            start = request(f"/api/reports?id={issue['id']}&limit=25")
            after = request(f"/api/reports?id={issue['id']}&limit=25&offset=25")
            assert start["total"] == issue["count"]
            assert len(start["reports"]) == min(25, issue["count"])
            assert not ({r["id"] for r in start["reports"]} & {r["id"] for r in after["reports"]})
            assert request("/api/reset", b"")["ok"]
            assert request("/api/issues")["issues"] == []
            print("Full HTTP integration checks passed.")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    main()
