"""view_render: the board and the agent view on fixture records.

The records have fleet.py's shape. proc, states and presence are copied
from a live `fabric-fleet --json` on develop-qzapp (2026-10-09). jobs,
closed_jobs, prs, usage, host and tokens follow the ops' code in
agent-fabric (runtime/control/jobs.mjs, ops/usage.mjs, ops/host.mjs,
pressure.mjs; tools/fabric/fleet.py's prs_read and closed_jobs_read),
because they answer only a host operator and were not read live.
"""

import contextlib
import datetime
import re
import unittest

import view_render as vr

NOW = datetime.datetime(2026, 10, 9, 11, 5, 0, tzinfo=datetime.timezone.utc)


def ok(src, at, data):
    return {"status": "ok", "src": src, "at": at, "data": data}


def bad(src, why):
    return {"status": "failed", "src": src, "at": "2026-10-09T11:00:30Z", "why": why}


PROC = ok("proc-local", "2026-10-09T11:00:19Z", {"uid": 1001, "cpu_pct": 1.6, "rss_kb": 531684, "swap_kb": 244696, "procs": 18})
STATES = ok("op:states", "2026-10-09T11:00:22Z", {
    "ts": "2026-10-09T11:00:06.652Z", "role": "architect-cto", "project": "gzapp",
    "sessions": [{"session": "9c3ad185-b9c3-4607-9d12-f8ac78d0897e", "state": "idle", "since": "2026-10-09T11:00:06Z"}],
    "state": "idle", "since": "2026-10-09T11:00:06Z", "last_session": "9c3ad185-b9c3-4607-9d12-f8ac78d0897e", "resumable": True})
PRESENCE = ok("op:presence", "2026-10-09T11:00:24Z", {"presence": {
    "status": "ok", "online": True, "sessions": 1, "since": "2026-10-08T06:28:26.190Z",
    "role": "architect-cto", "project": "gzapp", "planning": False}})
JOBS = ok("op:jobs", "2026-10-09T11:00:25Z", {"jobs": {"status": "ok", "jobs": [
    {"id": "j34", "state": "blocked", "title": "Fleet Deck: one tab per agent", "project": "herdr", "topic": "herdr",
     "priority": "normal", "source": "owner", "blocked_on": "agent-fabric activation PR", "artifacts": [], "updated": "2026-10-08T17:00:00Z"},
    {"id": "j40", "state": "active", "title": "Fleet Deck R1: fabric-view board and agent overlay as a herdr plugin",
     "project": "herdr", "topic": "fleet-deck", "priority": "normal", "source": "owner", "blocked_on": None,
     "artifacts": [], "updated": "2026-10-09T10:57:46Z"},
    {"id": "j42", "state": "queued", "title": "labels", "project": "interweave", "topic": None,
     "priority": "normal", "source": "self", "blocked_on": None, "artifacts": [], "updated": "2026-10-09T09:00:00Z"}]}})
CLOSED = ok("hostexec", "2026-10-09T11:00:40Z", {"closed_total": 23, "closed": [
    {"id": "j39", "title": "sync upstream", "state": "done", "topic": "herdr", "project": "herdr", "updated": "2026-10-09T09:28:00Z"},
    {"id": "j38", "title": "duplicate sync", "state": "dropped", "topic": "herdr", "project": "herdr", "updated": "2026-10-09T07:22:00Z"}]})
PRS = ok("pr-gate", "2026-10-09T11:01:00Z", {"prs": [
    {"pr": 9, "branch": "develop-qzapp/rust-ui-dev-01/feat/fleet-views", "ahead": 4, "last_commit": "2026-10-09T11:00:00Z", "paths_total": 6},
    {"pr": "none", "branch": "develop-qzapp/rust-ui-dev-01/fix/other", "ahead": 1, "last_commit": None, "paths_total": 1}],
    "fetch_ok": True, "prs_ok": True, "base": "origin/master"})
USAGE = ok("op:usage", "2026-10-09T11:00:26Z", {"usage_status": "ok",
    "five_hour": {"utilization": 37.0, "resets_at": "2026-10-09T13:00:00Z"},
    "seven_day": {"utilization": 12.4, "resets_at": "2026-10-14T00:00:00Z"}})
HOST = ok("op:host", "2026-10-09T11:00:27Z", {"machine": {
    "status": "ok", "cpus": 8, "loadavg": [1.2, 1.0, 0.9],
    "mem_mb": {"total": 32000, "available": 12000, "swap_total": 8192, "swap_free": 6144},
    "balloon_mb": None, "disk": [], "leases": [], "top_rss": [],
    "memory_pressure": {"status": "ok", "interval_s": 60, "samples": 30, "since": "2026-10-09T10:30:00Z",
                        "last": [{"ts": "2026-10-09T11:00:00Z", "some_avg10": 0.42, "full_avg10": 0.0, "mem_available_mb": 12000}],
                        "hour": {"samples": 30, "some_avg10": None, "full_avg10": None, "mem_available_mb": None}}}})
TOKENS = ok("op:tokens", "2026-10-09T10:58:00Z", {"email": None, "role": "architect-cto", "tokens": {
    "status": "ok", "days": 7, "files": 40, "requests": {"session": 900, "subagent": 300},
    "first": "2026-10-02T08:00:00Z", "last": "2026-10-09T10:57:00Z",
    "models": {"claude-opus-5-5": {"requests": 1000, "input": 1_000_000, "cache_write": 2_000_000, "cache_read": 40_000_000,
                                   "output": 500_000, "equiv": 9_000_000, "path": "claude"},
               "deepseek/v4-pro": {"requests": 200, "input": 100_000, "cache_write": 0, "cache_read": 0, "output": 50_000,
                                   "equiv": 350_000, "path": "broker"}},
    "claude": {"requests": 1000, "input": 1_000_000, "cache_write": 2_000_000, "cache_read": 40_000_000, "output": 500_000, "equiv": 9_000_000},
    "broker": {"requests": 200, "input": 100_000, "cache_write": 0, "cache_read": 0, "output": 50_000, "equiv": 350_000},
    "ratios": {"input": 1, "cache_write": 1.25, "cache_read": 0.1, "output": 5}}})

FULL = {"states": STATES, "presence": PRESENCE, "proc": PROC, "jobs": JOBS, "closed_jobs": CLOSED,
        "prs": PRS, "usage": USAGE, "host": HOST, "tokens": TOKENS}
NOT_OPERATOR = "op:jobs: fabric-ctl jobs: fabric-ctl: develop-qzapp/rust-ui-dev-01 is not a host operator"


def fleet():
    alpha = vr.Agent("architect-cto-01", "develop-qzapp", "agent", dict(FULL))
    beta = vr.Agent("web-dev-02", "develop-qzapp", "agent", {
        "states": ok("op:states", "2026-10-09T11:00:22Z", {"sessions": [], "state": None}),
        "proc": PROC, "jobs": bad("op:jobs", NOT_OPERATOR), "closed_jobs": None,
        "prs": ok("pr-gate", "2026-10-09T11:01:00Z", {"prs": [], "fetch_ok": True, "prs_ok": True, "base": "origin/main"}),
        "usage": ok("op:usage", "2026-10-09T11:00:26Z", {"usage_status": "no-credentials"}),
        "host": None, "tokens": ok("op:tokens", "2026-10-09T10:58:00Z", {"tokens": {"status": "no-records", "days": 7}})})
    return [alpha, beta]


def status(**kw):
    base = dict(focused=True, fetching=(), now=NOW, oldest="2026-10-09T11:00:19Z", from_cache=False)
    base.update(kw)
    return vr.Status(**base)


def texts(lines):
    return [vr.line_text(line) for line in lines]


@contextlib.contextmanager
def recorded_fits():
    """Every line fit_line was given, as (unfitted text, fitted text, width),
    from the renderers' own calls: the unfitted width is not recoverable
    from the output, and a layout differs per width."""
    import report_render as rr
    real, seen = vr.fit_line, []

    def record(line, width):
        out = real(line, width)
        seen.append((vr.line_text([(vr.clean(t), st) for t, st in line]), vr.line_text(out), width))
        return out

    vr.fit_line, rr.fit_line = record, record
    try:
        yield seen
    finally:
        vr.fit_line, rr.fit_line = real, real


def assert_cuts_marked(case, seen):
    """A line wider than its width ends in `…` (trailing blanks are no
    loss, so they do not count); and some line was cut, or this proves nothing."""
    cut = [(wide, got) for wide, got, width in seen if vr.cells(wide.rstrip()) > width]
    case.assertTrue(cut, "no line was cut: the test would pass on a fit_line that never marks")
    for wide, got in cut:
        case.assertTrue(got.endswith("…"), (wide, got))


class Board(unittest.TestCase):
    def test_a_row_says_each_column_from_its_record(self):
        lines = texts(vr.board_lines(fleet(), {}, status(), 0, 140, 20))
        row = next(t for t in lines if "architect-cto-01" in t)
        for word in ("idle", "j40 Fleet Deck R1", "23/3", "519M", "2%", "43.6M", "37%", "#9 +1"):
            self.assertIn(word, row)
        self.assertTrue(row.startswith("> "), "the selected row is marked in text, not only in colour")

    def test_a_blocked_job_is_the_current_one_only_without_an_active_one(self):
        jobs = vr.open_jobs(JOBS["data"])
        self.assertEqual(vr.current_job(jobs)["id"], "j40")
        self.assertEqual(vr.job_label(vr.current_job([j for j in jobs if j["id"] != "j40"])),
                         "j34 (blocked) Fleet Deck: one tab per agent")

    def test_failed_unread_and_absent_cells_say_which_they_are(self):
        cells = vr.board_cells(fleet()[1], NOW)
        self.assertEqual(cells["job"], (vr.NOT_READ, vr.FAILED))
        self.assertEqual(cells["jobs"], (f"{vr.UNREAD}/{vr.NOT_READ}", vr.FAILED))
        self.assertEqual(cells["state"][0], "no session")
        self.assertEqual(cells["five_hour"][0], "n/a")
        self.assertEqual(cells["tokens"][0], "0")
        self.assertEqual(cells["pr"][0], vr.NONE)

    def test_a_failed_section_is_said_once_in_the_footer_with_its_why(self):
        lines = texts(vr.board_lines(fleet(), {}, status(), 0, 140, 20))
        said = [t for t in lines if t.startswith("? jobs")]
        self.assertEqual(len(said), 1)
        self.assertIn("1 agent", said[0])
        self.assertIn("not a host operator", said[0])

    def test_host_memory_and_pressure_in_the_footer(self):
        lines = texts(vr.board_lines(fleet(), {"develop-qzapp": HOST}, status(), 0, 140, 20))
        self.assertIn("develop-qzapp: memory 19.5 of 31.2 GB used swap 2.0 GB pressure some 0.4% full 0.0%", lines)

    def test_narrow_drops_the_least_needed_columns_and_keeps_agent_state_needs_you_job(self):
        for width in (60, 48):
            cols = [c.key for c, _ in vr.board_columns(fleet(), width)]
            self.assertEqual(cols, ["login", "state", "attention", "job"] if width == 60 else ["login", "attention", "job"],
                             "who needs the person outlasts the session's word")
            for line in texts(vr.board_lines(fleet(), {}, status(), 0, width, 20)):
                self.assertLessEqual(len(line), width)
        for width in range(58, 66):
            want = ["login", "state", "attention", "job"] if width < 64 else ["login", "attention", "waiting", "job"]
            self.assertEqual([c.key for c, _ in vr.board_columns(fleet(), width)], want,
                             f"at {width}, a tie on drop must not take a column that fits")
        self.assertEqual([c.key for c, _ in vr.board_columns(fleet(), 80)][:5], ["login", "state", "attention", "waiting", "job"])
        self.assertEqual([c.key for c, _ in vr.board_columns(fleet(), 70)], ["login", "attention", "waiting", "job"],
                         "the session's word goes before another agent's wait")
        self.assertNotIn("tokens", [c.key for c, _ in vr.board_columns(fleet(), 60)])
        self.assertEqual(len(vr.board_columns(fleet(), 200)), len(vr.BOARD_COLUMNS))

    def test_a_branch_without_a_pr_is_never_a_pr_number(self):
        self.assertEqual(vr.pr_label({"prs": [{"pr": "none"}]}), "no PR")
        self.assertEqual(vr.pr_label({"prs": [{"pr": "12"}, {"pr": None}]}), "#12 +1")
        body = texts(vr.agent_body(fleet()[0], vr.Samples(), NOW, 100))
        self.assertIn("  no PR  develop-qzapp/rust-ui-dev-01/fix/other  1 ahead", body)

    def test_a_wide_window_keeps_the_numbers_near_the_name(self):
        widths = dict((c.key, w) for c, w in vr.board_columns(fleet(), 300))
        self.assertEqual(widths["job"], vr.JOB_MAX)

    def test_the_selected_row_is_reversed_whole(self):
        row = vr.board_row(fleet()[1], vr.board_columns(fleet(), 140), True, NOW)
        self.assertEqual({style for _, style in row}, {vr.SELECTED})
        self.assertIn(vr.NOT_READ, vr.line_text(row))

    def test_a_long_title_is_cut_with_a_mark(self):
        row = texts(vr.board_lines(fleet(), {}, status(), 0, 70, 20))[2]
        self.assertIn("…", row)
        self.assertLessEqual(len(row), 70)

    def test_the_selection_stays_in_view_when_rows_overflow(self):
        many = [vr.Agent(f"agent-{i:02}", "h", "agent", {}) for i in range(40)]
        lines = texts(vr.board_lines(many, {}, status(), 35, 100, 12))
        self.assertEqual(len(lines), 12)
        self.assertTrue(any(t.startswith("> agent-35") for t in lines))

    def test_the_status_line_says_live_paused_cached_and_reading(self):
        self.assertIn("live", texts([vr.status_line("Fleet", status(), 100)])[0])
        paused = texts([vr.status_line("Fleet", status(focused=False), 100)])[0]
        self.assertEqual(paused, "PAUSED · oldest value 4 min ago · Fleet · not focused")
        unknown = texts([vr.status_line("Fleet", status(focused=None), 100)])[0]
        self.assertEqual(unknown, "PAUSED · oldest value 4 min ago · Fleet · press a key to go live")
        snap = texts([vr.status_line("Fleet", status(focused=None, snapshot=True), 100)])[0]
        self.assertEqual(snap, "Fleet · snapshot · oldest value 4 min ago")
        cached = texts([vr.status_line("Fleet", status(from_cache=True, fetching=("jobs", "prs")), 100)])[0]
        self.assertIn("from cache, 4 min ago", cached)
        self.assertIn("reading jobs, prs", cached)

    def test_a_paused_line_on_a_narrow_pane_keeps_the_pause_the_age_and_whose(self):
        narrow = texts([vr.status_line("rust-ui-dev-02", status(focused=None), 50)])[0]
        self.assertTrue(narrow.startswith("PAUSED · oldest value 4 min ago · rust-ui-dev-02"), narrow)

    def test_a_natural_height_draws_every_row_unpadded_and_none_selected(self):
        many = [vr.Agent(f"agent-{i:02}", "h", "agent", {}) for i in range(40)]
        lines = texts(vr.board_lines(many, {}, status(snapshot=True), None, 100, None))
        rows = [t for t in lines if t.lstrip().startswith("agent-")]
        self.assertEqual(len(rows), 40)
        self.assertFalse(any(t.startswith(">") for t in lines))
        self.assertNotIn("", [t.strip() for t in lines], "no padding between the rows and the footer")

    def test_unread_cells_before_any_answer(self):
        bare = vr.Agent("x", "h", "agent", {})
        self.assertTrue(all(t == vr.UNREAD for k, (t, _) in vr.board_cells(bare, NOW).items() if k not in ("login", "jobs")))


