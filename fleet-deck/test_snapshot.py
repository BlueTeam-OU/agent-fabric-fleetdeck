"""fabric_view snapshot: each view printed as text, read afresh, every row.

fleet.py is a fake here that answers each section with test_view_render's
fixture records (fleet.py's shape), so a snapshot goes through the views'
own Fetcher, Store and renderers exactly as a pane does.
"""

import ast
import datetime
import inspect
import io
import sys
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace

import fabric_view as fv
import report_render as rr
import view_render as vr
from test_view_render import FULL, PROC, assert_cuts_marked, ok, recorded_fits

# The board's, the agent view's and compare's sections, and plans.
TTLS = {"states": 5, "presence": 30, "proc": 5, "jobs": 30, "closed_jobs": 60, "prs": 120,
        "usage": 60, "host": 30, "tokens": 600, "plans": 60}
PLANS = ok("fabric-plan", "2026-10-14T06:00:00Z", {"login": "user", "plans": [
    {"id": "p1", "title": "fleet-deck snapshot", "steps": [
        {"id": "s1", "owner": "rust-ui-dev-02", "title": "snapshot command", "state": "doing", "after": []}]}]})
WATCHED = {**PROC, "data": {**PROC["data"], "inbox_watch": True}}


class FakeFleet:
    """fleet.py's surface the views use: SECTIONS, load_placements, roots,
    fetch and attention_record."""

    def __init__(self, fail=(), hold=None, placements_fail=False, records=None, worktree_wait=None):
        self.SECTIONS = {s: SimpleNamespace(ttl=ttl, derives=()) for s, ttl in TTLS.items()}
        self.SECTIONS["attention"] = SimpleNamespace(ttl=0, derives=("states", "jobs"))
        if worktree_wait is not None:
            # fleet.py's `worktrees` section: the deck reads its wait and TTL
            # and asks per job itself, never through fetch.
            self.SECTIONS["worktrees"] = SimpleNamespace(ttl=60, derives=(), ctl_s=worktree_wait)
        self.records = records or {}     # section -> the record it answers in FULL's place
        self.roots = SimpleNamespace(engine_root=lambda: "/af")
        self.fail = set(fail)
        self.hold = hold or {}          # section -> Event the fetch waits on
        self.placements_fail = placements_fail
        self.asked = []

    def load_placements(self):
        if self.placements_fail:
            raise FileNotFoundError("/af/runtime/hosts/registry.json")
        return {login: SimpleNamespace(host="develop-qzapp", kind="agent")
                for login in ("architect-cto-01", "rust-ui-dev-02")}

    def fetch(self, sections, agent, max_age, days=None):
        (s,) = sections
        self.asked.append((s, agent, max_age, days))
        if s in self.hold:
            self.hold[s].wait(10)
        if s in self.fail:
            raise RuntimeError(f"{s}: fabric-ctl refused")
        if s == "plans":
            return {"agents": [], "plans": PLANS}
        logins = [agent] if agent else list(self.load_placements())
        rec = self.records.get(s) or (WATCHED if s == "proc" else FULL[s])
        doc = {"agents": [{"login": login, "sections": {s: rec}} for login in logins]}
        if s == "prs":
            doc["prs_unplaced"] = ok("pr-gate", "2026-10-09T11:01:00Z", {"prs": []})
        return doc

    @staticmethod
    def attention_record(states, jobs, now):
        return ok("derived:states+jobs", states.get("at"), {"level": "none", "reason": None, "since": None})


# The fixtures are dated 2026-10; every age a test asserts is measured
# from this instant, never the real clock.
NOW = datetime.datetime(2026, 12, 7, 12, 0, tzinfo=datetime.timezone.utc)
_real_utc_now = fv.utc_now


def setUpModule():
    fv.utc_now = lambda: NOW


def tearDownModule():
    fv.utc_now = _real_utc_now


def snap(fleet, screen, login=None, width=140, metric=0, wait_s=10.0, **kw):
    return fv.snapshot_text(fv.snapshot_lines(fleet, screen, login, width, metric, wait_s=wait_s, **kw)).splitlines()


