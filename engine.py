"""Parse, fingerprint, group and persist weekly crash reports without dependencies."""
import json
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
from functools import lru_cache
from urllib.parse import urlsplit

BOUNDARY = re.compile(r"^[ \t]*===\s*report\b[^\r\n]*", re.M)
HEADER = re.compile(r"[ \t]*=== report ([^\s=]+) ===[ \t]*")
FRAME = re.compile(r"^[ \t]*at\s+([^\s(]+)", re.M)
ERROR = re.compile(r"^[ \t]*(?:Caused by:\s*)?([\w.$]+(?:Exception|Error|Throwable))(?::[ \t]*(.*))?$", re.M)
SYSTEM = ("java.", "javax.", "android.", "androidx.", "kotlin.", "kotlinx.",
          "sun.", "dalvik.", "com.android.", "okhttp3.", "retrofit2.", "jdk.",
          "libcore.", "com.squareup.moshi.", "org.jetbrains.")
REQUIRED = ("time", "release", "device", "crashed")
META = set(REQUIRED) | {"user", "issue_id"}


def parse(text):
    """A malformed header starts its own invalid report, not part of the preceding trace."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    matches = list(BOUNDARY.finditer(text))
    invalid = int(bool(text[:matches[0].start()].strip())) if matches else int(bool(text.strip()))
    reports = []
    for i, match in enumerate(matches):
        header = HEADER.fullmatch(match.group())
        if not header:
            invalid += 1
            continue
        body = text[match.end():matches[i+1].start() if i+1 < len(matches) else len(text)].strip()
        fields, trace_lines = {}, []
        for line in body.splitlines():
            key, sep, value = line.partition(":")
            if not trace_lines and sep and key.strip() in META:
                fields[key.strip()] = value.strip()
            elif not trace_lines and not line.strip():
                continue
            else:
                trace_lines.append(line)
        trace = "\n".join(trace_lines).strip()
        try:
            if not all(fields.get(k) for k in REQUIRED):
                raise ValueError("missing required field")
            if fields["crashed"] not in ("yes", "no") or not FRAME.search(trace):
                raise ValueError("missing trace or invalid crash flag")
            stamp = datetime.fromisoformat(fields["time"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError("timestamp lacks timezone")
            fields["time"] = stamp.astimezone(timezone.utc).isoformat()
        except (ValueError, OverflowError):
            invalid += 1
            continue
        reports.append(dict(fields, id=header[1], trace=trace))
    return reports, invalid


def normalize_message(message):
    msg = message.lower()
    # Keep the shape of important semantic values before replacing volatile data.
    # HTTP method/status/route identify the operation; query values do not.
    http = re.search(r"\bhttp\s+(\d{3})\s+for\s+(\w+)\s+(https?://\S+)", msg)
    guard = ""
    if http:
        try:
            route = urlsplit(http[3]).path
        except ValueError:
            route = http[3].split("?", 1)[0]
        route = re.sub(r"/(?:\d+|[a-f0-9-]{16,})(?=/|$)", "/#", route)
        guard = f"http:{http[1]}:{http[2]}:{route}"
    date = re.search(r"\btext ['\"]([^'\"]+)['\"] could not be parsed", msg)
    if date:
        shape = re.sub(r"\d+", "#", date[1])
        guard = "date:" + shape
    msg = re.sub(r"([?&][\w.-]+=)[^&\s]+", r"\1#", msg)
    msg = re.sub(r"0x[\da-f]+|\b[\da-f]{8}-[\da-f-]{27,}\b|\b[\da-f]{7,}\b", "#", msg)
    msg = re.sub(r"\d+(?:\.\d+)?", "#", msg)
    msg = re.sub(r"\s+", " ", msg).strip()
    return msg[:600], guard


def signature(trace):
    errors = list(ERROR.finditer(trace))
    root = errors[-1] if errors else None
    kind = root[1].split(".")[-1] if root else trace.splitlines()[0].strip().split(":")[0][:120]
    msg, guard = normalize_message((root[2] or "") if root else "")
    frames = FRAME.findall(trace[root.end():] if root else trace)
    if not frames:
        frames = FRAME.findall(trace)
    app = [f for f in frames if not f.startswith(SYSTEM)] or frames
    # Keep caller context and remove compiler-generated numeric suffixes; line numbers already excluded.
    app = tuple(dict.fromkeys(re.sub(r"\$\d+|\$lambda[-$]?\d+", "", f) for f in app))[:8]
    return kind, msg, app, guard


def short(frame):
    return ".".join(frame.split(".")[-2:])


def owner(frame):
    return short(frame).rsplit(".", 1)[0]


@lru_cache(maxsize=50000)
def similarity(a, b):
    if a == b:
        return 1.0
    if a[0] != b[0] or (a[3] and b[3] and a[3] != b[3]):
        return 0.0
    x, y = a[2], b[2]
    if not x or not y:
        return 0.0
    m = SequenceMatcher(None, a[1], b[1], autojunk=False).ratio() if a[1] and b[1] else float(a[1] == b[1])
    sx, sy = tuple(map(short, x)), tuple(map(short, y))
    overlap = set(sx[:5]) & set(sy[:5])
    if sx[0] == sy[0]:
        # Shared accessors are often symptoms of distinct caller bugs.
        # Do not merge when both caller chains are present and disagree.
        method = sx[0].rsplit(".", 1)[-1]
        if method.startswith(("get", "require", "check")) and len(sx) > 1 and len(sy) > 1:
            if owner(sx[1]) != owner(sy[1]) and not (set(sx[1:4]) & set(sy[1:4])):
                return 0.0
        return 0.97 if m >= .55 or not a[1] or not b[1] else 0.76
    # Shared meaningful frames plus similar error wording tolerate extracted methods,
    # renamed classes and variations in the call stack.
    if overlap and m >= .80:
        return .93 if len(overlap) > 1 else .90
    if overlap and (not a[1] or not b[1]) and len(overlap) >= 2:
        return .89
    if m >= .95 and len(a[1]) >= 24 and SequenceMatcher(None, sx[0], sy[0]).ratio() >= .55:
        return .86
    return 0.0


def title_for(s):
    location = short(s[2][0]) if s[2] else "unknown location"
    if s[2] and s[2][0].rsplit(".", 1)[-1].startswith(("get", "require", "check")) and len(s[2]) > 1:
        location += " → " + short(s[2][1])
    detail = s[3] or s[1]
    return f"{s[0]} · {location}" + (f" — {detail[:90]}" if detail else "")


class Store:
    def __init__(self, path="crashes.sqlite3"):
        self.db = sqlite3.connect(path, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS imports(id INTEGER PRIMARY KEY,name TEXT,added INTEGER,duplicates INTEGER,invalid INTEGER);
            CREATE TABLE IF NOT EXISTS issues(id INTEGER PRIMARY KEY,title TEXT,signature TEXT);
            CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY,issue INTEGER,week INTEGER,data TEXT);
            CREATE INDEX IF NOT EXISTS issue_reports ON reports(issue,week);
        """)

    def ingest(self, text, name="weekly.txt"):
        reports, invalid = parse(text)
        added = duplicates = 0
        with self.db:
            # Serialize imports before reading existing profiles.
            week = self.db.execute(
                "INSERT INTO imports(name,added,duplicates,invalid) VALUES(?,0,0,?)", (name, invalid)
            ).lastrowid
            profiles = defaultdict(list)
            for row in self.db.execute("SELECT id,signature FROM issues"):
                k, m, f, *guard = json.loads(row["signature"])
                profiles[k].append(((k, m, tuple(f), guard[0] if guard else ""), row["id"]))
            cache = {}
            for report in reports:
                if self.db.execute("SELECT 1 FROM reports WHERE id=?", (report["id"],)).fetchone():
                    duplicates += 1
                    continue
                # Labels exist only for external evaluation, never for matching.
                report.pop("issue_id", None)
                s = signature(report["trace"])
                if s in cache:
                    issue = cache[s]
                else:
                    ranked = sorted(((similarity(s, p), i) for p, i in profiles[s[0]]), reverse=True)
                    if ranked and ranked[0][0] >= .85 and (len(ranked) == 1 or ranked[0][0] - ranked[1][0] >= .025):
                        issue = ranked[0][1]
                    else:
                        issue = self.db.execute("INSERT INTO issues(title,signature) VALUES(?,?)",
                                                (title_for(s), json.dumps(s))).lastrowid
                        profiles[s[0]].append((s, issue))
                    cache[s] = issue
                self.db.execute("INSERT INTO reports VALUES(?,?,?,?)",
                                (report["id"], issue, week, json.dumps(report)))
                added += 1
            self.db.execute("UPDATE imports SET added=?,duplicates=? WHERE id=?", (added, duplicates, week))
        return dict(added=added, duplicates=duplicates, invalid=invalid)

    def summary(self):
        row = self.db.execute("SELECT * FROM imports ORDER BY id DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def history(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM imports ORDER BY id")]

    def reports(self, issue, limit=None, offset=0):
        sql = "SELECT data FROM reports WHERE issue=? ORDER BY week,id"
        args = (issue,)
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            args += (limit, offset)
        return [json.loads(row["data"]) for row in self.db.execute(sql, args)]

    def issues(self):
        latest = self.summary()
        week = latest["id"] if latest else 0
        out = []
        for i in self.db.execute("SELECT * FROM issues"):
            rows = list(self.db.execute("SELECT week,data FROM reports WHERE issue=?", (i["id"],)))
            allr = [json.loads(r["data"]) for r in rows]
            now = [json.loads(r["data"]) for r in rows if r["week"] == week]
            weeks = {r["week"] for r in rows}
            users = lambda rs: len({r["user"] for r in rs if r.get("user")})
            status = "quiet" if not now else "new" if len(weeks) == 1 else "ongoing" if week-1 in weeks else "back"
            out.append(dict(id=i["id"], title=i["title"], status=status, count=len(allr), users=users(allr),
                            first=min(r["time"] for r in allr), last=max(r["time"] for r in allr),
                            releases=sorted({r["release"] for r in allr}), trace=allr[0]["trace"],
                            current=len(now), current_users=users(now),
                            fatal_users=users([r for r in now if r["crashed"] == "yes"])))
        return sorted(out, key=lambda r: (-r["current_users"], -r["fatal_users"], -r["current"], r["id"]))

    def reset(self):
        with self.db:
            for table in ("reports", "issues", "imports"):
                self.db.execute("DELETE FROM " + table)

    def close(self):
        self.db.close()