class Stale(unittest.TestCase):
    """A stale value is fleet.py's last good one: drawn, marked `~` in its
    text (so without colour, and on the selected row), with since when and
    why where the screen says why."""

    def stale(self, rec, why="proc-local: timeout"):
        return dict(rec, status="stale", at="2026-10-09T11:00:00Z", age_s=900, why=why)

    def test_a_stale_value_is_marked_in_words_on_the_board_and_the_footer_says_whose_since_when_and_why(self):
        a = vr.Agent("arch", "h", "agent", {"proc": self.stale(PROC)})
        self.assertEqual(vr.board_cells(a, NOW)["rss"], (vr.size_kb(531684), vr.WARN))
        lines = vr.board_lines([a, vr.Agent("b", "h", "agent", {"proc": PROC})], {"h": None}, status(), 0, 140, 20)
        rows = texts(lines)
        self.assertIn(vr.size_kb(531684) + vr.STALE, next(r for r in rows if r.startswith("> arch")))  # selected
        self.assertIn("~ resources stale for arch on h, read 5 min ago: proc-local: timeout", rows)

    def test_stale_jobs_mark_the_closed_open_cell(self):
        a = vr.Agent("arch", "h", "agent", {"jobs": self.stale(JOBS), "closed_jobs": CLOSED})
        self.assertEqual(vr.board_cells(a, NOW)["jobs"], ("23/3", vr.WARN))
        row = texts([vr.board_row(a, vr.board_columns([a], 140), False, NOW)])[0]
        self.assertIn("23/3~", row)

    def test_a_stale_value_cut_to_its_column_keeps_its_mark(self):
        a = vr.Agent("arch", "h", "agent", {"states": self.stale(STATES), "jobs": self.stale(JOBS),
                                            "prs": self.stale(PRS)})
        cols = vr.board_columns([a], 80)
        segments = vr.board_row(a, cols, True, NOW)[1:]       # one per column, after the marker
        for (c, w), (text, _) in zip(cols, segments):
            cell = text[1:] if text.startswith(" ") else text
            self.assertEqual(vr.cells(cell), w, c.key)
            if c.key in ("state", "job", "pr"):
                self.assertTrue(cell.endswith(vr.STALE), (c.key, cell))

    def test_past_the_footers_room_stales_and_failures_are_named_apart_once_each(self):
        down = bad("op:x", "down")
        a = vr.Agent("a", "h", "agent", {"states": down, "proc": down, "jobs": down, "usage": self.stale(USAGE),
                                         "tokens": self.stale(TOKENS)})
        b = vr.Agent("b", "h", "agent", {"states": self.stale(STATES)})
        foot = vr.failure_lines([a, b], vr.BOARD_SECTIONS, 120, limit=3, now=NOW)
        rows = texts(foot)
        self.assertEqual(len(rows), 3)
        self.assertTrue(rows[0].startswith("? session not read"))
        self.assertTrue(rows[1].startswith("? also not read: resources, jobs;"))
        self.assertTrue(rows[2].startswith("~ also stale: session, usage, tokens;"))
        # A section is named once per kind: states failed for a and is stale for b.
        self.assertNotIn("session", rows[1])

    def test_the_agent_view_says_a_sections_value_is_stale_and_why(self):
        a = vr.Agent("arch", "h", "agent", {"prs": self.stale(PRS, why="pr-gate: GitHub did not answer")})
        lines, _ = vr.agent_lines(a, vr.Samples(), status(), 0, 100, 60)
        rows = texts(lines)
        self.assertTrue(any(r.startswith("Pull requests") and "stale ~" in r for r in rows))
        self.assertTrue(any("~ stale: the last good value; the fresh read failed: pr-gate: GitHub did not answer" in r
                            for r in rows))

    def test_stale_without_data_is_not_a_value(self):
        self.assertIsNone(vr.ok_data({"status": "stale", "why": "x"}))
        self.assertFalse(vr.stale({"status": "stale", "why": "x"}))


class WorkingAndDelivered(unittest.TestCase):
    """A delivered job is open (ADR-037) but waits on someone else's merge:
    the deck counts it apart from the agent's work, and never counts done or
    dropped, whatever a list holds."""

    def agent(self):
        jobs = [{"id": f"j{n}", "state": state, "title": state, "updated": "2026-10-09T10:00:00Z"}
                for n, state in enumerate(("active", "queued", "paused", "blocked", "delivered", "delivered",
                                           "done", "dropped"))]
        return vr.Agent("devex", "h", "agent", {"jobs": ok("op:jobs", "2026-10-09T11:00:25Z",
                                                           {"jobs": {"status": "ok", "jobs": jobs}}),
                                                "closed_jobs": CLOSED})

    def test_each_state_lands_in_one_count_or_none(self):
        jobs = vr.open_jobs(vr.ok_data(self.agent().sections["jobs"]))
        self.assertEqual([j["state"] for j in vr.working_jobs(jobs)], ["active", "queued", "paused", "blocked"])
        self.assertEqual(len(vr.delivered_jobs(jobs)), 2)
        # A state the deck does not know yet is work, never left out of both.
        self.assertEqual(len(vr.working_jobs([{"state": "awaiting-review"}])), 1)

    def test_no_delivered_jobs_still_says_so_and_a_failed_read_says_why(self):
        body = texts(vr.agent_body(fleet()[0], vr.Samples(), NOW, 100))
        i = body.index(next(t for t in body if t.startswith("Delivered jobs (0)")))
        self.assertEqual(body[i + 1], "  none")
        body = texts(vr.agent_body(fleet()[1], vr.Samples(), NOW, 100))
        self.assertTrue(any(t.startswith("Delivered jobs") and not t.startswith("Delivered jobs (")
                            for t in body), "no count where the jobs were not read")

    def test_a_narrow_agent_view_keeps_both_counts(self):
        body = texts(vr.agent_body(self.agent(), vr.Samples(), NOW, 30))
        self.assertTrue(all(vr.cells(t) <= 30 for t in body))
        self.assertTrue(any(t.startswith("Working jobs (4)") for t in body))
        self.assertTrue(any(t.startswith("Delivered jobs (2)") for t in body))

    def test_the_board_shows_working_and_delivered_apart(self):
        cells = vr.board_cells(self.agent(), NOW)
        self.assertEqual(cells["jobs"][0], "23/4")
        self.assertEqual(cells["delivered"][0], "2")
        header = texts([vr.board_header(vr.board_columns([self.agent()], 200))])[0]
        self.assertIn("closed/working", header)
        self.assertIn("delivered", header)

    def test_a_narrow_board_gives_up_delivered_first_and_keeps_the_working_count(self):
        wide = [c.key for c, _ in vr.board_columns([self.agent()], 200)]
        self.assertIn("delivered", wide)
        for width in range(200, 20, -1):
            keys = [c.key for c, _ in vr.board_columns([self.agent()], width)]
            if "delivered" not in keys:
                self.assertIn("jobs", keys, f"{width}: the working count outlasts delivered")
                break
        else:
            self.fail("no width drops delivered")

    def test_the_agent_view_lists_them_under_their_own_headings(self):
        body = texts(vr.agent_body(self.agent(), vr.Samples(), NOW, 100))
        self.assertTrue(any(t.startswith("Working jobs (4)") for t in body))
        self.assertTrue(any(t.startswith("Delivered jobs (2)") for t in body))
        work = body.index(next(t for t in body if t.startswith("Working jobs")))
        delivered = body.index(next(t for t in body if t.startswith("Delivered jobs")))
        self.assertTrue(all("delivered" not in t for t in body[work + 1:delivered]))
        self.assertFalse(any(t.startswith("  j6 ") or t.startswith("  j7 ") for t in body),
                         "done and dropped are not listed as open")


class AgentView(unittest.TestCase):
    def body(self, agent, samples=None, width=100):
        return texts(vr.agent_body(agent, samples or vr.Samples(), NOW, width))

    def test_every_section_with_its_source_and_age(self):
        body = self.body(fleet()[0])
        for heading in ("Session  op:states, 4 min ago", "Resources  proc-local, 4 min ago", "Working jobs (3)  op:jobs",
                        "Closed jobs (23)  hostexec", "Pull requests  pr-gate", "Tokens, 7 days  op:tokens, 7 min ago",
                        "Usage windows  op:usage"):
            self.assertTrue(any(t.startswith(heading) for t in body), heading)

    def test_session_state_and_what_it_waits_on(self):
        body = self.body(fleet()[0])
        self.assertIn("  state idle since 11:00Z", body)
        self.assertIn("  session 9c3ad185 · resumable", body)
        self.assertIn("  waits on agent-fabric activation PR (j34)", body)
        self.assertIn("  online · 1 session(s)", body)

    def test_jobs_with_their_times(self):
        body = self.body(fleet()[0])
        self.assertTrue(any(t.startswith("  j40   active    10:57Z  Fleet Deck R1") for t in body))
        self.assertTrue(any(t.startswith("  j34   blocked   Oct 08  Fleet Deck") for t in body))
        self.assertIn("  and 21 older", body)

    def test_tokens_usage_and_prs(self):
        body = self.body(fleet()[0])
        self.assertIn("  43.6M tokens in 1.2k requests", body)
        self.assertIn("    43.5M  claude-opus-5-5", body)
        self.assertIn("  5 hours   37%  resets 13:00Z", body)
        self.assertIn("  7 days    12%  resets Oct 14", body)
        self.assertIn("  #9  develop-qzapp/rust-ui-dev-01/feat/fleet-views  4 ahead", body)

    def test_a_failed_section_says_why_in_place(self):
        body = self.body(fleet()[1])
        i = next(i for i, t in enumerate(body) if t.startswith("Working jobs"))
        self.assertIn("is not a host operator", " ".join(" ".join(body[i + 1: i + 3]).split()))
        self.assertTrue(all(len(t) <= 60 for t in self.body(fleet()[1], width=60)))
        self.assertIn("  no-credentials", body)
        self.assertIn("  no requests recorded", body)

    def test_sparklines_from_distinct_samples_only(self):
        s = vr.Samples()
        for at, rss, cpu in (("t1", 100, 1.0), ("t1", 100, 1.0), ("t2", 200, 5.0), ("t3", 150, 3.0)):
            s.add(ok("proc-local", at, {"rss_kb": rss, "cpu_pct": cpu}))
        self.assertEqual(s.at, ["t1", "t2", "t3"])
        self.assertEqual(vr.sparkline(s.rss_kb, 10), "▁█▅")
        self.assertEqual(vr.sparkline([3, 3, 3], 10), "▁▁▁")
        self.assertEqual(vr.sparkline(s.cpu_pct, 10, ascii_only=True), "_@+")

    def test_scroll_is_clamped_to_the_body(self):
        a = fleet()[0]
        lines, scroll = vr.agent_lines(a, vr.Samples(), status(), 999, 100, 10)
        self.assertEqual(len(lines), 10)
        self.assertEqual(scroll, len(vr.agent_body(a, vr.Samples(), NOW, 100)) - 7)
        self.assertTrue(texts(lines)[0].startswith("architect-cto-01 @ develop-qzapp · live · "))
        self.assertEqual(texts(lines)[1], "architect-cto · herdr", "the one active job's project, not the session's")
        self.assertEqual(texts(lines)[-1], vr.whole(vr.AGENT_KEYS))

    def test_every_line_fits_a_narrow_overlay(self):
        for t in texts(vr.agent_lines(fleet()[0], vr.Samples(), status(), 0, 40, 60)[0]):
            self.assertLessEqual(len(t), 40)


class OtherAccountsText(unittest.TestCase):
    """Titles, branches and whys come from other accounts (the threat
    model): none may move the cursor or overflow its line."""

    def hostile(self):
        a = fleet()[0]
        jobs = [dict(j) for j in vr.open_jobs(JOBS["data"])]
        jobs[1]["title"] = "J1 fix\rFORGED\bx\nnext\x9bline"
        jobs[0]["title"] = "漢" * 60
        a.sections["jobs"] = ok("op:jobs", JOBS["at"], {"jobs": {"status": "ok", "jobs": jobs}})
        a.sections["prs"] = ok("pr-gate", PRS["at"], dict(PRS["data"], prs=[{"pr": 9, "branch": "b\r\x1b[31mred", "ahead": 1}]))
        b = fleet()[1]
        b.sections["jobs"] = bad("op:jobs", "refused\rFORGED")
        return [a, b]

    def assert_drawable(self, lines, width):
        for line in lines:
            text = vr.line_text(line)
            self.assertFalse([c for c in text if vr.unicodedata.category(c)[0] == "C"], repr(text))
            self.assertLessEqual(vr.cells(text), width, repr(text))

    def test_the_board_draws_no_control_character_and_fits_in_cells(self):
        for width in (140, 70, 40):
            self.assert_drawable(vr.board_lines(self.hostile(), {}, status(), 0, width, 20), width)
        row = texts(vr.board_lines(self.hostile(), {}, status(), 0, 140, 20))[2]
        self.assertTrue(row.startswith("> architect-cto-01"), row)
        self.assertIn("J1 fix" + vr.CONTROL + "FORGED", row)

    def test_the_agent_view_draws_no_control_character_and_fits_in_cells(self):
        for width in (100, 40):
            a = self.hostile()[0]
            self.assert_drawable(vr.agent_lines(a, vr.Samples(), status(), 0, width, 80)[0], width)
            self.assert_drawable(vr.agent_lines(self.hostile()[1], vr.Samples(), status(), 0, width, 80)[0], width)

    def test_a_wide_why_is_wrapped_by_cells_and_reaches_the_screen_whole(self):
        a = fleet()[1]
        a.sections["jobs"] = bad("op:jobs", "拒否" * 30 + " END")
        body = texts(vr.agent_lines(a, vr.Samples(), status(), 0, 40, 80)[0])
        joined = "".join(t.strip() for t in body)
        self.assertIn("拒否" * 30 + "END", joined.replace(" ", ""))
        self.assertTrue(all(vr.cells(t) <= 40 for t in body))

    def test_wrap_cells_keeps_words_and_splits_only_what_cannot_fit(self):
        self.assertEqual(vr.wrap_cells("ab cd ef", 5), ["ab cd", "ef"])
        self.assertEqual(vr.wrap_cells("ab cd ef", 5, indent="  "), ["ab cd", "  ef"])
        self.assertEqual(vr.wrap_cells("漢字漢字漢", 4), ["漢字", "漢字", "漢"])
        # A character wider than the room ends; an indent wider than the
        # width is dropped.
        self.assertEqual(vr.wrap_cells("漢", 1), ["漢"])
        self.assertEqual(vr.wrap_cells("abc def", 3, indent="    "), ["abc", "def"])
        # A character that fits the width but not beside the indent goes
        # without the indent.
        self.assertEqual(vr.wrap_cells("ab 漢", 3, indent="  "), ["ab", "漢"])
        for text, width, indent in (("ab 漢字 c", 3, "  "), ("x " * 9, 4, "  "), ("漢" * 7, 5, " ")):
            lines = vr.wrap_cells(text, width, indent)
            self.assertTrue(all(vr.cells(t) <= width for t in lines), lines)
            self.assertEqual("".join(lines).replace(" ", ""), text.replace(" ", ""))

    def test_wide_characters_are_measured_in_cells(self):
        self.assertEqual(vr.cells("漢字ab"), 6)
        self.assertEqual(vr.cells(vr.fit("漢" * 30, 40)), 39)
        self.assertEqual(vr.cells(vr.pad("漢字", 6, right=True)), 6)


class WhysOnScreen(unittest.TestCase):
    def test_prs_that_could_not_be_listed_are_said_in_the_footer(self):
        agents = fleet()
        agents[0].sections["prs"] = ok("pr-gate", PRS["at"], dict(PRS["data"], prs_ok=False))
        lines = texts(vr.board_lines(agents, {}, status(), 0, 140, 20))
        self.assertTrue(any(t.startswith("? pull requests not read for 1 agent on develop-qzapp: pr-gate could not list")
                            for t in lines), lines)

    def test_sections_past_the_footer_are_named_with_where_their_why_is(self):
        agents = fleet()
        for name in ("jobs", "usage", "host", "tokens"):
            for a in agents:
                a.sections[name] = bad(f"op:{name}", f"{name} refused")
        lines = texts(vr.failure_lines(agents, vr.BOARD_SECTIONS, 140, limit=3))
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[-1], "? also not read: host, tokens; why for tokens in each agent's view (Enter)")
        only_host = texts(vr.failure_lines(agents, ("jobs", "usage", "host"), 140, limit=2))
        self.assertEqual(only_host[-1], "? also not read: usage, host; why for usage in each agent's view (Enter)")


def attention(level, reason=None, since=None, **more):
    """fleet.py's attention record (agent-fabric tools/fabric/fleet.py, ATTENTION)."""
    data = {"level": level, "reason": reason, "since": since, "blocked": 0, "pending": 0,
            "context_pct": None, "context_at": None, "output": None}
    data.update(more)
    return ok("derived:states+jobs", "2026-10-09T11:00:22Z", data)


def agent(login, rec):
    return vr.Agent(login, "develop-qzapp", "agent", {"attention": rec})