class Views(unittest.TestCase):
    def test_board_has_the_panes_title_and_columns_and_every_row(self):
        fleet = FakeFleet()
        lines = snap(fleet, "board")
        self.assertTrue(lines[0].startswith("Fleet · 0 of 2 need you · snapshot · oldest value "), lines[0])
        self.assertEqual(lines[1].split(), " ".join(c.title for c in vr.BOARD_COLUMNS).split(),
                         "every column the pane has, in its order")
        rows = [t for t in lines if t.startswith("  architect-cto-01") or t.startswith("  rust-ui-dev-02")]
        self.assertEqual(len(rows), 2)
        self.assertFalse(any(t.startswith(">") for t in lines), "a snapshot selects no row")
        self.assertTrue(all(t == t.rstrip() for t in lines))
        self.assertEqual({s for s, *_ in fleet.asked}, set(vr.BOARD_SECTIONS) - {"attention"},
                         "every section the board shows, once; attention told from states and jobs")
        self.assertTrue(all(max_age is None for _, _, max_age, _ in fleet.asked),
                        "each section's own TTL, as a pane's first read")

    def test_agent_is_the_enter_view_with_its_inbox_watch(self):
        fleet = FakeFleet()
        lines = snap(fleet, "agent", "rust-ui-dev-02", width=100)
        self.assertTrue(lines[0].startswith("rust-ui-dev-02 @ develop-qzapp · snapshot · "), lines[0])
        self.assertIn("  inbox watch running", lines)
        self.assertEqual(lines[-1], vr.whole(vr.AGENT_KEYS))
        self.assertEqual({a for _, a, _, _ in fleet.asked}, {"rust-ui-dev-02"})
        self.assertIn(("tokens", "rust-ui-dev-02", None, fv.TOKENS_DAYS), fleet.asked)

    def test_compare_shows_the_chosen_metric(self):
        lines = snap(FakeFleet(), "compare", metric=1)
        self.assertTrue(lines[0].startswith(f"Compare · {rr.METRICS[1].title} · snapshot"), lines[0])
        self.assertTrue(any(f"[2 {rr.METRICS[1].title}]" in t for t in lines))

    def test_plan_shows_each_plan(self):
        lines = snap(FakeFleet(), "plan")
        self.assertTrue(lines[0].startswith("Plans · snapshot"), lines[0])
        self.assertTrue(any("snapshot command" in t for t in lines))

    def test_prs_lists_every_owner(self):
        lines = snap(FakeFleet(), "prs")
        self.assertTrue(lines[0].startswith("Pull requests in flight · 2 · snapshot"), lines[0])
        self.assertEqual(sum(1 for t in lines if t.startswith("    #9")), 2, "both agents' PR, none cut")


class CannedWorktreeOp:
    """The account's `worktree` op in a fabric-ctl's place: a canned answer
    per job, None for one never answered (it waits until the test ends)."""

    def __init__(self, answers: dict):
        self.answers = answers
        self.asked: list[tuple[str, str, float]] = []
        self.lock = threading.Lock()
        self.never = threading.Event()

    def __call__(self, login, job, wait_s):
        with self.lock:
            self.asked.append((login, job, wait_s))
        answer = self.answers.get(job)
        if answer is None:
            self.never.wait(10)
            return vr.WorktreeRead(why="released at the test's end")
        return answer if isinstance(answer, vr.WorktreeRead) else vr.WorktreeRead(reply=answer)


