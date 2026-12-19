import tempfile
import unittest
from pathlib import Path
from engine import Store, parse


def make_report(rid, trace, user="u1", release="4.1.0", crashed="yes", blank=True):
    return (f"=== report {rid} ===\ntime: 2026-11-02T09:23:00Z\n"
            f"release: {release}\nuser: {user}\ndevice: Pixel\ncrashed: {crashed}\n"
            + ("\n" if blank else "") + trace + "\n")


def report(rid, method="draw", user="u1", line=10, wrapped=False):
    trace = (f"java.lang.IllegalArgumentException: Cannot round NaN value.\n"
             f"    at com.example.Chart.{method}(Chart.kt:{line})\n"
             "    at android.os.Looper.loop(Looper.java:1)")
    if wrapped:
        trace = ("java.lang.RuntimeException: wrapper\n    at java.lang.Thread.run(Thread.java:1)\nCaused by: " + trace)
    return make_report(rid, trace, user)


class Tests(unittest.TestCase):
    def setUp(self):
        self.s = Store(":memory:")

    def tearDown(self):
        self.s.close()

    def test_lifecycle(self):
        for text, status in [(report("a"), "new"), (report("b", line=99, wrapped=True), "ongoing"),
                             (report("c", "save"), "quiet"), (report("d"), "back")]:
            self.s.ingest(text)
            self.assertEqual(next(i for i in self.s.issues() if i["id"] == 1)["status"], status)
        self.assertEqual(len(self.s.issues()), 2)

    def test_duplicate_invalid(self):
        self.assertEqual(self.s.ingest(report("a") + report("a") + "=== report bad ===\nnope"),
                         dict(added=1, duplicates=1, invalid=1))
        self.assertEqual(self.s.ingest(report("a"))["duplicates"], 1)

    def test_malformed_header_does_not_pollute_trace(self):
        data = report("a") + "=== report  ===\ninvalid\n" + report("b")
        rs, invalid = parse(data)
        self.assertEqual((len(rs), invalid), (2, 1))
        self.assertNotIn("invalid", rs[0]["trace"])

    def test_no_blank_and_crlf(self):
        t = "java.lang.IllegalStateException: broken\n at com.example.Loader.load(Loader.java:2)"
        rs, invalid = parse(make_report("a", t, blank=False).replace("\n", "\r\n"))
        self.assertEqual((len(rs), invalid), (1, 0))

    def test_invalid_duplicate_is_not_duplicate(self):
        self.s.ingest(report("a"))
        stats = self.s.ingest("=== report a ===\nno trace")
        self.assertEqual(stats, dict(added=0, duplicates=0, invalid=1))

    def test_shared_accessor_different_callers(self):
        base = "kotlin.UninitializedPropertyAccessException: lateinit property binding has not been initialized\n at com.other.Base.getBinding(Base.kt:5)\n"
        self.s.ingest(make_report("a", base + " at com.other.Profile.onDestroy(Profile.kt:8)") +
                      make_report("b", base + " at com.other.Search.onResume(Search.kt:1)"))
        self.assertEqual(len(self.s.issues()), 2)

    def test_http_route_guard(self):
        def trace(status, path):
            return f"com.example.ApiException: HTTP {status} for GET https://example.org/{path}\n at com.example.Api.check(Api.kt:7)"
        self.s.ingest(make_report("a", trace(500, "entries?cursor=123")) +
                      make_report("b", trace(500, "entries?cursor=456")) +
                      make_report("c", trace(401, "profile")))
        self.assertEqual(sorted(i["count"] for i in self.s.issues()), [1, 2])

    def test_date_shape_guard(self):
        def trace(value):
            return f"java.time.format.DateTimeParseException: Text '{value}' could not be parsed at index 0\n at com.example.Dates.parse(Dates.kt:3)"
        self.s.ingest(make_report("a", trace("2026-11-15T13:03:20")) +
                      make_report("b", trace("2026-11-16T15:03:20")) +
                      make_report("c", trace("12/11/2026")))
        self.assertEqual(sorted(i["count"] for i in self.s.issues()), [1, 2])

    def test_rename_preserves_identity(self):
        t1 = "java.lang.IllegalStateException: draft already committed\n at com.example.Draft.save(Draft.kt:3)\n at com.example.Editor.commit(Editor.kt:9)"
        t2 = "java.lang.IllegalStateException: draft already committed\n at com.example.NewStore.persist(NewStore.kt:15)\n at com.example.Editor.commit(Editor.kt:91)"
        self.s.ingest(make_report("a", t1))
        self.s.ingest(make_report("b", t2, release="4.2.0"))
        i = self.s.issues()[0]
        self.assertEqual((len(self.s.issues()), i["id"], i["status"], i["releases"]), (1, 1, "ongoing", ["4.1.0", "4.2.0"]))

    def test_users_reset(self):
        self.s.ingest(report("a") + report("b", user="") + report("c"))
        i = self.s.issues()[0]
        self.assertEqual((i["count"], i["users"]), (3, 1))
        self.s.reset()
        self.assertEqual((self.s.issues(), self.s.history()), ([], []))

    def test_rank(self):
        self.s.ingest(report("a") + report("b", "save", "u2") + report("c", "save", "u3"))
        self.assertEqual(self.s.issues()[0]["current_users"], 2)
        self.s.ingest(report("d"))
        self.assertEqual(self.s.issues()[0]["current_users"], 1)

    def test_persistence_and_paging(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.sqlite3"
            first = Store(path)
            first.ingest(report("a") + report("b"))
            first.close()
            second = Store(path)
            try:
                second.ingest(report("c", line=25))
                self.assertEqual(second.issues()[0]["status"], "ongoing")
                self.assertEqual(len(second.history()), 2)
                self.assertEqual([r["id"] for r in second.reports(1, 1, 1)], ["b"])
            finally:
                second.close()

    def test_labels_not_used(self):
        t = report("a").replace("crashed: yes", "crashed: yes\nissue_id: A")
        u = report("b").replace("crashed: yes", "crashed: yes\nissue_id: B")
        self.s.ingest(t + u)
        self.assertEqual(len(self.s.issues()), 1)
        self.assertNotIn("issue_id", self.s.reports(1)[0])


if __name__ == "__main__":
    unittest.main()