class Attention(unittest.TestCase):
    def test_the_cell_says_the_reason_or_the_levels_word_with_its_age(self):
        cell = lambda rec: vr.attention_cell(rec, NOW)
        self.assertEqual(cell(attention("needs_input", "permission", "2026-10-09T11:01:00Z")), ("permission 4m", vr.NEEDS))
        self.assertEqual(cell(attention("needs_input", None, None)), ("needs you", vr.NEEDS))
        # A job blocked on someone else is the waiting-on column's, not this one's.
        self.assertEqual(cell(attention("waiting", "python-dev-01's #204", "2026-10-09T08:05:00Z")), (vr.NONE, vr.DIM))
        self.assertEqual(cell(attention("none")), (vr.NONE, vr.DIM))

    def test_what_is_not_known_never_reads_as_nothing_waiting(self):
        self.assertEqual(vr.attention_cell(None, NOW), (vr.UNREAD, vr.DIM))
        self.assertEqual(vr.attention_cell(bad("derived:states+jobs", "states: not known"), NOW), (vr.NOT_READ, vr.FAILED))
        self.assertEqual(vr.attention_cell(attention("later"), NOW), ("unknown", vr.FAILED))
        stale = dict(attention("needs_input", "question"), status="stale", why="states: timed out")
        self.assertEqual(vr.attention_cell(stale, NOW), ("question", vr.WARN))

    def test_every_style_of_the_cell_is_paired_with_a_word(self):
        for rec in (attention("needs_input"), attention("waiting"), attention("none")):
            text, style = vr.attention_cell(rec, NOW)
            self.assertTrue(text.strip(), style)

    def test_the_needs_you_order_puts_the_person_first_the_longest_waiting_first(self):
        agents = [agent("clear", attention("none")),
                  agent("unread", None),
                  agent("waits", attention("waiting", "x", "2026-10-09T09:00:00Z")),
                  agent("asks-late", attention("needs_input", "question", "2026-10-09T11:00:00Z")),
                  agent("asks-unknown", attention("needs_input")),
                  agent("asks-early", attention("needs_input", "permission", "2026-10-09T10:00:00Z"))]
        self.assertEqual([a.login for a in vr.board_order(agents, True, NOW)],
                         ["asks-early", "asks-late", "asks-unknown", "unread", "clear", "waits"],
                         "a job waiting on someone else is not the owner's: it ranks with the rest")
        self.assertEqual(vr.board_order(agents, False, NOW), agents)

    def test_n_and_N_go_round_the_agents_that_need_the_person(self):
        agents = [agent("a", attention("needs_input")), agent("b", attention("waiting")),
                  agent("c", attention("needs_input")), agent("d", None)]
        self.assertEqual(vr.next_needing(agents, 0, 1), 2)
        self.assertEqual(vr.next_needing(agents, 2, 1), 0)
        self.assertEqual(vr.next_needing(agents, 0, -1), 2)
        self.assertIsNone(vr.next_needing(agents[1:2] + agents[3:], 0, 1), "waiting is not on the person")

    def test_the_title_counts_who_needs_you_and_what_is_not_known(self):
        agents = [agent("a", attention("needs_input")), agent("b", None), agent("c", attention("none"))]
        self.assertEqual(vr.board_title(agents, NOW), "Fleet · 1 of 3 need you, 1 not known")
        self.assertEqual(vr.board_title(agents[2:], NOW), "Fleet · 0 of 1 need you")

    def test_compact_keeps_who_whether_and_what_and_the_keys_say_what_they_change_to(self):
        self.assertEqual([c.key for c, _ in vr.board_columns(fleet(), 140, compact=True)], ["login", "attention", "job"])
        self.assertIn(("s", "registry order"), vr.board_help(True, True))
        self.assertIn(("v", "full board"), vr.board_help(True, True))
        self.assertIn(("s", "needs-you order"), vr.board_help(False, False))
        self.assertIn(("v", "compact board"), vr.board_help(False, False))
        lines = texts(vr.board_lines(fleet(), {}, status(), 0, 200, 20, notice="no agent needs you now"))
        self.assertEqual(lines[-2], "no agent needs you now")

    def test_the_footer_keys_fit_an_80_column_pane_and_end_in_the_help_key(self):
        self.assertLessEqual(vr.cells(vr.whole(vr.BOARD_KEYS)), 80)
        self.assertEqual(texts(vr.board_lines(fleet(), {}, status(), 0, 80, 20))[-1], vr.whole(vr.BOARD_KEYS))
        self.assertTrue(vr.whole(vr.BOARD_KEYS).endswith(vr.HELP_KEY))

    def test_the_full_board_never_cuts_the_age_off_a_reason(self):
        cols = vr.board_columns(fleet(), 140)
        for rec in (attention("needs_input", "permission", "2026-10-08T12:00:00Z"),
                    dict(attention("needs_input", "permission", "2026-10-08T12:00:00Z"), status="stale", why="x")):
            row = texts([vr.board_row(agent("a", rec), cols, False, NOW)])[0]
            self.assertIn("permission 23h", row)

    def test_a_failed_attention_is_named_in_the_footer_with_its_why(self):
        agents = fleet()
        for a in agents:
            a.sections["attention"] = bad("derived:states+jobs", "states: the account's session state is not known")
        lines = texts(vr.failure_lines(agents, vr.BOARD_SECTIONS, 200, limit=3))
        self.assertIn("? attention not read for all agents on develop-qzapp: the account's session state is not known",
                      lines)

    def test_the_agent_view_says_unknown_for_every_field_fleet_could_not_tell(self):
        a = vr.Agent("x", "develop-qzapp", "agent", dict(FULL, attention=attention("needs_input")))
        body = texts(vr.agent_body(a, vr.Samples(), NOW, 100))
        self.assertIn("  needs you: the reason not said, since unknown", body)
        self.assertIn("  context unknown: no sample from the status line", body)
        self.assertIn("  output unknown", body)
        self.assertTrue(any(t.startswith("Attention  derived:states+jobs, 4 min ago") for t in body), "the panel says its age")

    def test_the_agent_view_says_what_fleet_told(self):
        rec = attention("needs_input", "permission", "2026-10-09T11:01:00Z", blocked=1, pending=2,
                        context_pct=63, context_at="2026-10-09T11:02:00Z", output="quiet")
        body = texts(vr.agent_body(vr.Agent("x", "h", "agent", dict(FULL, attention=rec)), vr.Samples(), NOW, 100))
        for line in ("  needs you: a permission prompt, since 11:01Z (4 min ago)", "  jobs blocked 1 · queued 2",
                     "  context 63% in use, sampled 3 min ago",
                     "  output quiet: nothing written in 30 s, which is not idle"):
            self.assertIn(line, body)
        self.assertIn("  nothing waits on you", texts(vr.attention_body(attention("none"), NOW, 100)))
        self.assertIn("  waiting on something not a person, since unknown", texts(vr.attention_body(attention("waiting"), NOW, 100)))


def watched(login, state="idle", level="none", running=False, missing="2026-10-09T11:02:00Z"):
    """An agent as the views see it: states, attention, and the derived watch record."""
    return vr.Agent(login, "develop-qzapp", "agent", {
        "states": ok("op:states", "2026-10-09T11:00:22Z", {"state": state, "sessions": [{"session": "s", "state": state}]}),
        "attention": attention(level),
        "watch": ok("derived:proc", "2026-10-09T11:04:50Z",
                    {"running": running, "missing_since": missing if running is False else None}),
    })


class InboxWatch(unittest.TestCase):
    def test_an_idle_agent_without_a_watch_for_two_minutes_is_flagged_with_how_long(self):
        self.assertEqual(vr.needs_you_cell(watched("a"), NOW), ("inbox off 3m", vr.WAITING))
        long = watched("a", missing="2026-10-08T12:00:00Z")
        row = texts([vr.board_row(long, vr.board_columns([long], 140), False, NOW)])[0]
        self.assertIn("inbox off 23h", row, "the age is never the cut")

    def test_a_short_gap_an_unknown_watch_or_a_busy_session_is_not_flagged(self):
        self.assertEqual(vr.needs_you_cell(watched("a", missing="2026-10-09T11:04:00Z"), NOW), (vr.NONE, vr.DIM))
        self.assertEqual(vr.needs_you_cell(watched("a", running=None), NOW), (vr.NONE, vr.DIM),
                         "a watch fleet.py does not report is unknown, never missing")
        self.assertEqual(vr.needs_you_cell(watched("a", running=True), NOW), (vr.NONE, vr.DIM))
        stale = watched("a", running=None)
        stale.sections["watch"]["data"]["missing_since"] = "2026-10-09T11:00:00Z"
        self.assertIsNone(vr.unwatched_since(stale, NOW), "an earlier missing read does not flag an unknown watch")
        self.assertIsNone(vr.unwatched_since(watched("a", state="working"), NOW))

    def test_a_stale_idle_is_not_idle(self):
        a = watched("a")
        a.sections["states"] = dict(a.sections["states"], status="stale", why="op:states: timed out")
        self.assertIsNone(vr.unwatched_since(a, NOW))

    def test_what_asks_for_the_person_wins_over_the_flag(self):
        text, style = vr.needs_you_cell(watched("a", level="needs_input"), NOW)
        self.assertEqual((text, style), (vr.NEEDS_YOU, vr.NEEDS))

    def test_the_flag_ranks_after_waiting_and_before_what_is_not_known(self):
        agents = [agent("clear", attention("none")), agent("unknown", None), watched("unwatched"),
                  agent("waits", attention("waiting", "x", "2026-10-09T09:00:00Z"))]
        self.assertEqual([a.login for a in vr.board_order(agents, True, NOW)],
                         ["unwatched", "unknown", "clear", "waits"])

    def test_the_title_counts_the_flagged(self):
        self.assertEqual(vr.board_title([watched("a"), watched("b", running=True)], NOW),
                         "Fleet · 0 of 2 need you, 1 no inbox watch")

    def test_the_agent_view_says_running_missing_since_or_unknown(self):
        lines = lambda a: texts(vr.agent_body(a, vr.Samples(), NOW, 100))
        self.assertIn("  inbox watch running", lines(watched("a", running=True)))
        self.assertIn("  inbox watch not running, missing since 11:02Z (3 min ago)", lines(watched("a")))
        self.assertIn("  inbox watch unknown", lines(watched("a", running=None)))


def blocked(login, *jobs, level="waiting"):
    """An agent with these blocked jobs: (id, blocked_on, updated[, cleared])."""
    listed = []
    for job in jobs:
        j = {"id": job[0], "state": "blocked", "title": "t", "blocked_on": job[1], "updated": job[2]}
        if len(job) > 3:
            j["cleared"] = job[3]
        listed.append(j)
    return vr.Agent(login, "develop-qzapp", "agent", {
        "states": ok("op:states", "2026-10-09T11:00:22Z", {"state": "working", "sessions": []}),
        "attention": attention(level),
        "jobs": ok("op:jobs", "2026-10-09T11:00:25Z", {"jobs": {"status": "ok", "jobs": listed}})})


class WaitingOn(unittest.TestCase):
    def test_a_blocker_naming_the_owner_needs_you_and_is_counted(self):
        a = blocked("a", ("j1", "the owner arms #15", "2026-10-09T08:05:00Z"))
        self.assertEqual(vr.needs_you_cell(a, NOW), ("owner 3h: the owner arms #15", vr.NEEDS))
        stale_jobs = blocked("s", ("j1", "the owner arms #15", "2026-10-09T08:05:00Z"))
        stale_jobs.sections["jobs"] = dict(stale_jobs.sections["jobs"], status="stale", why="op:jobs: timed out")
        self.assertEqual(vr.needs_you_cell(stale_jobs, NOW)[1], vr.WARN, "a stale job keeps its mark")
        self.assertEqual(vr.waiting_cell(a, NOW), (vr.NONE, vr.DIM), "said once, where it belongs")
        self.assertEqual(vr.board_title([a], NOW), "Fleet · 1 of 1 need you")
        self.assertEqual(vr.next_needing([a, blocked("b")], 1, 1), 0)

    def test_a_blocker_on_another_agent_waits_and_does_not_need_you(self):
        a = blocked("a", ("j1", "python-dev-01's #204", "2026-10-08T17:00:00Z"))
        self.assertEqual(vr.needs_you_cell(a, NOW), (vr.NONE, vr.DIM))
        self.assertEqual(vr.waiting_cell(a, NOW), ("18h: python-dev-01's #204", vr.WAITING))
        self.assertEqual(vr.board_title([a], NOW), "Fleet · 0 of 1 need you")
        self.assertIsNone(vr.next_needing([a], 0, 1))

    def test_a_cleared_blocker_reads_as_the_agents_to_move_on(self):
        a = blocked("a", ("j1", "pr:org/repo#12", "2026-10-08T17:00:00Z", True))
        self.assertEqual(vr.waiting_cell(a, NOW), ("cleared: pr:org/repo#12", vr.NORMAL))
        owner_cleared = blocked("b", ("j2", "the owner arms #15", "2026-10-09T08:05:00Z", True))
        self.assertEqual(vr.needs_you_cell(owner_cleared, NOW), (vr.NONE, vr.DIM), "a cleared wait is not the owner's")
        self.assertEqual(vr.waiting_cell(owner_cleared, NOW), ("cleared: the owner arms #15", vr.NORMAL))
        not_yet = blocked("c", ("j3", "pr:org/repo#12", "2026-10-08T17:00:00Z", False))
        self.assertEqual(vr.waiting_cell(not_yet, NOW)[1], vr.WAITING)

    def test_the_longest_blocked_job_is_shown_and_owners_words_need_a_whole_word(self):
        a = blocked("a", ("j2", "late", "2026-10-09T10:00:00Z"), ("j1", "early", "2026-10-09T06:00:00Z"),
                    ("j3", "no time", None))
        self.assertEqual(vr.waiting_cell(a, NOW)[0], "5h: early")
        for words in ("co-owner sign-off", "owners of the repo"):
            self.assertIsNone(vr.owner_job(blocked("b", ("j1", words, "2026-10-09T06:00:00Z"))), words)
        for words in ("Owner's merge", "OWNER arms #15", "owner-approved release"):
            self.assertIsNotNone(vr.owner_job(blocked("b", ("j1", words, "2026-10-09T06:00:00Z"))), words)

    def test_unread_or_failed_jobs_say_so_in_the_column(self):
        a = blocked("a")
        a.sections["jobs"] = None
        self.assertEqual(vr.waiting_cell(a, NOW), (vr.UNREAD, vr.DIM))
        a.sections["jobs"] = bad("op:jobs", NOT_OPERATOR)
        self.assertEqual(vr.waiting_cell(a, NOW), (vr.NOT_READ, vr.FAILED))


class Values(unittest.TestCase):
    def test_clock_and_age(self):
        self.assertEqual(vr.clock("2026-10-09T10:57:46Z", NOW), "10:57Z")
        self.assertEqual(vr.clock("2026-10-08T10:57:46Z", NOW), "Oct 08")
        self.assertEqual(vr.clock(None, NOW), vr.NONE)
        self.assertEqual(vr.age("2026-10-09T11:04:30Z", NOW), "30 s ago")
        self.assertEqual(vr.age("2026-10-07T11:04:30Z", NOW), "2 d ago")
        self.assertEqual(vr.age(None, NOW), "never")
        self.assertEqual([vr.short_age(t, NOW) for t in ("2026-10-09T11:04:15Z", "2026-10-09T10:05:00Z", "2026-10-07T11:00:00Z", None)],
                         ["45s", "1h", "2d", ""])

    def test_sizes_and_counts(self):
        self.assertEqual(vr.size_kb(531684), "519M")
        self.assertEqual(vr.size_kb(3 * 1024 * 1024), "3.0G")
        self.assertEqual(vr.count(43_650_000), "43.6M")
        self.assertEqual(vr.count(999), "999")


REFUSED = ("op:{s}: fabric-ctl {s}: fabric-ctl: develop-qzapp/ux-designer-01 is not a host operator in "
           "runtime/hosts/registry.json — no agent would answer; not sent")
# The cause as drawn: without the layers' names and without fabric-ctl's
# transport text (spec 10, the cause rule).
CAUSE = "develop-qzapp/ux-designer-01 is not a host operator in runtime/hosts/registry.json"
TRANSPORT = "no agent would answer"
REMEDY = "Open the deck as the operator's login."


def refused(*sections, why=REFUSED):
    return {s: bad(f"op:{s}", why.format(s=s)) for s in sections}


def non_operator(login="ux-designer-01"):
    """An agent as a login that is no host operator reads it: jobs, usage,
    tokens and host refused, attention told from the refused jobs."""
    secs = dict(FULL, **refused("jobs", "usage", "tokens", "host"))
    secs["attention"] = bad("derived:states+jobs", "jobs: " + REFUSED.format(s="jobs"))
    return vr.Agent(login, "develop-qzapp", "agent", secs)