class WorktreeSnapshots(unittest.TestCase):
    """Spec C.1a's snapshot half and C.2a, through the snapshot's own asks."""

    def setUp(self):
        self.op = None

    def tearDown(self):
        if self.op is not None:
            self.op.never.set()

    def test_c2a_snapshot_job_each_row_and_no_ask_where_none_is_owed(self):
        import test_report_render as t
        real = fv.utc_now
        fv.utc_now = lambda: t.C2A_NOW
        self.addCleanup(lambda: setattr(fv, "utc_now", real))
        for i, (fields, reply, branch, worktree) in enumerate(t.C2A_TABLE):
            with self.subTest(row=i + 1):
                self.op = CannedWorktreeOp({"j403": reply} if reply is not None else {})
                fleet = FakeFleet(records={"jobs": t.c2a_jobs(**fields)}, worktree_wait=2.0)
                rows = snap(fleet, "job", t.C2A_LOGIN, width=120, job="j403", ask=self.op)
                t.assert_c2a_row(self, rows, branch, worktree, reply)
                self.assertEqual([job for _, job, _ in self.op.asked], ["j403"] if reply is not None else [],
                                 "asked once where the job records a worktree, never otherwise")
                self.assertEqual({w for *_, w in self.op.asked} or {2.0}, {2.0}, "the ask's wait is fleet.py's")

    def test_c1a_snapshot_agent_seven_rows_six_asked_each_drawn_by_its_answer(self):
        jobs = [{"id": f"j{n}", "state": "active" if n == 1 else "queued", "title": f"job {n}", "updated": None,
                 "branch": None, "worktree": f"/w/{n}"} for n in range(1, 7)]
        jobs.append({"id": "j7", "state": "delivered", "title": "job 7", "updated": None, "branch": None,
                     "worktree": None})
        self.op = CannedWorktreeOp({
            "j1": {"status": "ok", "state": "clean", "changed": 0, "pushed": True, "ahead": 0},
            "j2": {"status": "ok", "state": "dirty", "changed": 3, "pushed": True, "ahead": 0},
            "j3": {"status": "ok", "state": "missing"},
            "j4": {"status": "failed", "error": "git could not answer"},
            "j5": {"status": "refused", "reason": "no open job j5"},
            # j6: never answered.
        })
        # Real time: long enough that a canned answer under load still lands
        # within it, short enough for a test.
        wait = 1.5
        fleet = FakeFleet(records={"jobs": ok("op:jobs", "2026-12-07T11:59:00Z",
                                              {"jobs": {"status": "ok", "jobs": jobs}})}, worktree_wait=wait)
        import time
        start = time.monotonic()
        rows = snap(fleet, "agent", "rust-ui-dev-02", width=120, wait_s=10.0, ask=self.op)
        took = time.monotonic() - start
        terms = [r.split(" · ")[1] for r in rows if r.startswith("        branch ")]
        self.assertEqual(terms, ["worktree clean", "worktree dirty 3 changed", "worktree missing", "worktree ?",
                                 "worktree ?", "worktree ?", "worktree -"])
        self.assertEqual(sorted(job for _, job, _ in self.op.asked), ["j1", "j2", "j3", "j4", "j5", "j6"],
                         "six asks, never for the row with no worktree")
        self.assertGreaterEqual(took, wait, "the unanswered row was waited for until its W")
        self.assertLess(took, 5.0, "and no longer: the snapshot's own wait was 10 s")

    def test_c1b_snapshot_agent_second_line_at_each_width(self):
        from test_view_render import C1B_BRANCH, C1B_LINES
        jobs = [{"id": "j1", "state": "active", "title": "t", "updated": None, "branch": C1B_BRANCH,
                 "worktree": "/w"}]
        fleet = FakeFleet(records={"jobs": ok("op:jobs", "2026-12-07T11:59:00Z",
                                              {"jobs": {"status": "ok", "jobs": jobs}})}, worktree_wait=2.0)
        for width, want in C1B_LINES.items():
            with self.subTest(width=width):
                self.op = CannedWorktreeOp({"j1": {"status": "ok", "state": "dirty", "changed": 3}})
                rows = snap(fleet, "agent", "rust-ui-dev-02", width=width, ask=self.op)
                self.assertIn(want, rows)
                self.assertFalse([r for r in rows if "PR -" in r])

    def test_c2a_snapshot_job_breaks_the_path_after_a_slash_never_at_a_space(self):
        import test_report_render as t
        path = "/home/u/my projects/averyveryverylongsegmentwithoutanyslashes/x"
        self.op = CannedWorktreeOp({"j403": t.wt_ok(pushed=True, ahead=0)})
        fleet = FakeFleet(records={"jobs": t.c2a_jobs(worktree=path)}, worktree_wait=2.0)
        rows = snap(fleet, "job", t.C2A_LOGIN, width=30, job="j403", ask=self.op)
        i = rows.index("Worktree")
        self.assertEqual(rows[i + 1:i + 5],
                         ["  /home/u/my projects/", "  averyveryverylongsegmentwith", "  outanyslashes/x", "  clean"])

    def test_snapshot_agent_asks_only_for_job_ids(self):
        jobs = [{"id": i, "state": "active", "title": "t", "updated": None, "branch": "b", "worktree": "/w"}
                for i in (["x"], {"a": 1}, None, "-x", "j1 ", "j2")]
        self.op = CannedWorktreeOp({"j2": {"status": "ok", "state": "clean"}})
        fleet = FakeFleet(records={"jobs": ok("op:jobs", "2026-12-07T11:59:00Z",
                                              {"jobs": {"status": "ok", "jobs": jobs}})}, worktree_wait=2.0)
        rows = snap(fleet, "agent", "rust-ui-dev-02", width=120, ask=self.op)
        self.assertEqual([job for _, job, _ in self.op.asked], ["j2"])
        terms = [r.split(" · ")[1] for r in rows if r.startswith("        branch ")]
        self.assertEqual(terms, ["worktree ?"] * 5 + ["worktree clean"])

    def test_a_row_still_out_when_the_snapshot_wait_ends_reads_unread(self):
        jobs = [{"id": "j1", "state": "active", "title": "t", "updated": None, "branch": "b", "worktree": "/w"}]
        self.op = CannedWorktreeOp({})
        fleet = FakeFleet(records={"jobs": ok("op:jobs", "2026-12-07T11:59:00Z",
                                              {"jobs": {"status": "ok", "jobs": jobs}})}, worktree_wait=30.0)
        rows = snap(fleet, "agent", "rust-ui-dev-02", width=120, wait_s=0.5, ask=self.op)
        self.assertIn("        branch b · worktree …", rows)

    def test_no_worktrees_section_in_fleet_py_falls_back_to_c2s_wait(self):
        import queue
        w = fv.Worktrees(FakeFleet(), queue.Queue())
        self.assertEqual((w.wait_s, w.ttl), (fv.WORKTREE_WAIT_FALLBACK_S, fv.WORKTREE_TTL_FALLBACK_S))
        w = fv.Worktrees(FakeFleet(worktree_wait=7), queue.Queue())
        self.assertEqual((w.wait_s, w.ttl), (7.0, 60.0))


class Failures(unittest.TestCase):
    def test_a_section_that_fails_alone_is_drawn_as_the_pane_draws_it(self):
        lines = snap(FakeFleet(fail={"jobs"}), "board")
        self.assertTrue(any(t.startswith("? jobs not read") and "fabric-ctl refused" in t for t in lines))

    def test_nothing_read_at_all_is_an_error_not_a_board_of_question_marks(self):
        with self.assertRaises(fv.SnapshotError) as e:
            fv.snapshot_lines(FakeFleet(fail=set(TTLS)), "board", None, 140)
        self.assertIn("no section could be read", str(e.exception))

    def test_an_unreadable_registry_is_an_error(self):
        with self.assertRaises(fv.SnapshotError):
            fv.snapshot_lines(FakeFleet(placements_fail=True), "board", None, 140)

    def test_an_unplaced_login_is_refused(self):
        with self.assertRaises(LookupError):
            fv.snapshot_lines(FakeFleet(), "agent", "nobody", 140)

    def test_nothing_answered_by_the_wait_is_an_error_too(self):
        gate = threading.Event()
        try:
            with self.assertRaises(fv.SnapshotError) as e:
                fv.snapshot_lines(FakeFleet(hold={s: gate for s in TTLS}), "board", None, 140, wait_s=0.3)
            self.assertIn("still reading after 0 s: ", str(e.exception))
            held = FakeFleet(fail=set(TTLS) - {"tokens"}, hold={"tokens": gate})
            with self.assertRaises(fv.SnapshotError) as e:
                fv.snapshot_lines(held, "board", None, 140, wait_s=0.3)
            self.assertIn("still reading after 0 s: tokens", str(e.exception))
            self.assertIn("fabric-ctl refused", str(e.exception))
        finally:
            gate.set()

    def test_a_section_still_reading_at_the_wait_is_said_not_awaited(self):
        gate = threading.Event()
        try:
            lines = snap(FakeFleet(hold={"tokens": gate}), "board", wait_s=0.3)
        finally:
            gate.set()
        self.assertIn("· reading tokens", lines[0])