class OneCauseOnce(unittest.TestCase):
    """Spec E: a cause that fails two or more sections is said once, whole,
    under the status line; each section points at it; none is blank."""

    def test_the_prefixes_each_layer_added_are_not_the_cause(self):
        self.assertEqual(vr.cause_of(REFUSED.format(s="jobs")), CAUSE)
        self.assertEqual(vr.cause_of("jobs: " + REFUSED.format(s="jobs")), CAUSE)
        # hostexec's program and login are layers (spec 10, revised: #73
        # review); its host is the cause's, kept in its identity.
        self.assertEqual(vr.cause_of("hostexec: fleet_proc on h: timeout"), "timeout")
        self.assertEqual(vr.cause_key("hostexec: fleet_proc on h: timeout"), ("h", "timeout"))
        self.assertEqual(vr.cause_key("closed_jobs: hostexec: fabric-jobs on develop-qzapp as rust-ui-dev-01: "
                                      "sudo: a password is required"),
                         ("develop-qzapp", "sudo: a password is required"))
        self.assertEqual(vr.cause_key("op:usage: timeout"), (None, "timeout"))
        self.assertEqual(vr.cause_of("hostexec: down"), "hostexec: down",
                         "a why without the layer's shape is not the layer: only layer names are stripped")
        self.assertEqual(vr.cause_of("hostexec: fleet_proc on h: "), "hostexec: fleet_proc on h:",
                         "a why that is only the layer is kept whole")
        self.assertEqual(vr.cause_of("jobs: "), "jobs:", "a why that is only a prefix is kept whole")

    def test_the_known_cause_drops_whatever_transport_text_follows_it(self):
        for tail in (" — no agent would answer; not sent", "; not sent", ": some future wording", ""):
            why = "op:jobs: fabric-ctl jobs: fabric-ctl: " + CAUSE + tail
            self.assertEqual(vr.cause_of(why), CAUSE, tail)
            self.assertEqual(vr.said_whole(why), CAUSE + ". " + REMEDY, tail)
        self.assertEqual(vr.said_whole("op:usage: timeout"), "timeout", "no remedy the deck does not know")

    def test_one_cause_of_many_sections_is_one_banner_with_the_remedy(self):
        agents = [non_operator("a"), non_operator("b")]
        lines = vr.board_lines(agents, {"develop-qzapp": agents[0].sections["host"]}, status(), 0, 80, 40)
        rows = texts(lines)
        banner = [r for r in rows[1:4] if r and not r.startswith("  agent")]
        self.assertTrue(banner[0].startswith("not read: "), banner)
        self.assertLessEqual(len(banner), 3)
        joined = " ".join(banner)
        self.assertIn(CAUSE, joined, "the cause whole")
        self.assertIn("Open the deck as the operator's login.", joined)
        for name in ("needs you", "jobs", "usage", "host", "tokens"):
            self.assertIn(name, joined)
        self.assertEqual(sum(CAUSE in r for r in rows), 0, "the cause is never repeated on one line either")
        self.assertEqual(joined.count("is not a host operator"), 1)
        self.assertFalse(any(TRANSPORT in r for r in rows), "fabric-ctl's transport text is never drawn")
        self.assertEqual({style for line in lines[1:1 + len(banner)] for _, style in line}, {vr.FAILED})
        self.assertIn("develop-qzapp: memory not read (see top)", rows)
        self.assertIn("? needs you, jobs, usage, host, tokens: not read (see top)", rows)
        row = next(r for r in rows if r.startswith("> a"))
        self.assertIn(vr.NOT_READ, row, "cells keep their `?`")

    def test_two_causes_are_two_banners_and_a_cause_of_one_section_none(self):
        a = vr.Agent("a", "h", "agent", dict(FULL, **refused("jobs", "usage"),
                                             **refused("proc", "prs", why="ssh: host key verification failed")))
        b = vr.Agent("b", "h", "agent", dict(FULL, tokens=bad("op:tokens", "tokens: disk full")))
        rows = texts(vr.board_lines([a, b], {}, status(), 0, 200, 40))
        starts = [r for r in rows if r.startswith("not read: ")]
        self.assertEqual(len(starts), 2)
        ssh = next(r for r in starts if "ssh" in r)
        self.assertIn("ssh: host key verification failed. It blocks resources and pull requests.", ssh)
        self.assertNotIn("operator's login", ssh, "a remedy only where the deck knows it")
        self.assertFalse(any("disk full" in r and r.startswith("not read") for r in rows), "one section: no banner")
        self.assertTrue(any(r.startswith("? tokens not read for 1 agent on h: disk full") for r in rows))

    def test_a_single_section_failure_is_said_in_place_with_no_banner(self):
        a = vr.Agent("a", "h", "agent", dict(FULL, jobs=bad("op:jobs", NOT_OPERATOR)))
        lines, _ = vr.agent_lines(a, vr.Samples(), status(), 0, 100, None)
        rows = texts(lines)
        self.assertFalse(rows[2].startswith("not read:"), rows[2])
        i = rows.index(next(r for r in rows if r.startswith("Working jobs")))
        self.assertIn("is not a host operator", " ".join(" ".join(rows[i + 1: i + 3]).split()))
        j = rows.index(next(r for r in rows if r.startswith("Delivered jobs")))
        self.assertEqual(rows[j + 1], "  not read (see Working jobs)")

    def test_the_agent_view_says_the_cause_once_and_no_section_is_blank(self):
        for width in (100, 60):
            lines, _ = vr.agent_lines(non_operator(), vr.Samples(), status(), 0, width, None)
            rows = texts(lines)
            self.assertTrue(rows[2].startswith("not read: "), rows[2])
            self.assertEqual(" ".join(rows).count("is not a host operator"), 1, width)
            headings = [i for i, line in enumerate(lines) if line and line[0][1] == vr.BOLD and i > 1]
            for i in headings:
                self.assertTrue(rows[i + 1].strip(), f"{rows[i]!r} is followed by a blank line")
            for title in ("Attention", "Working jobs", "Delivered jobs", "Tokens, 7 days", "Usage windows"):
                i = next(i for i, r in enumerate(rows) if r.startswith(title))
                self.assertEqual(rows[i + 1], "  not read (see top)", title)

    def test_working_jobs_never_read_as_none_when_not_read(self):
        for rec in (None, bad("op:jobs", "down")):
            a = vr.Agent("a", "h", "agent", dict(FULL, jobs=rec))
            body = texts(vr.agent_body(a, vr.Samples(), NOW, 100))
            i = next(i for i, r in enumerate(body) if r.startswith("Working jobs"))
            self.assertNotEqual(body[i + 1], "  none")
            self.assertTrue(body[i + 1].strip())

    def test_a_section_not_read_yet_says_so_under_its_heading(self):
        body = texts(vr.agent_body(vr.Agent("a", "h", "agent", {}), vr.Samples(), NOW, 100))
        for i, r in enumerate(body):
            if r and not r.startswith(" "):
                self.assertTrue(body[i + 1].strip(), f"{r!r} is followed by a blank line")


def joined(rows):
    """The rows as one text, so a wrapped why reads as one."""
    return " ".join(" ".join(rows).split())


class CauseRule(unittest.TestCase):
    """Spec 10's cause rule in each place a why is drawn, not only banners:
    no layer names, no transport text, and the remedy in place."""

    def assert_said(self, rows):
        text = joined(rows)
        self.assertIn(f"{CAUSE}. {REMEDY}", text)
        self.assertNotIn(TRANSPORT, text)
        self.assertNotIn("fabric-ctl", text)
        self.assertNotIn("op:jobs", text)

    def test_the_agent_views_in_place_line(self):
        a = vr.Agent("a", "h", "agent", dict(FULL, **refused("jobs")))
        for width in (40, 80, 200):
            rows = texts(vr.agent_lines(a, vr.Samples(), status(), 0, width, None)[0])
            i = next(i for i, r in enumerate(rows) if r.startswith("Working jobs"))
            j = next(i for i, r in enumerate(rows) if r.startswith("Delivered jobs"))
            self.assertTrue(rows[i + 1].startswith("  not read:"), rows[i + 1])
            self.assert_said(rows[i + 1:j])
            self.assertTrue(all(vr.cells(r) <= width for r in rows))

    def test_the_boards_footer_and_host_line(self):
        a = vr.Agent("a", "h", "agent", dict(FULL, **refused("jobs")))
        host = refused("host")["host"]
        rows = texts(vr.board_lines([a], {"h": host}, status(), 0, 300, 40))
        footer = next(r for r in rows if r.startswith("? jobs not read"))
        self.assert_said([footer])
        self.assert_said([next(r for r in rows if r.startswith("h: memory not read: "))])
        narrow = texts(vr.board_lines([a], {"h": host}, status(), 0, 80, 40))
        cut = next(r for r in narrow if r.startswith("? jobs not read"))
        self.assertTrue(cut.endswith("…"), "a one-section cause may be cut on the board, marked")

    def test_the_hosts_block(self):
        a = vr.Agent("a", "h", "agent", {"host": refused("host")["host"]})
        rows = texts(vr.hosts_lines([a], ["h"], {"h": a.sections["host"]}, status(), 80))
        i = next(i for i, r in enumerate(rows) if r.startswith("Memory, CPU, disk, largest: not read: "))
        self.assert_said(rows[i: i + 4])

    def test_the_prs_views_per_agent_line_wraps_whole(self):
        import report_render as rr
        a = vr.Agent("a", "h", "agent", {"prs": refused("prs")["prs"]})
        for width in (40, 80):
            rows = texts(rr.prs_lines([a], None, status(), 0, width, None)[0])
            i = next(i for i, r in enumerate(rows) if r.startswith("  a: not read:"))
            self.assert_said(rows[i:-1])
            self.assertFalse(any(r.endswith("…") for r in rows[i:-1]), "wrapped whole, never cut")
            self.assertTrue(all(vr.cells(r) <= width for r in rows))

    def test_a_stale_why_is_drawn_by_the_rule_too(self):
        old = dict(FULL["proc"], status="stale", why="op:proc: fabric-ctl proc: fabric-ctl: " + CAUSE + " — x")
        a = vr.Agent("a", "h", "agent", dict(FULL, proc=old))
        rows = texts(vr.agent_body(a, vr.Samples(), NOW, 200))
        self.assert_said([r for r in rows if "stale" in r])


def four_causes():
    """An agent whose sections fail for four causes: alpha blocks three,
    the rest two each, beta met first of those."""
    why = lambda cause: "op:{s}: fabric-ctl {s}: " + cause
    secs = dict(FULL, **refused("states", "attention", why=why("beta down")),
                **refused("proc", "prs", "tokens", why=why("alpha down")),
                **refused("jobs", "closed_jobs", why=why("gamma down")),
                **refused("presence", "usage", why=why("delta down")))
    return vr.Agent("a", "h", "agent", secs)


class BannerLimit(unittest.TestCase):
    """Spec 10: two banners at most, the most sections first; one line for
    the rest, and each of them said whole once."""

    def test_banners_are_ordered_by_sections_blocked_and_limited_to_two(self):
        for width in (80, 200):
            rows = texts(vr.agent_lines(four_causes(), vr.Samples(), status(), 0, width, None)[0])
            banners = [r for r in rows if r.startswith("not read: ")]
            self.assertTrue(banners[0].startswith("not read: alpha down. It blocks resources, pull requests and "
                                                  "tokens."), banners)
            self.assertTrue(banners[1].startswith("not read: beta down. It blocks session and attention."), banners)
            self.assertEqual(len(banners), 3, banners)
            more = joined(rows[rows.index(banners[2]):rows.index(banners[2]) + 2])
            # Delta and gamma tie at two sections; delta's presence is met first.
            self.assertTrue(more.startswith("not read: 2 more causes also block session, usage, jobs and closed jobs; "
                                            "each is said under its first section"), more)

    def test_each_further_cause_is_said_whole_under_its_first_section_and_pointed_at_after(self):
        for width, ascii_only in ((40, False), (80, False), (200, False), (80, True)):
            rows = texts(vr.agent_lines(four_causes(), vr.Samples(), status(), 0, width, None,
                                        ascii_only=ascii_only)[0])
            under = {r: rows[i + 1] for i, r in enumerate(rows[:-1]) if r and r == r.lstrip() and i > 1}
            heading = lambda title: next(r for r in under if r.startswith(title))
            self.assertEqual(under[heading("Working jobs")], "  not read: gamma down", width)
            self.assertEqual(under[heading("Delivered jobs")], "  not read (see Working jobs)")
            self.assertEqual(under[heading("Closed jobs")], "  not read (see Working jobs)")
            self.assertEqual(under[heading("Usage windows")], "  not read: delta down")
            for title in ("Session", "Attention", "Resources", "Pull requests", "Tokens, 7 days"):
                self.assertEqual(under[heading(title)], f"  {vr.SEE_TOP}", title)
            text = joined(rows)
            for cause in ("alpha down", "beta down", "gamma down", "delta down"):
                self.assertEqual(text.count(cause), 1, (cause, width))
            self.assertTrue(all(vr.cells(r) <= width for r in rows))

    def test_the_more_line_counts_the_sections_past_two_lines_and_never_cuts_its_pointer(self):
        more = {(None, "a"): ["states", "attention"], (None, "b"): ["proc", "jobs"],
                (None, "c"): ["closed_jobs", "usage"]}
        wide = vr.more_line(more, 200, vr.MORE_ON_BOARD)
        self.assertEqual(wide, ["not read: 3 more causes also block session, attention, resources, jobs, closed jobs "
                                "and usage; Enter on an agent says each whole"])
        two = vr.more_line(more, 50, vr.MORE_ON_BOARD)
        self.assertEqual(" ".join(two), "not read: 3 more causes also block 6 sections; Enter on an agent says each whole")
        self.assertEqual(len(two), 2)
        thin = vr.more_line(more, 20, vr.MORE_ON_BOARD)
        self.assertGreater(len(thin), 2, "a narrow pane gives it the lines it needs")
        self.assertTrue(" ".join(thin).endswith("Enter on an agent says each whole"))
        self.assertTrue(all(vr.cells(t) <= 20 for t in thin))
        self.assertEqual(vr.more_line({(None, "a"): ["x", "y"]}, 200, vr.MORE_ON_HOSTS),
                         ["not read: 1 more cause also blocks x and y; each host's block says it whole"])

    def test_the_board_points_every_shared_cause_at_the_top_and_names_the_rest(self):
        a = vr.Agent("a", "h", "agent", dict(FULL, **refused("states", "proc", why="op:{s}: one down"),
                                             **refused("jobs", "prs", "tokens", why="op:{s}: two down"),
                                             **refused("usage", "closed_jobs", why="op:{s}: three down")))
        for width, ascii_only in ((80, False), (200, False), (80, True)):
            rows = texts(vr.board_lines([a], {}, status(), 0, width, 40, ascii_only=ascii_only))
            self.assertTrue(rows[1].startswith("not read: two down. It blocks jobs, pull requests and tokens."),
                            rows[1])
            text = joined(rows)
            self.assertIn("not read: 1 more cause also blocks", text)
            self.assertIn("closed jobs", text)
            self.assertTrue(text.count("Enter on an agent says each whole") == 1)
            self.assertNotIn("three down", text, "the board cuts no cause of two sections into its footer")
            footer = [r for r in rows if r.startswith("? ")]
            self.assertEqual(len(footer), 1, footer)
            self.assertTrue(footer[0].startswith("? "), footer)
            self.assertIn("not read (see top)", footer[0])

    def test_hosts_name_the_rest_and_each_block_says_its_own(self):
        # one and two block three sections each; three, met first, blocks two.
        agents = [vr.Agent("a", "h1", "agent", dict(refused("states", "jobs", why="op:{s}: one down"),
                                                    **refused("proc", "tokens", "attention", why="op:{s}: two down"),
                                                    host=bad("op:host", "op:host: three down"))),
                  vr.Agent("b", "h2", "agent", dict(refused("host", "jobs", why="op:{s}: three down"),
                                                    **refused("attention", why="op:{s}: one down")))]
        hosts = {"h1": agents[0].sections["host"], "h2": agents[1].sections["host"]}
        rows = texts(vr.hosts_lines(agents, ["h1", "h2"], hosts, status(), 80))
        text = joined(rows)
        self.assertIn("not read: 1 more cause also blocks host and jobs; each host's block says it whole", text)
        self.assertEqual(rows.count("Memory, CPU, disk, largest: not read: three down"), 1)
        # h2's agent fails jobs for the same further cause: the machine line
        # says it once and names jobs, nothing under Agents says it again.
        self.assertEqual(rows.count("Memory, CPU, disk, largest: not read: three down. It also blocks jobs."), 1)
        self.assertEqual(sum("three down" in r for r in rows), 2, rows)


    def test_a_further_cause_of_agent_sections_only_is_said_in_its_hosts_block(self):
        # The third cause fails no host record: the block it is pointed at
        # says it under Agents (review F1).
        agents = [vr.Agent("a", "h1", "agent", dict(refused("host", "jobs", why="op:{s}: one down"),
                                                    **refused("states", "attention", why="op:{s}: three down"),
                                                    **refused("proc", "tokens", why="op:{s}: two down")))]
        rows = texts(vr.hosts_lines(agents, ["h1"], {"h1": agents[0].sections["host"]}, status(), 100))
        text = joined(rows)
        self.assertIn("each host's block says it whole", text)
        self.assertEqual(sum("two down" in r for r in rows), 1, rows)
        self.assertIn("Agents not read: two down. It blocks resources and tokens.", text)

    def test_delivered_points_where_the_cause_is_said_whole(self):
        # Review F2: a further cause first said under Session; Working jobs
        # points there, and Delivered points there too, never at a pointer.
        a = vr.Agent("a", "h", "agent", dict(refused("proc", "prs", "tokens", why="op:{s}: alpha down"),
                                              **refused("attention", "usage", "closed_jobs", why="op:{s}: beta down"),
                                              **refused("states", "jobs", why="op:{s}: gamma down")))
        rows = texts(vr.agent_lines(a, vr.Samples(), status(snapshot=True), 0, 100, None)[0])
        under = {rows[i]: rows[i + 1] for i in range(len(rows) - 1)}
        delivered = next(r for r in rows if r.startswith("Delivered jobs"))
        self.assertEqual(under[delivered], "  not read (see Session)")
        self.assertFalse(any(r == "  not read (see Working jobs)" for r in rows), rows)

    def test_a_why_that_only_mentions_the_known_cause_is_drawn_as_sent(self):
        why = "op:jobs: cannot tell whether x is not a host operator in runtime/hosts/registry.json"
        self.assertEqual(vr.cause_of(why), why[len("op:jobs: "):])

class BannerFit(unittest.TestCase):
    """Spec 10 (revised: narrow): a banner wraps whole in three lines;
    past three its sections become their count, then it takes the lines
    it needs. A word wider than the pane is broken, never cut, and the
    cause and the remedy are drawn whole at every width."""

    def banner(self, width, names=("attention", "jobs", "tokens", "usage")):
        return texts(vr.banner_lines({(None, CAUSE): list(names)}, width))

    def test_three_lines_then_the_count_then_the_lines_it_needs(self):
        self.assertEqual(len(self.banner(80)), 3)
        self.assertIn("It blocks attention, jobs, tokens and usage.", joined(self.banner(80)))
        for width in (60, 40, 32, 20):
            rows = self.banner(width)
            text = joined(rows)
            self.assertIn("It blocks 4 sections.", text, width)
            self.assertTrue(text.endswith(REMEDY), (width, rows))
            self.assertIn(CAUSE, text.replace("/ ", "/"), width)
            self.assertNotIn("…", text, width)
            self.assertTrue(all(vr.cells(r) <= width for r in rows), width)
        self.assertEqual(len(self.banner(60)), 3, "the count keeps it in three lines at 60")
        self.assertGreater(len(self.banner(40)), 3, "at 40 it takes the lines it needs")
        one = joined(self.banner(40, names=("jobs",)))
        self.assertIn("It blocks jobs.", one, "a count no shorter than the name is not taken")
        self.assertEqual(vr.blocked_forms(["a", "b", "c", "d", "e"]), ["a, b, c, d and e", "5 sections"])

    def test_a_word_wider_than_the_pane_breaks_after_its_last_slash(self):
        rows = self.banner(20)
        self.assertIn("develop-qzapp/", rows)
        self.assertIn("runtime/hosts/", rows)
        self.assertEqual(vr.wrap_cells("runtime/hosts/registry.json.", 12), ["runtime/", "hosts/", "registry.jso",
                                                                              "n."])

    def test_one_more_cause_reads_singular(self):
        rows = texts(vr.banner_lines({(None, "a down"): ["x", "y", "z"], (None, "b down"): ["x", "y"],
                                      (None, "c down"): ["p", "q"]}, 200))
        self.assertEqual(rows[-1], "not read: 1 more cause also blocks p and q; each is said under its first section")

    def test_the_banners_stay_under_the_last_title_line(self):
        rows = texts(vr.agent_lines(non_operator(), vr.Samples(), status(snapshot=True), 0, 32, None)[0])
        first = next(i for i, r in enumerate(rows) if r.startswith("not read:"))
        self.assertTrue(rows[first - 1].endswith("(jobs not read)"), rows[:first + 1])

    def test_a_short_pane_draws_one_banner_then_moves_it_into_the_body(self):
        def tops(height):
            rows = texts(vr.agent_lines(four_causes(), vr.Samples(), status(), 0, 80, height)[0])
            return rows, [r for r in rows if r.startswith("not read: ") and "It blocks" in r]
        rows, banners = tops(None)
        self.assertEqual(len(banners), 2)
        # Title 2 lines and footer 1; two banners and the more line (two
        # lines at 80) leave a body of three at 10, one banner and the
        # more line at 9.
        rows, banners = tops(10)
        self.assertEqual(len(banners), 2, rows)
        rows, banners = tops(9)
        self.assertEqual(len(banners), 1, rows)
        self.assertIn("not read: 3 more causes also block", joined(rows))
        self.assertTrue(rows[2].startswith("not read: alpha down"), "under the title lines")
        scrolled, _ = vr.agent_lines(four_causes(), vr.Samples(), status(), 3, 80, 9)
        self.assertIn("It blocks", joined(texts(scrolled)), "above the body, it does not scroll")
        rows, banners = tops(8)
        self.assertEqual(len(banners), 1, "drawn whole, as the body's first lines")
        scrolled, _ = vr.agent_lines(four_causes(), vr.Samples(), status(), 3, 80, 8)
        self.assertNotIn("It blocks", joined(texts(scrolled)), "it scrolls with the body")
        # The beta cause is now said under its first section, not in a banner.
        body = joined(texts(vr.agent_lines(four_causes(), vr.Samples(), status(), 0, 80, 8)[0]))
        whole = joined(texts(vr.agent_lines(four_causes(), vr.Samples(), status(), 0, 80, 200)[0]))
        self.assertIn("It blocks resources, pull requests and tokens", body)
        self.assertEqual(whole.count("beta down"), 1)

    def test_a_short_board_draws_banners_only_above_its_header(self):
        a = vr.Agent("a", "h", "agent", dict(FULL, **refused("states", "proc", why="op:{s}: one down"),
                                             **refused("jobs", "prs", "tokens", why="op:{s}: two down")))
        rows = texts(vr.board_lines([a], {}, status(), 0, 80, 40))
        self.assertEqual(sum(r.startswith("not read: ") and "It blocks" in r for r in rows), 2)
        # Status, header and a two-line footer: two banners leave three rows at 9.
        nine = texts(vr.board_lines([a], {}, status(), 0, 80, 9))
        self.assertEqual(sum(r.startswith("not read: ") and "It blocks" in r for r in nine), 2)
        self.assertTrue(nine[1].startswith("not read: "), "under the status line, above the header")
        # At 8 one banner and the line counting the other are as tall as
        # two: none leaves three rows, so none is drawn, never one in the
        # body (review ruling R1.1).
        short = texts(vr.board_lines([a], {}, status(), 0, 80, 8))
        self.assertNotIn("It blocks", joined(short))
        self.assertIn(vr.SEE_AGENT, joined(short))
        self.assertTrue(all(vr.cells(r) <= 80 for r in short))
        # Shorter still: every row is reachable, the keys stay, and the
        # footer points at where each cause is said whole.
        many = [a] + [vr.Agent(f"b{i}", "h", "agent", dict(FULL)) for i in range(4)]
        host = {"h": bad("op:host", "op:host: one down")}
        for height in (8, 7, 6, 5):
            for selected in range(5):
                rows = texts(vr.board_lines(many, {}, status(), selected, 80, height))
                self.assertEqual(len(rows), height)
                self.assertEqual(rows[-1], vr.whole(vr.BOARD_KEYS), (height, selected))
                self.assertEqual(sum(r.startswith("> ") for r in rows), 1, (height, selected, rows))
                self.assertNotIn("It blocks", joined(rows))
                self.assertNotIn(vr.SEE_TOP, joined(rows))
                self.assertIn(vr.SEE_AGENT, joined(rows))
        # A host line the same cause failed points the same way.
        rows = texts(vr.board_lines(many, host, status(), 0, 80, 8))
        self.assertNotIn("It blocks", joined(rows))
        self.assertIn(f"h: memory {vr.SEE_AGENT}", rows)

SUDO = "closed_jobs: hostexec: fabric-jobs on dq as {}: sudo: a password is required"
KEY_PROC = "hostexec: fleet_proc on h2: Host key verification failed."
KEY_CLOSED = "hostexec: fabric-jobs on h2 as {}: Host key verification failed."
# Words a why line never draws (spec 10, E.2): layer names, source identifiers.
NOT_IN_A_WHY = ("hostexec", "op:", "closed_jobs", "proc", "states", "prs_unplaced", "fabric-ctl")


def e2_fleet():
    """Acceptance E.2's shape, scaled down: three agents on dq, one of them
    the deck's own login, which reads its own closed jobs; two on h2,
    which this login cannot reach. Every op is refused (not an operator)."""
    out = []
    for login, host in (("self", "dq"), ("d1", "dq"), ("d2", "dq"), ("f1", "h2"), ("f2", "h2")):
        secs = dict(FULL, **refused("jobs", "usage", "tokens", "host"))
        secs["attention"] = bad("derived:states+jobs", "jobs: " + REFUSED.format(s="jobs"))
        if host == "h2":
            secs["proc"] = bad("hostexec", KEY_PROC)
            secs["closed_jobs"] = bad("hostexec", KEY_CLOSED.format(login))
        elif login != "self":
            secs["closed_jobs"] = bad("hostexec", SUDO.format(login))
        out.append(vr.Agent(login, host, "agent", secs))
    return out


def e2_hosts(agents):
    return {"dq": agents[0].sections["host"], "h2": agents[3].sections["host"]}


def why_rows(rows):
    """The rows that say a why: banners, the more line, `not read` lines,
    the footer's `?` and `~` lines; never a heading's source label."""
    return [r for r in rows if "not read" in r or r.startswith(("? ", "~ ")) or r.lstrip().startswith("~ ")]


class HostCause(unittest.TestCase):
    """Spec 10, revised: #73 review: hostexec's program and login are layer
    names, its host is part of the cause; a section is named by its word;
    a footer line counts only its own cause's agents."""

    def test_the_same_words_from_two_hosts_are_two_causes(self):
        pairs = [("proc", KEY_PROC), ("closed_jobs", KEY_CLOSED.format("f1")),
                 ("proc", KEY_PROC.replace("h2", "h3"))]
        self.assertEqual(vr.shared_causes(pairs, least=1),
                         {("h2", "Host key verification failed."): ["proc", "closed_jobs"],
                          ("h3", "Host key verification failed."): ["proc"]})

    def test_one_hosts_cause_of_two_sections_is_a_banner_naming_the_host_on_the_board(self):
        agents = e2_fleet()
        rows = texts(vr.board_lines(agents, e2_hosts(agents), status(snapshot=True), None, 200, None))
        self.assertEqual(rows[2], "not read on h2: Host key verification failed. It blocks resources and closed jobs.")
        self.assertTrue(rows[1].startswith("not read: develop-qzapp/ux-designer-01 is not a host operator"),
                        "a cause no hostexec carried is no one host's")
        self.assertIn("It blocks needs you, jobs, usage, host and tokens.", rows[1])

    def test_the_agent_view_draws_no_host_its_title_names(self):
        rows = texts(vr.agent_lines(e2_fleet()[3], vr.Samples(), status(snapshot=True), 0, 80, None)[0])
        self.assertIn("not read: Host key verification failed. It blocks resources and closed jobs.", rows)
        self.assertFalse(any("on h2" in r for r in rows), rows)
        one = vr.Agent("d1", "dq", "agent", dict(FULL, closed_jobs=bad("hostexec", SUDO.format("d1"))))
        rows = texts(vr.agent_lines(one, vr.Samples(), status(snapshot=True), 0, 80, None)[0])
        i = next(i for i, r in enumerate(rows) if r.startswith("Closed jobs"))
        self.assertEqual(rows[i + 1], "  not read: sudo: a password is required")

    def test_a_footer_line_counts_only_its_causes_agents_and_names_their_host(self):
        agents = e2_fleet()
        for width in (200, 80):
            rows = texts(vr.board_lines(agents, e2_hosts(agents), status(snapshot=True), None, width, None))
            footer = [r for r in rows if r.startswith("? ")]
            # closed jobs is on the see-top line (h2's banner) and has a line
            # of its own for dq's cause, which counts dq's two agents only.
            # At 80 the see-top line names its sections by their count.
            self.assertIn("closed jobs" if width == 200 else "7 sections", footer[0])
            self.assertEqual(footer[1], "? closed jobs not read for 2 agents on dq: sudo: a password is required")
            self.assertEqual(len(footer), 2, footer)

    def test_a_sections_lines_are_ordered_by_count_and_cut_past_the_limit_as_another_cause(self):
        agents = [vr.Agent(f"a{i}", "h", "agent", {"tokens": bad("op:tokens", "one down")}) for i in range(2)]
        agents += [vr.Agent(f"b{i}", "g", "agent", {"tokens": bad("op:tokens", "two down")}) for i in range(3)]
        agents += [vr.Agent("c", "k", "agent", {"usage": bad("op:usage", "three down")})]
        rows = texts(vr.failure_lines(agents, vr.BOARD_SECTIONS, 120, limit=4))
        self.assertEqual(rows, ["? usage not read for 1 agent on k: three down",
                                "? tokens not read for 3 agents on g: two down",
                                "? tokens not read for 2 agents on h: one down"])
        two = vr.Agent("d", "k", "agent", {"proc": bad("op:proc", "four down")})
        rows = texts(vr.failure_lines(agents + [two], vr.BOARD_SECTIONS, 120, limit=3))
        self.assertEqual(rows[:2], ["? resources not read for 1 agent on k: four down",
                                    "? usage not read for 1 agent on k: three down"])
        self.assertEqual(rows[2], "? also not read: tokens; why for tokens in each agent's view (Enter)")
        # One of tokens' three lines shown, the others past the limit.
        more = agents[:5] + [vr.Agent(f"c{i}", "k", "agent", {"tokens": bad("op:tokens", "three down")})
                             for i in range(4)]
        rows = texts(vr.failure_lines(more, vr.BOARD_SECTIONS, 120, limit=2))
        self.assertEqual(rows, ["? tokens not read for 4 agents on k: three down",
                                "? also not read: tokens (another cause); why for tokens in each agent's view (Enter)"])

    def test_agents_whose_cause_blocks_two_sections_join_the_see_top_line(self):
        agents = [vr.Agent("a", "h", "agent", {"proc": bad("op:proc", "x down"), "tokens": bad("op:tokens", "x down")}),
                  vr.Agent("b", "g", "agent", {"proc": bad("op:proc", "y down")})]
        causes = vr.shared_causes(vr.failed_pairs(agents, vr.BOARD_SECTIONS))
        rows = texts(vr.failure_lines(agents, vr.BOARD_SECTIONS, 120, 3, see_top=causes, words=vr.BOARD_WORDS))
        self.assertEqual(rows, ["? resources, tokens: not read (see top)",
                                "? resources not read for 1 agent on g: y down"])

    def test_at_80_every_footer_line_keeps_the_start_of_its_cause(self):
        long_host = "a-rather-long-host-name-25"
        agents = [vr.Agent(f"a{i}", long_host, "agent", {"prs": bad("op:prs", "pr-gate: GitHub did not answer")})
                  for i in range(29)] + [vr.Agent("b", "g", "agent", {})]
        rows = texts(vr.failure_lines(agents, vr.BOARD_SECTIONS, 80, 3))
        self.assertTrue(rows[0].startswith(f"? pull requests not read for 29 agents on {long_host}: pr-gate"), rows)
        self.assertLessEqual(vr.cells(rows[0]), 80)

    def test_no_why_line_names_a_layer_or_a_source(self):
        agents = e2_fleet()
        screens = []
        for width in (200, 80):
            screens.append(texts(vr.board_lines(agents, e2_hosts(agents), status(snapshot=True), None, width, None)))
            screens.append(texts(vr.hosts_lines(agents, ["dq", "h2"], e2_hosts(agents), status(snapshot=True), width)))
            for a in (agents[1], agents[3]):
                screens.append(texts(vr.agent_lines(a, vr.Samples(), status(snapshot=True), 0, width, None)[0]))
        for rows in screens:
            for r in why_rows(rows):
                for word in NOT_IN_A_WHY:
                    self.assertNotIn(word, r, (word, r))

    def test_hosts_says_a_cause_no_banner_ever_gave_under_the_agents_line(self):
        agents = e2_fleet()
        rows = texts(vr.hosts_lines(agents, ["dq", "h2"], e2_hosts(agents), status(snapshot=True), 120))
        h2 = rows.index(next(r for r in rows if r.startswith("── h2")))
        self.assertTrue(rows[h2 + 2].startswith("Agents   2 idle"), rows[h2 + 2])
        self.assertIn("RSS ? · CPU ?", rows[h2 + 2])
        self.assertEqual(rows[h2 + 3], "Agents not read: Host key verification failed. It blocks resources.")
        self.assertFalse(any("on h2" in r for r in rows), "the block's heading names the host")
        self.assertEqual(sum("Host key" in r for r in rows), 1, "said once")


CUT_POINTER = re.compile(r"\([^)]*…")