class NewViews(unittest.TestCase):
    def test_hosts_prints_one_block_a_host_in_the_registrys_order(self):
        fleet = FakeFleet()
        lines = snap(fleet, "hosts", width=120)
        self.assertTrue(lines[0].startswith("Hosts · 1 host · snapshot"), lines[0])
        self.assertTrue(lines[1].startswith("── develop-qzapp · 2 agents ──"), lines[1])
        self.assertTrue(any(t.startswith("Memory   19.5 of 31.2 GB used") for t in lines))
        self.assertEqual({s for s, *_ in fleet.asked}, set(vr.HOSTS_SECTIONS) - {"attention"})
        fleet.load_registry = lambda root: {"hosts": {"fabric-h2": {}, "develop-qzapp": {}}}
        lines = snap(fleet, "hosts", width=120)
        self.assertEqual([t.split()[1] for t in lines if t.startswith("── ")], ["fabric-h2", "develop-qzapp"])
        self.assertIn("Memory, CPU, disk, largest: not read: no agent placed on this host reads it", lines)

    def test_hosts_with_every_section_failed_is_an_error(self):
        with self.assertRaises(fv.SnapshotError):
            fv.snapshot_lines(FakeFleet(fail=set(TTLS)), "hosts", None, 120)

    def test_job_prints_the_jobs_record(self):
        fleet = FakeFleet()
        lines = snap(fleet, "job", "rust-ui-dev-02", width=100, job="j40")
        self.assertTrue(lines[0].startswith("rust-ui-dev-02 @ develop-qzapp · j40 · active · normal · snapshot"), lines[0])
        self.assertIn("Created and updated", lines)
        self.assertEqual({(s, a) for s, a, *_ in fleet.asked}, {("jobs", "rust-ui-dev-02"), ("closed_jobs", "rust-ui-dev-02")})

    def test_c6_job_line_one_keeps_the_status_words_whole_at_80_and_40(self):
        words = "snapshot · oldest value 59 d ago"
        for width in (200, 80):
            first = snap(FakeFleet(), "job", "rust-ui-dev-02", width=width, job="j40")[0]
            self.assertIn(words, first, width)
            self.assertLessEqual(vr.cells(first), width)
        # At 40 the short form, the job id and state on line 1, the login on line 2 (spec C2, revised: narrow).
        lines = snap(FakeFleet(), "job", "rust-ui-dev-02", width=40, job="j40")
        self.assertEqual(lines[0], "j40 · active · snapshot · 59 d ago")
        self.assertTrue(lines[1].startswith("rust-ui-dev-02 · "), lines[1])
        gate = threading.Event()
        try:
            held = snap(FakeFleet(hold={"closed_jobs": gate}), "job", "rust-ui-dev-02", width=200, job="j40",
                        wait_s=0.3)[0]
        finally:
            gate.set()
        self.assertTrue(held.endswith(f"{words} · reading closed_jobs"), held)

    def test_a_closed_job_reads_not_kept_once_and_no_priority(self):
        for width in (200, 80, 40):
            lines = snap(FakeFleet(), "job", "rust-ui-dev-02", width=width, job="j39")
            self.assertTrue(lines[0].startswith("rust-ui-dev-02") or width == 40, lines[0])
            self.assertNotIn(" · ?", lines[0])
            text = " ".join(" ".join(lines).split())
            self.assertEqual(text.count("the closed jobs list does not keep it"), 1, width)
            self.assertEqual(text.count("not kept (see Source)"), 6, width)

    def test_a2_2_line_two_ends_with_the_whole_reason_ten_columns_narrower(self):
        whole = snap(FakeFleet(fail={"jobs"}), "agent", "rust-ui-dev-02", width=200)[1]
        self.assertTrue(whole.endswith("(jobs not read)"), whole)
        # Ten columns less, the where-piece may sit under a moved login or
        # host, or put its reason on a line of its own: its last line ends
        # with the whole reason either way (A2.2, revised: narrow).
        width = len(whole) - 10
        lines = snap(FakeFleet(fail={"jobs"}), "agent", "rust-ui-dev-02", width=width)
        title = lines[:next(i for i, line in enumerate(lines) if line.startswith(("not read:", "Session")))]
        self.assertTrue(title[-1].endswith("(jobs not read)"), title)
        self.assertTrue(all(vr.cells(line) <= width for line in title))
        self.assertTrue(snap(FakeFleet(), "agent", "rust-ui-dev-02", width=200)[1].endswith("herdr"),
                        "one active job: its project, no reason")

    def test_a_job_not_listed_or_a_login_not_placed_is_refused(self):
        with self.assertRaises(LookupError) as e:
            fv.snapshot_lines(FakeFleet(), "job", "rust-ui-dev-02", 100, job="j999")
        self.assertIn("lists no job j999", str(e.exception))
        with self.assertRaises(LookupError):
            fv.snapshot_lines(FakeFleet(), "job", "nobody", 100, job="j40")

    def test_a_job_whose_lists_cannot_be_read_is_an_error_or_the_banner(self):
        with self.assertRaises(fv.SnapshotError):
            fv.snapshot_lines(FakeFleet(fail={"jobs", "closed_jobs"}), "job", "rust-ui-dev-02", 100, job="j40")
        lines = snap(FakeFleet(fail={"jobs"}), "job", "rust-ui-dev-02", width=100, job="j40")
        self.assertTrue(lines[1].startswith("not read: RuntimeError: jobs: fabric-ctl refused"), lines[1])
        self.assertEqual(lines.count(f"  {vr.SEE_TOP}"), 8)

    def test_a_hostile_job_title_is_cleaned(self):
        fleet = FakeFleet()
        jobs = [dict(j) for j in vr.open_jobs(FULL["jobs"]["data"])]
        jobs[1]["title"] = "fine\x1b[2J\rFORGED\u202e"
        real = fleet.fetch

        def fetch(sections, agent, max_age, days=None):
            doc = real(sections, agent, max_age, days)
            if sections == ["jobs"]:
                for a in doc["agents"]:
                    a["sections"]["jobs"] = dict(FULL["jobs"], data={"jobs": {"status": "ok", "jobs": jobs}})
            return doc
        fleet.fetch = fetch
        lines = snap(fleet, "job", "rust-ui-dev-02", width=100, job="j40")
        # The escape is a placeholder; \r, being whitespace, is one space.
        self.assertIn("fine" + vr.CONTROL + "[2J FORGED" + vr.CONTROL, lines)
        self.assertFalse([c for t in lines for c in t if vr.unicodedata.category(c)[0] == "C"])

    def test_pr_prints_its_sections_and_reads_nothing(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = fv.snapshot_main(["pr", "agent-fabric-fleetdeck#70", "--width", "80"], {})
        self.assertEqual(code, 0)
        rows = out.getvalue().splitlines()
        self.assertEqual(rows[0], "agent-fabric-fleetdeck#70 · snapshot · nothing read yet")
        self.assertEqual(rows.count("  not read: no PR detail reader yet"), 5)

    def test_every_snapshot_line_fits_and_a_cut_one_ends_in_the_mark(self):
        with recorded_fits() as seen:
            for screen, login, kw in (("board", None, {}), ("agent", "rust-ui-dev-02", {}), ("hosts", None, {}),
                                      ("job", "rust-ui-dev-02", {"job": "j40"})):
                for t in snap(FakeFleet(), screen, login, width=40, **kw):
                    self.assertLessEqual(vr.cells(t), 40, (screen, t))
        assert_cuts_marked(self, seen)


class OneClock(unittest.TestCase):
    """Every wall-clock read of the views goes through fv.utc_now: a site
    that read the clock itself would pass every age assertion until the
    fixtures aged past it, as test_c6's "59 d ago" once did. The screen
    tests prove each site's reader; the source check catches a direct call
    of the usual clock names outside utc_now."""

    def setUp(self):
        self.callers = []

        def pinned():
            self.callers.append(sys._getframe(1).f_code.co_name)
            return NOW
        self.addCleanup(setattr, fv, "utc_now", fv.utc_now)
        fv.utc_now = pinned

    def test_no_other_wall_clock_read_in_the_views(self):
        # A call of one of `wall`'s names (time.time, datetime.now, ...)
        # anywhere in fabric_view outside utc_now fails here, including a
        # second read beside a utc_now() call, which the screen tests miss.
        # It is a lint over those spellings, not a proof: an uncalled
        # reference (clock=time.time), time.localtime or a from-import
        # alias passes it.
        wall = {("time", "time"), ("time", "time_ns"), ("datetime", "now"), ("datetime", "utcnow"),
                ("datetime", "today"), ("date", "today")}
        tree = ast.parse(inspect.getsource(fv))
        utc = next(f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name == "utc_now")
        inside = {id(n) for n in ast.walk(utc)}
        reads = [c.lineno for c in ast.walk(tree)
                 if isinstance(c, ast.Call) and id(c) not in inside and isinstance(c.func, ast.Attribute)
                 and (getattr(c.func.value, "attr", None) or getattr(c.func.value, "id", None), c.func.attr) in wall]
        self.assertEqual(reads, [], "fabric_view reads the wall clock outside utc_now")

    def test_each_screen_reads_the_one_clock(self):
        for screen, kw, readers in (("board", {}, {"agents_of", "screen_lines", "status"}),
                                    ("plan", {}, {"fleet_status"}),
                                    ("pr", {"pr": ("agent-fabric-fleetdeck", 70)}, {"_snapshot_lines"})):
            self.callers.clear()
            snap(FakeFleet(), screen, **kw)
            self.assertLessEqual(readers, set(self.callers), screen)

    def test_attention_is_derived_at_the_one_clock(self):
        fleet = FakeFleet()
        told = []
        fleet.attention_record = lambda states, jobs, now: told.append(now) or FakeFleet.attention_record(
            states, jobs, now)
        snap(fleet, "board")
        self.assertTrue(told)
        self.assertEqual(set(told), {NOW.timestamp()})


class Command(unittest.TestCase):
    def run_main(self, args, env):
        err = io.StringIO()
        with redirect_stderr(err):
            try:
                code = fv.snapshot_main(args, env)
            except SystemExit as e:     # argparse's usage refusal
                code = e.code
        return code, err.getvalue()

    def test_usage_is_exit_2(self):
        for args in (["job", "rust-ui-dev-02"], ["job", "rust-ui-dev-02", "40"], ["pr", "agent-fabric-fleetdeck"],
                     ["pr", "a#0"], ["pr", "a#1", "b#2"], ["hosts", "x"], ["pr"]):
            self.assertEqual(self.run_main(args, {})[0], 2, args)
        self.assertEqual(self.run_main(["agent"], {})[0], 2)
        self.assertEqual(self.run_main(["board", "alice"], {})[0], 2)
        self.assertEqual(self.run_main(["compare", "--metric", "9"], {})[0], 2)
        self.assertEqual(self.run_main(["board", "--width", "5"], {})[0], 2)

    def test_fleet_deck_snapshot_is_this_command(self):
        import fleet_deck
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as e:
            fleet_deck.main(["snapshot", "agent"])
        self.assertEqual(e.exception.code, 2)
        self.assertIn("a login goes with agent", err.getvalue())

    def test_snapshot_after_an_option_is_refused_never_a_start(self):
        import fleet_deck
        started = []
        real = fleet_deck.start
        fleet_deck.start = lambda *a: started.append(a) or 0
        try:
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as e:
                fleet_deck.main(["--cwd", "/x", "snapshot"])
        finally:
            fleet_deck.start = real
        self.assertEqual((e.exception.code, started), (2, []))

    def test_a_fleet_py_that_fails_to_load_is_one_line(self):
        import os
        import sys
        import tempfile
        # Another test module may have imported the real fleet.py already.
        real = sys.modules.pop("fleet", None)
        self.addCleanup(lambda: real is None or sys.modules.__setitem__("fleet", real))
        self.addCleanup(lambda: sys.path.remove(os.path.join(root, "tools", "fabric")))
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "tools", "fabric"))
            with open(os.path.join(root, "tools", "fabric", "fleet.py"), "w") as f:
                f.write("raise RuntimeError('half-written')\n")
            code, err = self.run_main(["board"], {"AGENT_FABRIC_ROOT": root})
        self.assertEqual(code, 1)
        self.assertEqual(err.splitlines(), ["snapshot: agent-fabric's fleet.py could not be loaded: RuntimeError: half-written"])

    def test_no_fleet_py_is_exit_1_with_one_line(self):
        code, err = self.run_main(["board"], {"AGENT_FABRIC_ROOT": "/nonexistent"})
        self.assertEqual(code, 1)
        self.assertEqual(len(err.splitlines()), 1)
        self.assertIn("has no fleet.py", err)


if __name__ == "__main__":
    unittest.main()