def footer_entries(rows: list[str], hosts) -> list[str]:
    """A board's footer above its keys, each `?`, `~` and host line with
    the lines it wrapped onto joined back to it."""
    # The header is the last line before the pointer to give way (spec 10).
    i = next((i for i, r in enumerate(rows) if r.startswith("  agent")), 0) + 1
    while i < len(rows) - 1 and (rows[i] == "" or rows[i].startswith(("> ", "  "))):
        i += 1
    starts = ("? ", "~ ") + tuple(f"{h}: " for h in hosts)
    entries: list[str] = []
    for r in rows[i:-1]:
        if r.startswith(starts) or not entries:
            entries.append(r)
        else:
            entries[-1] += " " + r
    return entries


class ShortBoard(unittest.TestCase):
    """Review rulings on the short board (R1.1-R1.3, F3) and blocked_forms
    (ruling 2), over fixtures at every width and height a pane takes."""

    def boards(self):
        e2 = e2_fleet()
        four = [four_causes()] + [vr.Agent(f"b{i}", "h", "agent", dict(FULL)) for i in range(4)]
        return [(e2, e2_hosts(e2)), (four, {"h": bad("op:host", "op:host: alpha down"), "g": None})]

    def test_see_top_only_beside_a_banner_no_pointer_cut_and_rows_and_keys_drawn(self):
        for agents, hosts in self.boards():
            for width in range(40, 201, 10):
                for height in range(8, 21):
                    for selected in (0, len(agents) // 2, len(agents) - 1):
                        rows = texts(vr.board_lines(agents, hosts, status(), selected, width, height))
                        at = (width, height, selected)
                        self.assertEqual(len(rows), height, at)
                        banner = rows[1].startswith("not read")
                        if any(vr.SEE_TOP in r for r in rows):
                            self.assertTrue(banner, (at, rows))
                        else:
                            self.assertIn(vr.SEE_AGENT.split()[-1], " ".join(rows), (at, rows))
                        for r in rows:
                            if "not read" in r:
                                self.assertIsNone(CUT_POINTER.search(r), (at, r))
                        self.assertEqual(sum(r.startswith("> ") for r in rows), 1, (at, rows))
                        if height >= 9:
                            self.assertEqual(rows[-1], vr.footer_text(vr.BOARD_KEYS, width), (at, rows))
                        self.assertTrue(all(vr.cells(r) <= width for r in rows), at)

    def test_the_pointer_gives_up_its_names_then_its_list_then_wraps(self):
        names = ["needs you", "resources", "jobs", "closed jobs", "usage", "host", "tokens"]
        self.assertEqual(vr.pointer_lines(names, vr.SEE_TOP, 200),
                         ["? needs you, resources, jobs, closed jobs, usage, host, tokens: not read (see top)"])
        self.assertEqual(vr.pointer_lines(names, vr.SEE_TOP, 60), ["? 7 sections: not read (see top)"])
        self.assertEqual(vr.pointer_lines(names, vr.SEE_AGENT, 51), ["? 7 sections: not read (Enter on an agent says why)"])
        self.assertEqual(vr.pointer_lines(names, vr.SEE_AGENT, 40), ["? not read (Enter on an agent says why)"])
        self.assertEqual(vr.pointer_lines(names, vr.SEE_AGENT, 30), ["? not read (Enter on an agent", "says why)"])
        self.assertEqual(vr.pointer_lines(["jobs"], vr.SEE_TOP, 22), ["? not read (see top)"],
                         "one section is never counted")

    def test_a_host_line_keeps_its_host_whole_and_wraps_its_pointer(self):
        rec = bad("op:host", REFUSED.format(s="host"))
        causes = vr.shared_causes([("host", rec["why"]), ("jobs", rec["why"])])
        rows = texts(vr.host_lines("develop-qzapp", rec, causes, vr.SEE_AGENT, 40))
        self.assertEqual(rows, ["develop-qzapp: memory not read (Enter on", "an agent says why)"])
        self.assertEqual(texts(vr.host_lines("develop-qzapp", rec, causes, vr.SEE_TOP, 40)),
                         ["develop-qzapp: memory not read (see top)"])

    def single_causes(self):
        """boards()[1] with one more cause of one section each, so its
        footer holds more `?` lines than the limit (review F9)."""
        agents, hosts = self.boards()[1]
        agents[2].sections["usage"] = bad("op:usage", "usage down")
        agents[3].sections["tokens"] = bad("op:tokens", "tokens down")
        return agents, hosts

    def test_the_question_lines_give_way_before_the_keys(self):
        agents, hosts = self.single_causes()
        header = vr.line_text(vr.board_header(vr.board_columns(agents, 80, False)))
        g, h = "g: memory …", "h: memory not read (Enter on an agent says why)"
        pointer = "? 7 sections: not read (Enter on an agent says why)"
        usage = "? usage not read for 1 agent on h: delta down"
        tail = "? also not read: 2 sections; why in each agent's view (Enter)"
        # Below line 1, spec 10's order on a short board, one step per line
        # taken away: the other `?` lines to the tail, the hosts past the
        # first, the tail, the first host, the header, and last the line
        # that points (ux-designer-01's answer to Q1). One row stays.
        for height, above, below in ((9, [header], [g, h, pointer, usage, tail]),
                                     (8, [header], [g, h, pointer, tail]),
                                     (7, [header], [g, pointer, tail]),
                                     (6, [header], [g, pointer]),
                                     (5, [header], [pointer]),
                                     (4, [], [pointer]),
                                     (3, [], [])):
            rows = texts(vr.board_lines(agents, hosts, status(), 0, 80, height))
            self.assertEqual(rows[1:], above + [rows[1 + len(above)]] + below + [vr.whole(vr.BOARD_KEYS)], height)
            self.assertTrue(rows[1 + len(above)].startswith("> a "), height)

    def test_a_line_that_points_outranks_a_second_row(self):
        # E.3's last clause: past line 1, the selected row and the keys,
        # the first line a board keeps is a `?` line that points, so a `?`
        # cell on screen always has one (Q1; at 40 columns from 5 lines).
        for agents, hosts in self.boards():
            for width in range(20, 201, 10):
                least = 3 + len(vr.pointer_lines([], vr.SEE_AGENT, width))
                for height in range(least, 21):
                    for selected in (0, len(agents) // 2, len(agents) - 1):
                        rows = texts(vr.board_lines(agents, hosts, status(), selected, width, height))
                        at = (width, height, selected, rows)
                        entries = footer_entries(rows, hosts)
                        self.assertTrue(any(e.startswith("? ") and e.endswith((vr.SEE_AGENT, vr.SEE_TOP))
                                            for e in entries), at)
        agents, hosts = self.boards()[0]
        rows = texts(vr.board_lines(agents, hosts, status(), 0, 40, 5))
        self.assertEqual(rows[3], "? not read (Enter on an agent says why)")

    def test_no_second_row_while_no_line_points(self):
        # Spec 10 step 8 (review F14): a spare line too short for the
        # pointer holds the header where it fits, else stays blank, never a
        # second row of `?` cells with nothing saying where their cause is.
        for agents, hosts in self.boards() + [self.single_causes()]:
            for width in range(12, 201, 2):
                for height in range(3, 21):
                    rows = texts(vr.board_lines(agents, hosts, status(), 0, width, height))
                    entries = footer_entries(rows, hosts)
                    if not any(e.startswith("? ") for e in entries):
                        body = [r for r in rows[1:-1] if r.startswith(("> ", "  ")) and not r.startswith("  agent")]
                        self.assertEqual(len(body), 1, (width, height, rows))
        agents, hosts = self.boards()[0]
        rows = texts(vr.board_lines(agents, hosts, status(), 0, 30, 4))
        self.assertTrue(rows[1].startswith("  agent") and rows[2].startswith("> self"), rows)

    def test_the_tail_outranks_a_line_of_one_cause_when_it_wraps(self):
        # Review F13: at 40 columns the tail takes two lines, and a line of
        # one cause kept in its place would leave tokens named nowhere.
        agents, hosts = self.single_causes()
        header = vr.line_text(vr.board_header(vr.board_columns(agents, 40, False)))
        pointer = "? not read (Enter on an agent says why)"
        tail = ["? also not read; why in each agent's", "view (Enter)"]
        rows = texts(vr.board_lines(agents, hosts, status(), 0, 40, 8))
        self.assertEqual(rows[1:-1], [header, rows[2], "g: memory …", pointer, *tail])
        causes = vr.shared_causes(vr.failed_pairs(agents, vr.BOARD_SECTIONS))
        for limit in range(0, 3):
            self.assertEqual(texts(vr.failure_lines(agents, vr.BOARD_SECTIONS, 40, limit, see_top=causes,
                                                    pointer=vr.SEE_AGENT, words=vr.BOARD_WORDS)),
                             [pointer, *tail], limit)
        # Below 39 columns both wrap: at full height they still both stand,
        # past the footer limit, rather than leave a section unnamed.
        rows = texts(vr.board_lines(agents, hosts, status(), 0, 30, 20))
        self.assertIn("? also not read; why in each", rows)
        self.assertTrue(any(r.startswith("? not read (") for r in rows), rows)

    def test_a_tail_is_never_cut(self):
        labels = ["usage (another cause)", "tokens (another cause)"]
        names = ["usage", "tokens"]
        self.assertEqual(vr.tail_lines("? also not read", labels, names, 120),
                         ["? also not read: usage (another cause), tokens (another cause); "
                          "why for usage, tokens in each agent's view (Enter)"])
        self.assertEqual(vr.tail_lines("? also not read", labels, names, 80),
                         ["? also not read: 2 sections; why in each agent's view (Enter)"])
        self.assertEqual(vr.tail_lines("? also not read", labels + ["host"], names + ["host"], 80),
                         ["? also not read: 3 sections; why in each agent's view (Enter) and the host line"])
        self.assertEqual(vr.tail_lines("? also not read", labels, names, 52),
                         ["? also not read; why in each agent's view (Enter)"])
        self.assertEqual(vr.tail_lines("? also not read", labels, names, 30),
                         ["? also not read; why in each", "agent's view (Enter)"])
        self.assertEqual(vr.tail_lines("? also not read", ["host"], ["host"], 10), ["? also not", "read"])

    def test_on_a_short_narrow_board_no_footer_entry_is_kept_in_part(self):
        # Every footer entry, its wrapped lines joined, closes each `(` it
        # opens; only a line of one cause may end cut (spec 10), and a
        # host's lines are drawn all or none (review F8, F9).
        for agents, hosts in (self.boards()[0], self.single_causes()):
            for width in range(30, 41):
                for height in range(4, 21):
                    rows = texts(vr.board_lines(agents, hosts, status(), 0, width, height))
                    at = (width, height)
                    self.assertEqual(len(rows), height, at)
                    self.assertTrue(all(vr.cells(r) <= width for r in rows), at)
                    self.assertEqual(sum(r.startswith("> ") for r in rows), 1, (at, rows))
                    self.assertEqual(rows[-1], vr.footer_text(vr.BOARD_KEYS, width), (at, rows))
                    for entry in footer_entries(rows, hosts):
                        if entry.endswith("…") and entry != entry.split(":")[0] + ": memory " + vr.UNREAD:
                            self.assertRegex(entry, r"^(\? \S.* not read for |~ )", (at, entry))
                            continue
                        self.assertEqual(entry.count("("), entry.count(")"), (at, entry))

    def test_a_notice_takes_only_the_room_the_keys_and_one_row_leave(self):
        # The notice is the first part a short board gives up, so the
        # screen's final cut to its height never takes the keys (F12).
        notice = "no agent needs you now"
        for agents, hosts in (self.boards()[0], self.single_causes()):
            for width in (30, 40, 80):
                for height in range(4, 13):
                    rows = texts(vr.board_lines(agents, hosts, status(), 0, width, height, notice=notice))
                    at = (width, height, rows)
                    self.assertEqual(len(rows), height, at)
                    self.assertEqual(sum(r.startswith("> ") for r in rows), 1, at)
                    self.assertEqual(rows[-1], vr.footer_text(vr.BOARD_KEYS, width), at)

    def test_one_section_is_always_named(self):
        self.assertEqual(vr.blocked_forms(["closed jobs"]), ["closed jobs"])
        for width in (30, 40, 80):
            text = joined(texts(vr.banner_lines({("dq", "sudo: a password is required"): ["closed_jobs"]}, width)))
            self.assertIn("It blocks closed jobs.", text, width)
            self.assertNotIn("1 section", text)
        self.assertEqual(vr.blocked_forms(["a", "b"]), ["a and b"], "two are counted only where that is shorter")


def with_jobs(*jobs, project="interweave"):
    states = dict(STATES, data=dict(STATES["data"], project=project))
    return vr.Agent("a", "develop-qzapp", "agent", {
        "states": states, "jobs": ok("op:jobs", JOBS["at"], {"jobs": {"status": "ok", "jobs": list(jobs)}})})


class HostOnTheTitleLine(unittest.TestCase):
    """Spec A2: `<login> @ <host>` first; line 2 the role and the project of
    the one active job, never one picked of several."""

    def test_the_host_is_on_line_one_and_not_on_line_two(self):
        lines, _ = vr.agent_lines(fleet()[0], vr.Samples(), status(focused=False), 0, 100, 30)
        self.assertEqual(texts(lines)[0], "PAUSED · oldest value 4 min ago · architect-cto-01 @ develop-qzapp · not focused")
        self.assertNotIn("develop-qzapp", texts(lines)[1])

    def test_the_four_project_cases(self):
        def where(a):
            project, reason = vr.project_and_reason(a)
            return f"{project} {reason}" if reason else project
        one = {"id": "j1", "state": "active", "project": "fleetdeck"}
        self.assertEqual(where(with_jobs(one, {"id": "j2", "state": "queued", "project": "x"})), "fleetdeck")
        self.assertEqual(where(with_jobs(dict(one, project=None))), "interweave (job names no project)")
        self.assertEqual(where(with_jobs()), "interweave (no single active job)")
        self.assertEqual(where(with_jobs(one, dict(one, id="j2", project="other"))),
                         "interweave (no single active job)")
        a = with_jobs(one)
        a.sections["jobs"] = bad("op:jobs", NOT_OPERATOR)
        self.assertEqual(where(a), "interweave (jobs not read)")
        a.sections["jobs"] = None
        self.assertEqual(where(a), "interweave (jobs not read yet)", "not read yet is apart from failed")
        self.assertEqual(vr.where_piece(*vr.agent_where(with_jobs(one)), 200, " · "), "architect-cto · fleetdeck")

    def line2(self, a, width, **kw):
        lines, _ = vr.agent_lines(a, vr.Samples(), status(snapshot=True), 0, width, None, **kw)
        return texts(lines)[1]

    def test_a2_2_the_where_piece_keeps_the_reason_whole_and_cuts_the_project_first(self):
        for rec, reason in ((bad("op:jobs", NOT_OPERATOR), "(jobs not read)"), (None, "(jobs not read yet)")):
            a = with_jobs(project="a-long-session-project-name")
            a.sections["jobs"] = rec
            whole = self.line2(a, 200)
            self.assertEqual(whole, f"architect-cto · a-long-session-project-name {reason}")
            narrow = self.line2(a, len(whole) - 10)
            self.assertTrue(narrow.endswith(" " + reason), narrow)
            self.assertTrue(narrow.startswith("architect-cto · a-long-"), "the project is cut, not the role")
            self.assertIn("…", narrow)
            self.assertLessEqual(vr.cells(narrow), len(whole) - 10)
            # Narrower: the role is cut once the project is at its floor,
            # and below that the reason takes a line of its own. It is
            # never cut, and a role or project is never dropped whole.
            for width in range(20, 201):
                rows = vr.agent_lines(a, vr.Samples(), status(snapshot=True), 0, width, None)[0]
                where = [vr.line_text(r) for r in rows[1:] if r and r[-1][1] == vr.DIM][:3]
                self.assertTrue(any(w.endswith(reason) for w in where), (width, where))
                self.assertTrue(all(vr.cells(w) <= width for w in where), width)
                project = next(w for w in where if "·" in w).split(" · ")[-1].split(" (")[0]
                self.assertGreaterEqual(vr.cells(project), 3, (width, project))
            self.assertTrue(self.line2(a, 40, ascii_only=True).startswith("architect-cto | "))

    def ux(self, login="ux-designer-01", jobs=None):
        a = non_operator(login)
        a.sections["states"] = dict(STATES, data=dict(STATES["data"], project="interweave", role="ux-designer"))
        if jobs is not None:
            a.sections["jobs"] = jobs
        return a

    def title(self, a, st, width):
        """The title lines: everything above the first banner line."""
        rows = texts(vr.agent_lines(a, vr.Samples(), st, 0, width, None)[0])
        return rows[:next(i for i, r in enumerate(rows) if r.startswith("not read:"))]

    def test_a2_3_the_login_stays_whole_on_line_one_while_it_can(self):
        snap = status(snapshot=True, oldest="2026-10-09T11:02:00Z")
        age = "3 min ago"
        self.assertEqual(self.title(self.ux(), snap, 80),
                         [f"ux-designer-01 @ develop-qzapp · snapshot · oldest value {age}",
                          "ux-designer · interweave (jobs not read)"], "the long form, whole")
        self.assertEqual(self.title(self.ux(), snap, 60)[0], f"ux-designer-01 @ develop-qzapp · snapshot · {age}")
        self.assertEqual(self.title(self.ux(), snap, 40),
                         [f"ux-designer-01 · snapshot · {age}", "@ develop-qzapp",
                          "ux-designer · interweave (jobs not read)"])
        self.assertEqual(self.title(self.ux(), snap, 32),
                         [f"snapshot · {age}", "ux-designer-01 @ develop-qzapp", "ux-design… · in… (jobs not read)"])
        long_age = status(snapshot=True, oldest="2026-10-09T10:55:00Z")
        for width in range(20, 201):
            rows = self.title(self.ux(), long_age, width)
            drawn = "\n".join(rows)
            self.assertIn("ux-designer-01", drawn, width)
            self.assertIn("@ develop-qzapp", drawn, width)
            self.assertIn("(jobs not read)", drawn, width)
            self.assertNotIn("ux-designer-01…", drawn, width)
            if width >= 21:
                self.assertIn("10 min ago", rows[0], width)
            self.assertTrue(all(vr.cells(r) <= width for r in rows), width)

    def test_a2_4_live_paused_and_a_long_login_on_fixtures(self):
        long = "accountant-ee-blueteam-ou"
        three = "2026-10-09T11:02:00Z"
        rows = self.title(self.ux(long), status(snapshot=True, oldest=three), 40)
        self.assertEqual(rows[:2], ["snapshot · 3 min ago", long])
        self.assertTrue(rows[2].startswith("@ develop-qzapp"), rows)
        rows = self.title(self.ux(long), status(focused=False, oldest=three), 40)
        self.assertEqual(rows[:2], ["PAUSED · 3 min ago", long])
        rows = self.title(self.ux(), status(from_cache=True, oldest=three), 40)
        self.assertEqual(rows[0], "ux-designer-01 · live · cached 3 min ago")
        self.assertEqual(vr.cells(rows[0]), 40)
        rows = self.title(self.ux(long), status(snapshot=True, oldest=three), 20)
        self.assertEqual(rows[:2], ["snapshot · 3 min ago", "accountant-ee-bl…-ou"], "cut in its middle")
        self.assertIn("(jobs not read)", rows, "the reason whole, on a line of its own")

    def test_the_short_form_of_the_status_words(self):
        three = "2026-10-09T11:02:00Z"
        for kw, long, short in ((dict(), "live · oldest value 3 min ago", "live · 3 min ago"),
                                (dict(snapshot=True), "snapshot · oldest value 3 min ago", "snapshot · 3 min ago"),
                                (dict(focused=False), "PAUSED · oldest value 3 min ago", "PAUSED · 3 min ago"),
                                (dict(from_cache=True), "live · from cache, 3 min ago", "live · cached 3 min ago"),
                                (dict(snapshot=True, from_cache=True), "snapshot · from cache, 3 min ago",
                                 "snapshot · cached 3 min ago"),
                                (dict(focused=False, from_cache=True), "PAUSED · from cache, 3 min ago",
                                 "PAUSED · cached 3 min ago"),
                                (dict(oldest=None), "live · nothing read yet", "live · nothing read yet")):
            st = status(**{"oldest": three, **kw})
            self.assertEqual(vr.status_words(st, " · ", False), long)
            self.assertEqual(vr.status_words(st, " · ", True), short)

    def test_a_login_is_cut_only_in_its_middle_keeping_its_end(self):
        self.assertEqual(vr.cut_name("accountant-ee-blueteam-ou", 20), "accountant-ee-bl…-ou")
        self.assertEqual(vr.cut_name("rust-ui-dev-01", 9), "rust-…-01")
        self.assertEqual(vr.cut_name("rust-ui-dev-01", 14), "rust-ui-dev-01")

    def test_line_1_gives_up_the_hint_the_tail_the_long_words_then_the_host(self):
        a = vr.Agent("a-very-long-login-name-01", "develop-qzapp", "agent", dict(FULL))
        paused = status(focused=False, fetching=("jobs",))
        row = lambda st, w: texts(vr.agent_lines(a, vr.Samples(), st, 0, w, None)[0])[0]
        self.assertEqual(row(paused, 95), "PAUSED · oldest value 4 min ago · a-very-long-login-name-01 @ develop-qzapp"
                                          " · reading jobs", "the hint goes first, before the reading tail")
        self.assertEqual(row(paused, 80), "PAUSED · oldest value 4 min ago · a-very-long-login-name-01 @ develop-qzapp",
                         "then the reading tail")
        self.assertEqual(row(paused, 70), "PAUSED · 4 min ago · a-very-long-login-name-01 @ develop-qzapp",
                         "then the long status words")
        self.assertEqual(row(paused, 50), "PAUSED · 4 min ago · a-very-long-login-name-01", "then the host")
        self.assertEqual(row(paused, 40), "PAUSED · 4 min ago", "then the login")
        self.assertEqual(row(status(snapshot=True), 60), "a-very-long-login-name-01 · snapshot · 4 min ago")
        self.assertEqual(row(status(snapshot=True), 15), "snapshot · 4 m…", "narrower than the words: cut last")


class LineFit(unittest.TestCase):
    """A line wider than the width ends in `…`, the painter's and a
    snapshot's alike."""

    def test_a_long_line_ends_in_the_mark_at_the_width(self):
        line = vr.fit_line([("develop-qzapp: memory not read: op:host: fabric-ctl host: refused", vr.FAILED)], 40)
        self.assertEqual(vr.line_text(line), "develop-qzapp: memory not read: op:host…")
        self.assertEqual(vr.cells(vr.line_text(line)), 40)

    def test_a_styled_line_keeps_its_styles_and_the_mark_takes_the_cut_ones(self):
        line = [("> ", vr.SELECTED), ("agent ", vr.BOLD), ("a long title that does not fit", vr.WARN)]
        cut = vr.fit_line(line, 20)
        self.assertEqual(vr.line_text(cut), "> agent a long titl…")
        self.assertEqual([s for _, s in cut], [vr.SELECTED, vr.BOLD, vr.WARN, vr.WARN])
        self.assertEqual(vr.fit_line(line, 100), line, "a line that fits is drawn as it is")

    def test_padding_past_the_width_is_no_cut(self):
        self.assertEqual(vr.line_text(vr.fit_line([("abc", vr.NORMAL), ("     ", vr.NORMAL)], 5)), "abc  ")

    def test_wide_characters_and_control_characters(self):
        cut = vr.fit_line([("漢字漢字", vr.NORMAL), ("x", vr.NORMAL)], 6)
        self.assertEqual(vr.line_text(cut), "漢字…")
        self.assertEqual(vr.line_text(vr.fit_line([("a\rb", vr.NORMAL)], 10)), "a" + vr.CONTROL + "b")

    def test_every_board_and_agent_line_fits_and_every_cut_is_marked(self):
        agents = [non_operator("a"), fleet()[0]]
        with recorded_fits() as seen:
            for width in (40, 80):
                for line in vr.board_lines(agents, {"develop-qzapp": HOST}, status(), 0, width, 40):
                    self.assertLessEqual(vr.cells(vr.line_text(line)), width)
        assert_cuts_marked(self, seen)
        host = texts([vr.fit_line(vr.host_line("develop-qzapp", HOST), 40)])[0]
        self.assertTrue(host.endswith("…"), host)


class Help(unittest.TestCase):
    def test_help_lists_each_key_on_its_line_and_says_how_to_close(self):
        rows = texts(vr.help_lines("board", vr.board_help(True, False), 80, None))
        self.assertEqual(rows[0], "Keys · board")
        self.assertTrue(any(r.startswith("  Enter") and "open the selected agent" in r for r in rows))
        self.assertTrue(any(r.startswith("  ?") for r in rows))
        self.assertEqual(rows[-1], "any key closes this list")
        self.assertEqual(len(texts(vr.help_lines("board", vr.board_help(True, False), 80, 10))), 10)

    def test_a_list_the_pane_cuts_says_how_many_keys_are_hidden(self):
        keys = vr.board_help(True, False)
        whole = texts(vr.help_lines("board", keys, 80, None))
        rows = texts(vr.help_lines("board", keys, 80, 12))
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[-1], "any key closes this list")
        shown = [r for r in rows[2:-2] if not r.startswith("…")]
        self.assertEqual(rows[-2], f"… {len(keys) - len(shown)} more keys: the pane is too short to list them")
        self.assertEqual(shown, whole[2:2 + len(shown)])
        self.assertFalse(any(r.startswith("…") for r in texts(vr.help_lines("board", keys, 80, len(whole)))))

    def test_ascii_mode_draws_no_dot_or_rule_in_any_title_or_status_line(self):
        import report_render as rr
        drawn = [[vr.status_line("Fleet", status(fetching=("jobs",)), 100, True)],
                 [vr.status_line("Fleet", status(focused=False), 100, True)],
                 [vr.status_line("Fleet", status(snapshot=True, focused=None), 100, True)],
                 vr.help_lines("board", vr.board_help(True, False), 80, None, True),
                 vr.hosts_lines([vr.Agent("a", "h", "agent", {"host": host_rec()})], ["h"], {"h": host_rec()},
                                status(), 100, True),
                 vr.board_lines(fleet(), {"develop-qzapp": HOST}, status(), 0, 140, 40, ascii_only=True),
                 vr.agent_lines(fleet()[0], vr.Samples(), status(), 0, 100, None, ascii_only=True)[0],
                 rr.compare_lines(fleet(), 0, status(), 0, 100, None, True)[0],
                 rr.plan_lines(None, status(), 0, 100, None, True)[0],
                 rr.prs_lines(fleet(), None, status(), 0, 100, None, ascii_only=True)[0],
                 rr.job_lines("a", "h", "j40", JOBS, CLOSED, status(), 100, True),
                 rr.pr_detail_lines("r", 1, status(), 100, True)]
        for lines in drawn:
            for row in texts(lines):
                self.assertFalse(set(row) & set("·─"), row)
        self.assertEqual(texts(drawn[3])[0], "Keys | board")
        self.assertTrue(texts(drawn[4])[0].startswith("Hosts | 1 host | live | "))

    def test_every_footer_has_four_keys_and_the_help_key_and_fits_80(self):
        import report_render as rr
        for keys in map(vr.whole, (vr.BOARD_KEYS, vr.AGENT_KEYS, vr.OVERLAY_KEYS, vr.TAB_KEYS, rr.COMPARE_KEYS,
                                   rr.PLAN_KEYS, rr.PRS_IN_TAB_KEYS)):
            self.assertTrue(keys.endswith("  " + vr.HELP_KEY), keys)
            self.assertIn(len(keys.split("  ")), (4, 5), f"at most four keys and help: {keys}")
            self.assertLessEqual(vr.cells(keys), 80)
        self.assertIn("prefix+a harness", vr.whole(vr.TAB_KEYS), "the only way out of the pane stays in sight")


DISKS = [{"mount": "/", "size_gb": 80, "avail_gb": 41, "use_pct": 49},
         {"mount": "/home", "size_gb": 40, "avail_gb": 3, "use_pct": 92}]
LEASES = [{"name": "cpu.1", "holder": "rust-ui-dev-01", "pid": 7, "since": "2026-10-09T10:43:00Z", "label": "j369"},
          {"name": "cargo", "holder": "x", "pid": 8, "since": "2026-10-09T10:00:00Z", "label": None}]
TOP = [{"user": "rust-ui-dev-01", "pid": 1, "rss_mb": 2150, "comm": "cargo"},
       {"user": "web-dev-01", "pid": 2, "rss_mb": 512, "comm": "node"}]


def host_rec(**more):
    machine = {**HOST["data"]["machine"], "disk": DISKS, "leases": LEASES, "top_rss": TOP, **more}
    return ok("op:host", HOST["at"], {"machine": machine})


class Hosts(unittest.TestCase):
    """Spec B's blocks, as `snapshot hosts` prints them."""

    def rows(self, agents, hosts, width=120, order=("develop-qzapp", "fabric-h2"), **kw):
        return texts(vr.hosts_lines(agents, list(order), hosts, status(snapshot=True), width, **kw))

    def test_one_block_a_host_in_the_registrys_order_with_the_five_groups(self):
        agents = [vr.Agent("architect-cto-01", "develop-qzapp", "agent", dict(FULL, host=host_rec())),
                  vr.Agent("op", "fabric-h2", "agent", {})]
        rows = self.rows(agents, {"develop-qzapp": host_rec(), "fabric-h2": None})
        self.assertTrue(rows[0].startswith("Hosts · 2 hosts · snapshot"), rows[0])
        heads = [r for r in rows if r.startswith("── ")]
        self.assertEqual([h.split()[1] for h in heads], ["develop-qzapp", "fabric-h2"])
        self.assertTrue(heads[0].startswith("── develop-qzapp · 1 agent ──"))
        self.assertEqual(vr.cells(heads[0]), 120)
        block = rows[rows.index(heads[0]) + 1: rows.index(heads[1])]
        self.assertEqual([r.split()[0] for r in block if r and not r.startswith(" ")],
                         ["Memory", "CPU", "Disk", "Agents", "Largest"])
        self.assertIn("Memory   19.5 of 31.2 GB used · swap 2.0 GB · pressure some 0.4% full 0.0%", rows)
        self.assertIn("CPU      load 1.2 1.0 0.9 over 8 CPUs · slots 1 of - held", rows)
        self.assertIn("           slot 1  rust-ui-dev-01  j369  since 10:43Z (22 min)", rows)
        self.assertIn("         /home  3 of 40 GB free · 92 % WARN", rows)
        self.assertIn("Disk     /      41 of 80 GB free · 49 %", rows)
        self.assertIn("Largest  rust-ui-dev-01 cargo 2.1 GB · web-dev-01 node 512 MB", rows)
        self.assertIn("Agents   1 idle · needs you … · RSS 519M · CPU 2% · tok 7d 43.6M", rows,
                      "attention not told yet: unknown, never 0")
        self.assertIn("Memory   …", rows, "a block not read yet says so per group")

    def test_a_full_disk_is_warn_in_words_and_style(self):
        lines = vr.hosts_lines([vr.Agent("a", "h", "agent", {"host": host_rec()})], ["h"], {"h": host_rec()},
                               status(), 120)
        warn = next(line for line in lines if "/home" in vr.line_text(line))
        self.assertEqual(warn[-1], (" WARN", vr.WARN))

    def test_a_non_operator_gets_one_not_read_line_a_block_and_the_banner(self):
        agents = [non_operator("a"), vr.Agent("b", "fabric-h2", "agent", refused("host", "jobs"))]
        hosts = {"develop-qzapp": agents[0].sections["host"], "fabric-h2": agents[1].sections["host"]}
        rows = self.rows(agents, hosts, width=80)
        self.assertTrue(rows[1].startswith("not read: "))
        self.assertEqual(rows.count("Memory, CPU, disk, largest: not read (see top)"), 2)
        self.assertFalse(any(r.startswith(("Memory ", "CPU ", "Disk ", "Largest ")) for r in rows))
        self.assertEqual(" ".join(rows).count("is not a host operator"), 1)

    def test_a_failed_host_without_a_shared_cause_says_why_and_ascii_draws_dashes(self):
        a = vr.Agent("a", "h", "agent", {"host": bad("op:host", "agentd: timeout")})
        rows = self.rows([a], {"h": a.sections["host"]}, order=["h"], ascii_only=True)
        self.assertTrue(rows[1].startswith("-- h | 1 agent --"), rows[1])
        self.assertIn("Memory, CPU, disk, largest: not read: agentd: timeout", rows)

    def test_no_command_line_and_hostile_names_are_cleaned(self):
        rec = host_rec(top_rss=[{"user": "x", "rss_mb": 10, "comm": "evil\x1b[2J", "args": "--secret"}])
        rows = self.rows([vr.Agent("a", "h", "agent", {"host": rec})], {"h": rec}, order=["h"])
        largest = next(r for r in rows if r.startswith("Largest"))
        self.assertNotIn("--secret", largest)
        self.assertNotIn("\x1b", largest)

    def test_a_narrow_memory_line_wraps_at_the_dots(self):
        rows = self.rows([vr.Agent("a", "h", "agent", {"host": host_rec()})], {"h": host_rec()}, width=50, order=["h"])
        i = next(i for i, r in enumerate(rows) if r.startswith("Memory"))
        self.assertTrue(rows[i + 1].startswith(" " * vr.HOST_LABEL_W), rows[i + 1])
        self.assertTrue(all(vr.cells(r) <= 50 for r in rows))


# Spec C.1b (j329): one branch, a dirty reply with `changed` 3, at each width.
C1B_BRANCH = "develop-qzapp/ux-designer-01/feat/j329-fleet-deck-87-confirm-or-change"
C1B_LINES = {
    120: f"        branch {C1B_BRANCH} · worktree dirty 3 changed",
    80: "        branch …/j329-fleet-deck-87-confirm-or-change · worktree dirty 3 changed",
    58: "        branch …nfirm-or-change · worktree dirty 3 changed",
    57: "        branch …/j329-fleet-deck-87-confirm-or-change · …",
    40: "        branch …87-confirm-or-change · …",
    35: "        branch …nfirm-or-change · …",
    34: "        branch …-confirm-or-change",
    24: "        branch …r-change",
}


class JobSelection(unittest.TestCase):
    """C1: the job rows a person selects among, and the `>` on the one
    selected."""

    def test_the_layout_names_each_job_row_in_drawn_order(self):
        layout = vr.agent_layout(fleet()[0], vr.Samples(), status(), 100, 40)
        body = texts(layout.body)
        # Working (j34 blocked, j40 active, j42 queued), then closed (j39, j38).
        self.assertEqual([job for _, job in layout.jobs], ["j34", "j40", "j42", "j39", "j38"])
        for at, job in layout.jobs:
            self.assertTrue(body[at].startswith(f"  {job} "), (at, body[at]))
        self.assertEqual(layout.room, 40 - len(layout.top) - 1)

    def test_the_selected_row_is_marked_and_moves_no_column(self):
        layout = vr.agent_layout(fleet()[0], vr.Samples(), status(), 100, None)
        at = layout.jobs[1][0]
        plain, _ = vr.layout_lines(layout, 0, None, vr.AGENT_KEYS, 100, None)
        marked, _ = vr.layout_lines(layout, 0, at, vr.AGENT_JOB_KEYS, 100, None)
        row = len(layout.top) + at
        self.assertEqual(vr.line_text(marked[row]), ">" + vr.line_text(plain[row])[1:])
        self.assertEqual({style for _, style in marked[row]}, {vr.SELECTED})
        self.assertEqual(sum(vr.line_text(line).startswith("> ") for line in marked), 1)
        self.assertEqual(texts(marked)[-1], vr.whole(vr.AGENT_JOB_KEYS))

    def test_no_jobs_read_no_rows(self):
        a = vr.Agent("a", "h", "agent", {"jobs": None, "closed_jobs": None})
        self.assertEqual(vr.agent_layout(a, vr.Samples(), status(), 80, 20).jobs, [])

    def test_working_and_delivered_rows_have_a_dim_second_line_closed_rows_none(self):
        layout = vr.agent_layout(fleet()[0], vr.Samples(), status(), 100, None)
        body = texts(layout.body)
        for at, job in layout.jobs:
            closed = job in ("j39", "j38")
            nxt = body[at + 1]
            self.assertEqual(nxt.startswith("        branch "), not closed, (job, nxt))
            if not closed:
                # The fixture's jobs op predates the fields: nothing known.
                self.assertEqual(nxt, "        branch - · worktree -")
                self.assertEqual({s for _, s in layout.body[at + 1]}, {vr.DIM})

    def test_the_second_line_takes_the_worktree_read(self):
        data = JOBS["data"]
        jobs = [dict(j, branch="feat/x", worktree="/w") for j in data["jobs"]["jobs"]]
        a = vr.Agent("a", "h", "agent", {"jobs": ok("op:jobs", JOBS["at"], {"jobs": {"status": "ok", "jobs": jobs}})})
        reads = {"j34": vr.WorktreeRead({"status": "ok", "state": "dirty", "changed": 3}),
                 "j40": vr.WorktreeRead({"status": "failed", "error": "x"})}
        body = texts(vr.agent_layout(a, vr.Samples(), status(), 100, None, worktrees=reads).body)
        self.assertIn("        branch feat/x · worktree dirty 3 changed", body)
        self.assertIn("        branch feat/x · worktree ?", body)
        self.assertIn("        branch feat/x · worktree …", body, "j42: asked, not answered")

    def test_the_worktree_term_never_reads_clean_for_what_was_not_read(self):
        job = {"id": "j1", "worktree": "/w"}
        cases = ((None, vr.UNREAD), (vr.WorktreeRead(why="no answer within 30 s"), "?"),
                 (vr.WorktreeRead({"status": "refused", "reason": "r"}), "?"),
                 (vr.WorktreeRead({"status": "ok", "state": "odd"}), "?"),
                 (vr.WorktreeRead({"status": "ok", "state": "clean", "changed": 0}), "clean"),
                 (vr.WorktreeRead({"status": "ok", "state": "missing"}), "missing"),
                 (vr.WorktreeRead({"status": "ok", "state": "dirty", "changed": True}), "dirty"))
        for read, term in cases:
            self.assertEqual(vr.worktree_term(job, read), term, read)
        for changed in (0, -1, "3", True, None):
            read = vr.WorktreeRead({"status": "ok", "state": "dirty", "changed": changed})
            self.assertEqual(vr.worktree_term(job, read), "dirty", changed)
        self.assertEqual(vr.worktree_term(job, vr.WorktreeRead({"status": "ok", "state": "dirty"})), "dirty")
        for worktree in (None, "", 3):
            self.assertEqual(vr.worktree_term({"worktree": worktree}, vr.WorktreeRead({"status": "ok", "state": "clean"})),
                             vr.NONE, "never asked: unknown")
        self.assertEqual(vr.worktree_term({}, None), vr.NONE)

    def test_narrow_the_branch_is_cut_then_the_worktree_goes_and_the_line_ends_cut(self):
        job = {"id": "j1", "branch": "develop-qzapp/ux-designer-01/for/rust-ui-dev-01/fleet-deck-ux", "worktree": "/w"}
        read = vr.WorktreeRead({"status": "ok", "state": "clean", "changed": 0})
        seen = []
        for width in range(120, 19, -1):
            line = vr.line_text(vr.fit_line(vr.job_more_line(job, read, width), width))
            self.assertLessEqual(vr.cells(line), width)
            self.assertNotIn(" PR ", f" {line} ")
            ends = line.endswith(" · …")
            terms = ("branch", "worktree") if " worktree " in line else ("branch", "…") if ends else ("branch",)
            seen.append(terms)
        order = [t for i, t in enumerate(seen) if i == 0 or t != seen[i - 1]]
        self.assertEqual(order, [("branch", "worktree"), ("branch", "…"), ("branch",)])

    def test_a_job_id_that_is_no_job_id_reads_failed_and_never_crashes(self):
        bad = (["x"], {"a": 1}, None, "-x", "j1 ", "", 7)
        jobs = [{"id": i, "state": "active", "title": "t", "updated": None, "branch": "b", "worktree": "/w"}
                for i in bad] + [{"state": "active", "title": "t", "updated": None, "branch": "b", "worktree": "/w"}]
        a = vr.Agent("a", "h", "agent", {"jobs": ok("op:jobs", JOBS["at"], {"jobs": {"status": "ok", "jobs": jobs}})})
        # Even a read filed under such an id is never drawn for it.
        reads = {"-x": vr.WorktreeRead({"status": "ok", "state": "clean"}),
                 "j1 ": vr.WorktreeRead({"status": "ok", "state": "clean"})}
        body = texts(vr.agent_layout(a, vr.Samples(), status(), 100, None, worktrees=reads).body)
        seconds = [r for r in body if r.startswith("        branch ")]
        # Its worktree is on record and never read: `?`, as job detail's
        # `not read`, never `-` (none on record).
        self.assertEqual(seconds, ["        branch b · worktree ?"] * len(jobs))
        for j in jobs:
            self.assertIsNone(vr.job_id(j))
            self.assertFalse(vr.worktree_asked(j))
            self.assertEqual(vr.worktree_term(j, None), vr.NOT_READ)
        self.assertEqual(vr.job_id({"id": "j403"}), "j403")

    def test_a_reading_with_a_state_counts_toward_the_oldest_value(self):
        st = status(oldest="2026-12-07T12:00:00Z")
        clean = {"status": "ok", "state": "clean"}
        old = vr.WorktreeRead(clean, at="2026-12-07T11:58:30Z")
        self.assertEqual(vr.with_readings(st, [old]).oldest, "2026-12-07T11:58:30Z", "90 s older than the sections")
        self.assertIs(vr.with_readings(st, [vr.WorktreeRead(clean, at="2026-12-07T12:00:05Z")]), st)
        for shows_none in (None, vr.WorktreeRead(why="no answer within 30 s", at="2026-12-07T11:00:00Z"),
                           vr.WorktreeRead({"status": "ok", "state": "odd"}, at="2026-12-07T11:00:00Z"),
                           vr.WorktreeRead(clean)):
            self.assertIs(vr.with_readings(st, [shows_none]), st, shows_none)
        self.assertEqual(vr.with_readings(status(oldest=None), [old]).oldest, "2026-12-07T11:58:30Z")

    def test_c1b_the_second_line_at_each_width_keeps_the_branchs_end(self):
        job = {"id": "j1", "branch": C1B_BRANCH, "worktree": "/w"}
        read = vr.WorktreeRead({"status": "ok", "state": "dirty", "changed": 3})
        for width, want in C1B_LINES.items():
            with self.subTest(width=width):
                line = vr.line_text(vr.fit_line(vr.job_more_line(job, read, width), width))
                self.assertEqual(line, want)
                self.assertLessEqual(vr.cells(line), width)
                self.assertNotIn("PR", line)
                if width < 120:
                    self.assertNotIn("develop-qzapp/ux", line, "a cut never keeps the start")

    def test_the_branch_cut_counts_cells_not_characters(self):
        # A wide character at the cut is left out whole, never half drawn.
        job = {"id": "j1", "branch": "a" * 30 + "界" + "b" * 14, "worktree": "/w"}
        line = vr.line_text(vr.job_more_line(job, None, 15 + 16 + len(" · worktree …")))
        self.assertEqual(line, "        branch …" + "b" * 14 + " · worktree …")
        line = vr.line_text(vr.job_more_line(job, None, 15 + 17 + len(" · worktree …")))
        self.assertEqual(line, "        branch …界" + "b" * 14 + " · worktree …")

    def test_the_branch_is_never_dropped_and_never_cut_from_its_end(self):
        job = {"id": "j1", "branch": C1B_BRANCH, "worktree": "/w"}
        for width in range(24, 121):
            line = vr.line_text(vr.fit_line(vr.job_more_line(job, None, width), width))
            self.assertTrue(line.startswith("        branch …") or width >= 15 + len(C1B_BRANCH), (width, line))
            self.assertIn("change", line, (width, line))

    def test_the_job_footers_keep_four_keys_and_help(self):
        for keys in map(vr.whole, (vr.AGENT_JOB_KEYS, vr.OVERLAY_JOB_KEYS, vr.TAB_JOB_KEYS, vr.JOB_KEYS,
                                   vr.JOB_TAB_KEYS)):
            self.assertTrue(keys.endswith(vr.HELP_KEY), keys)
            self.assertLessEqual(len(keys.removesuffix(vr.HELP_KEY).split("  ")) - 1, 4, keys)
        for keys in map(vr.whole, (vr.AGENT_JOB_KEYS, vr.OVERLAY_JOB_KEYS, vr.TAB_JOB_KEYS)):
            self.assertTrue(keys.startswith("↑↓ job  Enter open  "), keys)
        self.assertIn("prefix+a harness", vr.whole(vr.TAB_JOB_KEYS))
        self.assertIn("prefix+a harness", vr.whole(vr.JOB_TAB_KEYS))


class Footers(unittest.TestCase):
    """Section 8, "Every footer": one line, keys given up whole in the stated
    order, `? keys` (and in the tab `prefix+a`) never."""

    def all_footers(self):
        import report_render as rr
        named = {n: getattr(m, n) for m in (vr, rr) for n in dir(m) if n.endswith("_KEYS")}
        named["job_shell(a)"] = vr.job_shell_keys("prefix+shift+t", False)
        named["job_shell(c)"] = vr.job_shell_keys("prefix+shift+t", True)
        return named

    def test_the_stated_checks(self):
        at = vr.footer_text
        ab, c = vr.job_shell_keys("prefix+t", False), vr.job_shell_keys("prefix+t", True)
        self.assertEqual(at(ab, 40), "↑↓ scroll  prefix+t shell  ? keys")
        self.assertEqual(at(ab, 32), "prefix+t shell  ? keys")
        self.assertEqual(at(ab, 20), "? keys")
        self.assertEqual(at(c, 40), "prefix+a harness  prefix+t shell  ? keys")
        self.assertEqual(at(c, 30), "prefix+a harness  ? keys")
        self.assertEqual(at(c, 20), "prefix+a  ? keys")
        self.assertEqual(at(vr.TAB_KEYS, 40), "↑↓ scroll  prefix+a harness  ? keys")
        self.assertEqual(at(vr.TAB_JOB_KEYS, 40), "↑↓ job  prefix+a harness  ? keys")
        self.assertEqual(at(vr.BOARD_KEYS, 20), "↑↓ select  ? keys")
        self.assertEqual(at(vr.BOARD_KEYS, 100), vr.whole(vr.BOARD_KEYS))

    def test_an_operators_key_that_is_a_word_of_another_footer_key(self):
        keys = vr.job_shell_keys("Esc", False)
        self.assertEqual(vr.footer_text(keys, 30), "↑↓ scroll  Esc shell  ? keys")

    def test_41_columns_ends_in_the_help_key_not_an_ellipsis(self):
        out = vr.footer_text(vr.job_shell_keys("prefix+t", False), 41)
        self.assertTrue(out.endswith(vr.HELP_KEY) and "…" not in out, out)

    def test_every_footer_at_every_width(self):
        for name, keys in self.all_footers().items():
            labels = {k.label for k in keys} | {k.short for k in keys if k.short}
            kept_min = vr.cells("  ".join(k.short or k.label for k in keys if k.keep))
            for width in range(6, 121):
                with self.subTest(footer=name, width=width):
                    out = vr.footer_text(keys, width)
                    self.assertNotIn("\n", out)
                    self.assertLessEqual(vr.cells(out), width)
                    if width >= kept_min:
                        self.assertTrue(out.endswith(vr.HELP_KEY), out)
                        self.assertNotIn("…", out)
                        self.assertTrue(set(out.split("  ")) <= labels, out)

    # Each footer's keys in the order a narrowing pane gives them up, written
    # out from section 8 (stated orders) or from the right (none stated),
    # never derived from make_footer: a swapped `drop` fails here (#93 r1 F2).
    GIVEN_UP = {
        "BOARD_KEYS": ["q close", "n/N needs you", "Enter agent", "↑↓ select"],
        "AGENT_KEYS": ["q close", "Esc back", "r refetch", "↑↓ scroll"],
        "OVERLAY_KEYS": ["q close", "r refetch", "↑↓ scroll"],
        "TAB_KEYS": ["r refetch", "↑↓ scroll"],
        "AGENT_JOB_KEYS": ["q close", "Esc back", "Enter open", "↑↓ job"],
        "OVERLAY_JOB_KEYS": ["q close", "Enter open", "↑↓ job"],
        "TAB_JOB_KEYS": ["Enter open", "↑↓ job"],
        "JOB_KEYS": ["q close", "Esc back", "r refetch", "↑↓ scroll"],
        "JOB_TAB_KEYS": ["Esc back", "↑↓ scroll"],
        "PLAN_KEYS": ["q close", "r refetch", "b board", "↑↓ scroll"],
        "PRS_KEYS": ["q close", "r refetch", "↑↓ scroll"],
        "PRS_IN_TAB_KEYS": ["q close", "Esc back", "r refetch", "↑↓ scroll"],
        "COMPARE_KEYS": ["q close", "b board", "↑↓ scroll", "←→ metric"],
        "job_shell(a)": ["q close", "Esc back", "↑↓ scroll", "prefix+shift+t shell"],
        "job_shell(c)": ["Esc back", "↑↓ scroll", "prefix+shift+t shell"],
    }

    def test_each_footer_gives_keys_up_in_its_order(self):
        footers = self.all_footers()
        self.assertEqual(set(footers), set(self.GIVEN_UP), "a footer without its order written here")
        for name, keys in footers.items():
            with self.subTest(footer=name):
                lost, shown = [], vr.whole(keys).split("  ")
                for width in range(vr.cells(vr.whole(keys)), 0, -1):
                    now = vr.footer_text(keys, width).split("  ")
                    if not set(now) <= set(shown):
                        break       # kept keys shortened or cut: past the order
                    lost += [label for label in shown if label not in now]
                    shown = now
                self.assertEqual(lost, self.GIVEN_UP[name])

    def test_a_drawn_board_and_agent_view_end_in_the_help_key(self):
        rows = texts(vr.board_lines(fleet(), {}, status(), 0, 30, 20))
        self.assertEqual(rows[-1], "↑↓ select  Enter agent  ? keys")
        rows = texts(vr.agent_lines(fleet()[0], vr.Samples(), status(), 0, 30, 20)[0])
        self.assertTrue(rows[-1].endswith(vr.HELP_KEY) and vr.cells(rows[-1]) <= 30, rows[-1])


if __name__ == "__main__":
    unittest.main()
