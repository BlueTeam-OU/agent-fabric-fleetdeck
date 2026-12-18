"""report_render: the compare view, the plan view and the PRs popup on
fixture records.

The record shapes are fleet.py's on python-dev-03's
feat/fleet-deck-data (3b386162), read live on develop-qzapp on
2026-10-09: plans as one fleet-wide record, the PR rows with fabric-pr
gate's fields, prs_unplaced as a record, done_total beside closed_total,
and `stale` records carrying their last good data.
"""

import datetime
import unittest

import report_render as rr
import view_render as vr
from test_view_render import CAUSE, CLOSED, JOBS, NOW, REFUSED, REMEDY, TOKENS, TRANSPORT, bad, ok


def status(**kw):
    return vr.Status(**{"focused": True, "fetching": (), "now": NOW, "oldest": "2026-10-09T11:00:19Z",
                        "from_cache": False, **kw})


def proc(rss, cpu=1.0, swap=0, status="ok"):
    rec = ok("proc-local", "2026-10-09T11:00:19Z", {"rss_kb": rss, "cpu_pct": cpu, "swap_kb": swap, "procs": 3})
    if status == "stale":
        rec = dict(rec, status="stale", age_s=600, why="timeout after 20 s")
    return rec


def text(lines):
    return [vr.line_text(l) for l in lines]


def style_of(lines, needle):
    for line in lines:
        for t, s in line:
            if needle in t:
                return s
    raise AssertionError(f"{needle!r} not drawn")


class Compare(unittest.TestCase):
    def agents(self):
        return [vr.Agent("small", "h", "agent", {"proc": proc(100_000)}),
                vr.Agent("big", "h", "agent", {"proc": proc(4_000_000)}),
                vr.Agent("down", "h", "agent", {"proc": bad("proc-local", "fleet_proc on h: timeout")}),
                vr.Agent("new", "h", "agent", {"proc": None})]

    def test_one_bar_per_agent_largest_first_scaled_to_the_largest(self):
        lines, _ = rr.compare_lines(self.agents(), 0, status(), 0, 80, 14)
        rows = text(lines)
        self.assertIn("operational, not a score", rows[1])
        order = [r.split()[0] for r in rows[2:6]]
        self.assertEqual(order, ["big", "small", "down", "new"])
        big = rows[2].count(rr.BAR)
        small = rows[3].count(rr.BAR)
        self.assertGreater(big, 40)
        self.assertGreaterEqual(small, 1)    # a non-zero value always has a bar
        self.assertLess(small, big)

    def test_an_unread_or_failed_value_has_no_bar_and_says_which(self):
        lines, _ = rr.compare_lines(self.agents(), 0, status(), 0, 80, 14)
        rows = text(lines)
        self.assertNotIn(rr.BAR, rows[4])
        self.assertIn(vr.NOT_READ, rows[4])
        self.assertIn(vr.UNREAD, rows[5])
        self.assertTrue(any("resources not read for 1 agent on h: fleet_proc on h: timeout" in r for r in rows), rows)

    def test_a_stale_value_is_drawn_marked_and_its_why_said(self):
        agents = [vr.Agent("a", "h", "agent", {"proc": proc(2_000_000, status="stale")})]
        lines, _ = rr.compare_lines(agents, 0, status(), 0, 80, 10)
        self.assertEqual(style_of(lines, vr.size_kb(2_000_000)), vr.WARN)
        self.assertTrue(any("stale" in r and "timeout after 20 s" in r for r in text(lines)))

    def test_a_failed_and_a_stale_agent_of_one_section_are_both_said(self):
        agents = [vr.Agent("a", "h", "agent", {"proc": bad("proc-local", "down")}),
                  vr.Agent("b", "h", "agent", {"proc": proc(5000, status="stale")})]
        rows = text(rr.compare_lines(agents, 0, status(), 0, 100, 12)[0])
        self.assertTrue(any(r.startswith("? resources not read for 1 agent on h: down") for r in rows), rows)
        self.assertTrue(any(r.startswith("~ resources stale for b") for r in rows))
        self.assertTrue(any(r.startswith("b ") and "5M~" in r for r in rows))

    def test_each_cause_has_its_own_line_and_count_as_on_the_board(self):
        # Spec 10 (revised: #73 review): compare splits and counts as the
        # board's footer does; the same words from two hosts are two causes.
        sudo = "closed_jobs: hostexec: fabric-jobs on d as {}: sudo: a password is required"
        key = "hostexec: fleet_proc on f2: Host key verification failed."
        agents = [vr.Agent(f"d{i}", "d", "agent", {"proc": bad("hostexec", sudo.format(f"d{i}"))}) for i in range(3)]
        agents += [vr.Agent(f"f{i}", "f2", "agent", {"proc": bad("hostexec", key)}) for i in range(2)]
        agents += [vr.Agent("e", "e", "agent", {"proc": bad("hostexec", sudo.replace(" on d ", " on e ").format("e"))})]
        rows = text(rr.compare_lines(agents, 0, status(), 0, 120, None)[0])
        whys = [r for r in rows if r.startswith("? ")]
        self.assertEqual(whys, ["? resources not read for 3 agents on d: sudo: a password is required",
                                "? resources not read for 2 agents on f2: Host key verification failed.",
                                "? resources not read for 1 agent on e: sudo: a password is required"])

    def test_every_metric_reads_its_section(self):
        recs = {"proc": proc(2048, cpu=12.5, swap=4096), "tokens": TOKENS, "jobs": JOBS,
                "closed_jobs": ok("hostexec", "2026-10-09T11:00:40Z", dict(CLOSED["data"], done_total=17))}
        a = vr.Agent("a", "h", "agent", recs)
        shown = {m.key: rr.metric_value(a, m)[1] for m in rr.METRICS}
        self.assertEqual(shown["rss"], "2M")
        self.assertEqual(shown["cpu"], "12.5%")
        self.assertEqual(shown["swap"], "4M")
        self.assertEqual(shown["done"], "17")
        self.assertEqual(shown["working"], "3")
        self.assertEqual(shown["delivered"], "0")
        self.assertNotEqual(shown["tokens"], vr.NOT_READ)

    def test_jobs_done_never_counts_dropped_or_guesses_from_a_partial_list(self):
        whole = ok("hostexec", "t", {"closed_total": 2, "closed": [{"state": "done"}, {"state": "dropped"}]})
        self.assertEqual(rr.metric_value(vr.Agent("a", "h", "agent", {"closed_jobs": whole}), rr.METRICS[4])[1], "1")
        lines, _ = rr.compare_lines([vr.Agent("a", "h", "agent", {"closed_jobs": CLOSED})], 4, status(), 0, 60, 12)
        self.assertIn(vr.NOT_READ, text(lines)[2])
        self.assertTrue(any("done_total" in r for r in text(lines)))   # the why, wrapped, not cut

    def test_the_chosen_metric_is_in_words_and_survives_a_narrow_pane(self):
        wide, _ = rr.compare_lines(self.agents(), 3, status(), 0, 120, 14)
        self.assertTrue(any("[4 tokens, 7 days]" in r for r in text(wide)))
        narrow, _ = rr.compare_lines(self.agents(), 5, status(), 0, 30, 14)
        self.assertTrue(any("[6 of 7: working jobs]" in r for r in text(narrow)))
        self.assertTrue(all(vr.cells(r) <= 30 for r in text(narrow)))

    def test_a_why_past_three_lines_ends_in_the_cut_mark(self):
        rows = rr.three_lines("? tokens not read: " + "word " * 60, 30)
        self.assertEqual(len(rows), 3)
        self.assertTrue(rows[2].endswith("…"), rows)
        self.assertEqual(rr.three_lines("short", 30), ["short"])


PLANS = ok("fabric-plan", "2026-10-09T11:00:00Z", {"login": "user", "plans": [{
    "id": "p3", "title": "Fleet Deck R2", "status": "open", "created_at": "2026-10-09T07:00:00Z", "steps": [
        {"id": "s1", "title": "fleet sections", "owner": "python-dev-03", "depends_on": [], "job": "python-dev-03:j15",
         "state": "done", "reason": None, "started": "2026-10-09T08:00:00Z", "finished": "2026-10-09T10:00:00Z", "est_days": None},
        {"id": "s2", "title": "views", "owner": "rust-ui-dev-01", "depends_on": ["s1"], "job": "rust-ui-dev-01:j46",
         "state": "active", "reason": None, "started": "2026-10-09T09:00:00Z", "finished": None, "est_days": None},
        {"id": "s3", "title": "ssh panes", "owner": "rust-ui-dev-01", "depends_on": ["s2"], "job": None,
         "state": "waiting", "reason": None, "started": None, "finished": None, "est_days": 0.5},
        {"id": "s4", "title": "hunk", "owner": "user", "depends_on": ["s3"], "job": "user:j9",
         "state": "unknown", "reason": "user's job list could not be read", "started": None, "finished": None, "est_days": None}]}]})


class Plans(unittest.TestCase):
    def test_the_board_puts_each_step_in_its_states_lane(self):
        lines, _ = rr.plan_lines(PLANS, status(), 0, 120, 40)
        rows = text(lines)
        header = next(r for r in rows if "to do (" in r)
        for lane in ("to do (1)", "queued (0)", "doing (1)", "delivered (0)", "done (1)", "other (1)"):
            self.assertIn(lane, header)
        self.assertTrue(any("s3 waiting: ssh" in r for r in rows))   # a card is cut to its lane; the Gantt has it whole
        self.assertEqual(style_of(lines, "s4 unknown: hunk"), vr.WARN)

    def test_a_narrow_pane_stacks_the_lanes(self):
        lines, _ = rr.plan_lines(PLANS, status(), 0, 50, 60)
        rows = text(lines)
        self.assertIn("  doing (1)", rows)
        self.assertTrue(all(vr.cells(r) <= 50 for r in rows))

    def test_the_gantt_has_owner_title_dependencies_and_a_now_line(self):
        lines, _ = rr.plan_lines(PLANS, status(), 0, 120, 40)
        rows = text(lines)
        s3 = next(r for r in rows if r.startswith("s3 rust-ui-dev-01 ssh panes"))
        self.assertIn("⇠s2", s3)
        self.assertIn(rr.HOLLOW, s3)
        self.assertTrue(s3.rstrip().endswith("est"))
        s1 = next(r for r in rows if r.startswith("s1 python-dev-03"))
        self.assertIn(rr.BAR, s1)
        self.assertNotIn("est", s1[rr.GANTT_LABEL_MAX:])
        self.assertIn(rr.NOW_MARK, s1)   # s1 ended before now: the now-line crosses its row
        self.assertTrue(any("now 11:05Z" in r for r in rows))

    def test_an_estimate_starts_after_what_it_waits_for(self):
        steps = PLANS["data"]["plans"][0]["steps"]
        sp = rr.spans(steps, NOW)
        self.assertFalse(sp["s1"].estimated)
        self.assertEqual(sp["s2"].end, NOW)              # running: to now
        self.assertEqual(sp["s3"].start, NOW)            # after s2, which runs to now
        self.assertEqual(sp["s3"].end - sp["s3"].start, datetime.timedelta(days=0.5))
        self.assertEqual(sp["s4"].start, sp["s3"].end)
        self.assertEqual(sp["s4"].end - sp["s4"].start, datetime.timedelta(days=rr.DEFAULT_EST_DAYS))

    def test_a_dependency_cycle_ends(self):
        steps = [{"id": "a", "depends_on": ["b"], "state": "planned"}, {"id": "b", "depends_on": ["a"], "state": "planned"}]
        self.assertEqual(set(rr.spans(steps, NOW)), {"a", "b"})

    def test_ascii_draws_the_same_with_plain_characters(self):
        lines, _ = rr.plan_lines(PLANS, status(), 0, 120, 40, ascii_only=True)
        body = "\n".join(text(lines))
        for glyph in (rr.BAR, rr.HOLLOW, rr.NOW_MARK, "⇠"):
            self.assertNotIn(glyph, body)
        self.assertIn("<-s2", body)

    def test_unread_failed_stale_and_empty(self):
        self.assertIn("not read yet", "\n".join(text(rr.plan_lines(None, status(), 0, 80, 10)[0])))
        failed = bad("fabric-plan", "fabric-plan: the plan files cannot be read by this login, which is not the coordinator's")
        rows = text(rr.plan_lines(failed, status(), 0, 40, 12)[0])
        self.assertTrue(any("coordinator's" in r for r in rows))   # wrapped, not cut
        stale = dict(PLANS, status="stale", age_s=900, why="timeout")
        self.assertEqual(style_of(rr.plan_lines(stale, status(), 0, 120, 40)[0], "stale: timeout"), vr.WARN)
        empty = ok("fabric-plan", "t", {"login": "web-dev-01", "plans": []})
        self.assertIn("  no plans kept by web-dev-01", text(rr.plan_lines(empty, status(), 0, 80, 10)[0]))

    def test_scrolling_is_clamped_to_the_body(self):
        _, scroll = rr.plan_lines(PLANS, status(), 999, 120, 10)
        lines, again = rr.plan_lines(PLANS, status(), scroll, 120, 10)
        self.assertEqual(scroll, again)
        self.assertEqual(len(lines), 10)


def gate_row(n, **kw):
    row = {"pr": n, "number": n, "branch": f"develop-qzapp/x/feat/{n}", "ahead": 2, "last_commit": None, "paths_total": 1,
           "repo": "BlueTeam-OU/agent-fabric", "title": f"change {n}", "head": "abc", "work_commits": 3, "fix_commits": 1,
           "checks": "green", "review": "head reviewed", "unresolved_threads": "0", "armed": "no", "queue_position": "",
           "draft": False, "verdict": "MERGEABLE — ask the owner (under 8 work commits, gate met)"}
    row.update(kw)
    return row


def branch_row(name):
    return {"pr": "none", "number": None, "branch": name, "ahead": 1, "repo": "BlueTeam-OU/agent-fabric",
            "title": None, "verdict": None, "work_commits": None}


def prs_rec(rows, **kw):
    return ok("pr-gate", "2026-10-09T11:01:00Z", {"prs": rows, "fetch_ok": True, "prs_ok": True, "base": "origin/main",
                                                    "gate_ok": True, **kw})


class Prs(unittest.TestCase):
    def test_prs_by_owner_with_the_gates_verdict(self):
        agents = [vr.Agent("alice", "h", "agent", {"prs": prs_rec([gate_row(158, verdict="BLOCKED: 1 check(s) pending")])}),
                  vr.Agent("bob", "h", "agent", {"prs": prs_rec([])}),
                  vr.Agent("carol", "h", "agent", {"prs": prs_rec([gate_row(156)])})]
        lines, _ = rr.prs_lines(agents, None, status(), 0, 100, 20)
        rows = text(lines)
        self.assertIn("Pull requests in flight · 2", rows[0])
        self.assertIn("agent-fabric only", rows[1])
        self.assertFalse(any(r.startswith("bob") for r in rows))       # nothing in flight: not listed
        self.assertTrue(any(r.startswith("alice · 1 PR") for r in rows))
        self.assertTrue(any("#158  BlueTeam-OU/agent-fabric  change 158" in r for r in rows))
        self.assertTrue(any("3 work, 1 fix · checks green · review head reviewed · armed no" in r for r in rows))
        self.assertEqual(style_of(lines, "BLOCKED: 1 check"), vr.WARN)
        self.assertEqual(style_of(lines, "MERGEABLE"), vr.BOLD)

    def test_branches_without_a_pr_are_counted_not_listed(self):
        rows_in = [gate_row(9), branch_row("develop-qzapp/a/for/b/x"), branch_row("develop-qzapp/a/for/b/y")]
        lines, _ = rr.prs_lines([vr.Agent("a", "h", "agent", {"prs": prs_rec(rows_in)})], None, status(), 0, 100, 20)
        rows = text(lines)
        self.assertIn("Pull requests in flight · 1", rows[0])
        self.assertTrue(any("+ 2 pushed branches without a PR" in r for r in rows))
        only = prs_rec([branch_row("develop-qzapp/c/feat/z")])
        rows = text(rr.prs_lines([vr.Agent("c", "h", "agent", {"prs": only})], None, status(), 0, 100, 20)[0])
        self.assertIn("c · no PR", rows)
        self.assertFalse(any("for/b/x" in r for r in rows))

    def test_a_gate_or_github_that_did_not_answer_is_said(self):
        no_gate = prs_rec([gate_row(9, verdict=None, work_commits=None, checks=None, review=None, armed=None)],
                          gate_ok=False, gate_why="gh: rate limited")
        no_gh = prs_rec([gate_row(9)], prs_ok=False)
        rows = text(rr.prs_lines([vr.Agent("a", "h", "agent", {"prs": no_gate}),
                                  vr.Agent("b", "h", "agent", {"prs": no_gh})], None, status(), 0, 120, 20)[0])
        self.assertTrue(any("gate not read: gh: rate limited" in r for r in rows))
        self.assertTrue(any("no gate verdict" in r for r in rows))
        self.assertTrue(any("GitHub or origin did not answer" in r for r in rows))

    def test_unplaced_owners_failures_and_unread(self):
        unplaced = prs_rec([gate_row(77, owner="develop-qzapp/gone")])
        agents = [vr.Agent("a", "h", "agent", {"prs": bad("pr-gate", "pr-gate: cannot read the repository")}),
                  vr.Agent("b", "h", "agent", {"prs": None})]
        rows = text(rr.prs_lines(agents, unplaced, status(), 0, 100, 20)[0])
        self.assertTrue(any("a: not read: pr-gate: cannot read the repository" in r for r in rows))
        self.assertTrue(any("not a placed agent's · 1 PR" in r for r in rows))
        self.assertTrue(any("develop-qzapp/gone" in r for r in rows))
        self.assertTrue(any("not read yet for 1 agent(s)" in r for r in rows))
        rows = text(rr.prs_lines([], bad("pr-gate", "down"), status(), 0, 100, 20)[0])
        self.assertTrue(any("not a placed agent's: not read: down" in r for r in rows))

    def test_a_stale_owner_or_unplaced_list_says_since_when_and_why(self):
        old = dict(prs_rec([gate_row(12)]), status="stale", at="2026-10-09T08:05:00Z", age_s=10800, why="pr-gate: timeout")
        rows = text(rr.prs_lines([vr.Agent("a", "h", "agent", {"prs": old})], old, status(), 0, 120, 20)[0])
        self.assertTrue(any(r.startswith("a · 1 PR  ~ stale, read 3 h ago: pr-gate: timeout") for r in rows))
        self.assertTrue(any(r.startswith("not a placed agent's · 1 PR  ~ stale") for r in rows))

    def test_nothing_in_flight(self):
        rows = text(rr.prs_lines([vr.Agent("a", "h", "agent", {"prs": prs_rec([])})], None, status(), 0, 60, 8)[0])
        self.assertIn("  no pull requests in flight", rows)



class JobDetail(unittest.TestCase):
    """Spec C2's nine sections from the jobs op's record of one job."""

    def lines(self, jobs=JOBS, closed=CLOSED, job="j40", width=100):
        return [vr.line_text(line) for line in
                rr.job_lines("architect-cto-01", "develop-qzapp", job, jobs, closed, status(snapshot=True), width)]

    def test_in_a_pane_the_title_stays_and_the_sections_scroll_under_it(self):
        whole = self.lines()
        top = len(rr.job_parts("architect-cto-01", "develop-qzapp", "j40", JOBS, CLOSED, status(snapshot=True), 100)[0])
        lines, scroll = rr.job_screen("architect-cto-01", "develop-qzapp", "j40", JOBS, CLOSED, status(snapshot=True),
                                      3, 100, 10, vr.JOB_KEYS)
        rows = text(lines)
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[:top], whole[:top])
        self.assertEqual(rows[top:9], whole[top + 3:top + 3 + 9 - top])
        self.assertEqual((rows[-1], scroll), (vr.whole(vr.JOB_KEYS), 3))
        _, scroll = rr.job_screen("architect-cto-01", "develop-qzapp", "j40", JOBS, CLOSED, status(snapshot=True),
                                  999, 100, 10, vr.JOB_KEYS)
        self.assertEqual(scroll, len(whole) - top - (9 - top), "clamped to the last page")

    def test_the_nine_sections_in_order_with_what_is_not_sent_said(self):
        rows = self.lines()
        self.assertTrue(rows[0].startswith("architect-cto-01 @ develop-qzapp · j40 · active · normal · snapshot"), rows[0])
        self.assertEqual(rows[1], "Fleet Deck R1: fabric-view board and agent overlay as a herdr plugin")
        heads = [r for r in rows if r and not r.startswith(" ") and r in (
            "Project and topic", "Source", "Waiting", "Artifacts", "Branch", "Worktree", "PR", "Created and updated")]
        self.assertEqual(heads, ["Project and topic", "Source", "Waiting", "Artifacts", "Branch", "Worktree", "PR",
                                 "Created and updated"])
        self.assertIn("  project herdr · topic fleet-deck", rows)
        self.assertIn("  owner", rows)
        self.assertIn("  not blocked", rows)
        self.assertEqual(self.under(rows, "Branch"), ["  not sent yet: the jobs op does not send it"])
        self.assertEqual(self.under(rows, "Worktree"), ["  not sent yet (see Branch)"])
        self.assertEqual(self.under(rows, "PR"), ["  not sent yet: jobs and PRs are not joined yet"])
        self.assertEqual(self.under(rows, "Created and updated"),
                         ["  created: not sent yet (see Branch)", "  updated 10:57Z (7 min ago)"])
        self.assertEqual(" ".join(rows).count("the jobs op does not send it"), 1, "each reason said once")
        self.assertNotIn("not read", " ".join(rows), "empty by source is no failure")
        for i, r in enumerate(rows):
            if r in heads:
                self.assertTrue(rows[i + 1].strip(), f"{r} is followed by a blank line")

    def test_a_blocked_job_with_blockers_and_artifacts(self):
        jobs = vr.open_jobs(JOBS["data"])
        jobs[0] = dict(jobs[0], artifacts=["PR #12", "branch x"], cleared=True,
                       blockers=[{"spec": "pr:org/repo#12", "state": "merged", "detail": None}])
        rows = self.lines(ok("op:jobs", JOBS["at"], {"jobs": {"status": "ok", "jobs": jobs}}), job="j34")
        self.assertIn("  blocked on agent-fabric activation PR", rows)
        self.assertIn("  pr:org/repo#12 merged", rows)
        self.assertIn("  cleared: every checkable blocker passed", rows)
        self.assertIn("  PR #12", rows)
        self.assertIn("  branch x", rows)

    def test_hostile_text_is_drawn_as_text(self):
        jobs = vr.open_jobs(JOBS["data"])
        jobs[1] = dict(jobs[1], title="ok\x1b]8;;http://x\x07click\x1b]8;;\x07\u202eevil\rX",
                       artifacts=["a\x1b[2Jb"], blocked_on="\u2066x\u2069")
        rows = self.lines(ok("op:jobs", JOBS["at"], {"jobs": {"status": "ok", "jobs": jobs}}))
        for r in rows:
            self.assertFalse([c for c in r if vr.unicodedata.category(c)[0] == "C"], repr(r))
        self.assertTrue(any(r.startswith("ok" + vr.CONTROL) for r in rows))

    @staticmethod
    def under(rows, heading):
        """The lines of one section, from under its heading to the blank."""
        i = rows.index(heading)
        end = rows.index("", i) if "" in rows[i:] else len(rows)
        return rows[i + 1:end]

    def test_a_closed_job_says_once_what_the_closed_list_does_not_keep(self):
        for width in (40, 80, 200):
            rows = self.lines(job="j39", width=width)
            self.assertNotIn(f"{vr.sep(False)}?", rows[0], "no priority the closed list does not keep")
            self.assertNotIn("normal", rows[0])
            self.assertIn("  project herdr · topic herdr", rows)
            self.assertEqual(" ".join(" ".join(self.under(rows, "Source")).split()),
                             "not kept: the closed jobs list does not keep it", "said whole, wrapped at 40")
            for heading in ("Waiting", "Artifacts", "Branch", "Worktree", "PR"):
                self.assertEqual(self.under(rows, heading), ["  not kept (see Source)"], (heading, width))
            created = self.under(rows, "Created and updated")
            self.assertEqual(created[0], "  created: not kept (see Source)")
            self.assertTrue(created[1].startswith("  updated 09:28Z"), "the value the list keeps is shown")
            self.assertNotIn("not sent", " ".join(rows), "a closed job's branch reads not kept")
            self.assertTrue(all(vr.cells(r) <= width for r in rows))
        self.assertEqual(self.lines(job="j39")[0], "architect-cto-01 @ develop-qzapp · j39 · done · snapshot · "
                                                   "oldest value 4 min ago")
        ascii_rows = [vr.line_text(line) for line in rr.job_lines("a", "h", "j39", JOBS, CLOSED,
                                                                 status(snapshot=True), 80, True)]
        self.assertEqual(ascii_rows[0], "a @ h | j39 | done | snapshot | oldest value 4 min ago")
        self.assertFalse(any(set(r) & set("·─") for r in ascii_rows))

    def test_c6_line_one_gives_up_parts_whole_and_the_login_moves_down(self):
        words = "snapshot · oldest value 4 min ago"
        reading = status(snapshot=True, fetching=("jobs",))
        rows = lambda width, st=status(snapshot=True), login="architect-cto-01": [vr.line_text(line) for line in rr.job_lines(
            login, "develop-qzapp", "j40", JOBS, CLOSED, st, width)]
        self.assertEqual(rows(200, reading)[0], f"architect-cto-01 @ develop-qzapp · j40 · active · normal · {words}"
                                                " · reading jobs")
        self.assertEqual(rows(100, reading)[0], f"architect-cto-01 @ develop-qzapp · j40 · active · normal · {words}",
                         "the reading tail goes before the title gives anything up")
        self.assertEqual(rows(83)[0], f"architect-cto-01 @ develop-qzapp · j40 · active · {words}", "the priority first")
        self.assertEqual(rows(70)[0], f"architect-cto-01 · j40 · active · {words}", "then the host")
        self.assertEqual(rows(60)[0], "architect-cto-01 · j40 · active · snapshot · 4 min ago", "then the long words")
        self.assertEqual(rows(40)[:2], ["j40 · active · snapshot · 4 min ago",
                                        "architect-cto-01 · Fleet Deck R1:"], "then the login moves down")
        self.assertEqual(rows(32)[:2], ["j40 · snapshot · 4 min ago", "architect-cto-01 · active"],
                         "then the state")
        self.assertEqual(rows(24)[:3], ["snapshot · 4 min ago", "architect-cto-01 · j40", "active · Fleet Deck R1:"],
                         "then the job id: line 1 is the status words alone")
        self.assertEqual(rows(15)[0], "snapshot · 4 m…", "narrower than the words: they are cut last")
        for width in range(20, 201):
            drawn = rows(width)
            top = "\n".join(drawn[:4])
            for whole in ("architect-cto-01", "j40", "active"):
                self.assertIn(whole, top, width)
            self.assertNotIn("…", top, width)
            self.assertTrue(all(vr.cells(r) <= width for r in drawn), width)
        paused = status(focused=False, oldest="2026-10-09T11:02:00Z")
        self.assertEqual(rows(40, paused, "ux-designer-01")[:2],
                         ["PAUSED · 3 min ago · j40 · active", "ux-designer-01 · Fleet Deck R1:"])
        self.assertEqual(rows(28, paused, "ux-designer-01")[:2],
                         ["PAUSED · 3 min ago · j40", "ux-designer-01 · active"])
        self.assertTrue(rows(40, paused)[0].startswith("PAUSED · 3 min ago"))
        ascii_first = [vr.line_text(line) for line in rr.job_lines(
            "architect-cto-01", "develop-qzapp", "j40", JOBS, CLOSED, status(snapshot=True), 70, True)][0]
        self.assertEqual(ascii_first, "architect-cto-01 | j40 | active | snapshot | oldest value 4 min ago")

    def test_c2_line_one_is_measured_as_drawn(self):
        # A zero-cell format character in the job id is drawn as one cell;
        # measured raw, the line would fit and then lose its age to the cut.
        title = rr.job_title_lines("a", "h", "j4\u200b0", "?", "?", None, status(snapshot=True), 30, " · ")
        drawn = vr.line_text(vr.fit_line(title[0], 30))
        self.assertNotIn("…", drawn)
        self.assertTrue(drawn.endswith("4 min ago"), drawn)

    def test_c2_on_a_narrow_pane_the_login_and_the_job_take_lines_whole(self):
        rows = [vr.line_text(line) for line in rr.job_lines(
            "ux-designer-01", "develop-qzapp", "j40", JOBS, CLOSED, status(snapshot=True), 20)]
        # `ux-designer-01 · j40` is 20 cells and fits; a longer id starts its own line.
        self.assertEqual(rows[:3], ["snapshot · 4 min ago", "ux-designer-01 · j40", "active · Fleet Deck"])
        jobs = {**JOBS, "data": {**JOBS["data"], "jobs": {**JOBS["data"]["jobs"], "jobs": [
            dict(j, id="j273") if j["id"] == "j40" else j for j in JOBS["data"]["jobs"]["jobs"]]}}}
        rows = [vr.line_text(line) for line in rr.job_lines(
            "ux-designer-01", "develop-qzapp", "j273", jobs, CLOSED, status(snapshot=True), 20)]
        self.assertEqual(rows[:3], ["snapshot · 4 min ago", "ux-designer-01", "j273 · active"])
        rows = [vr.line_text(line) for line in rr.job_lines(
            "ux-designer-01", "develop-qzapp", "j40", bad("op:jobs", REFUSED), bad("op:closed", REFUSED),
            status(snapshot=True), 40)]
        self.assertEqual(rows[1], "ux-designer-01", "with no title read, line 2 is what moved, alone")

    def test_jobs_not_read_is_one_banner_and_every_section_points_at_it(self):
        refused = bad("op:jobs", "op:jobs: fabric-ctl jobs: fabric-ctl: x/y is not a host operator in "
                      "runtime/hosts/registry.json — no agent would answer; not sent")
        rows = self.lines(jobs=refused, closed=None)
        self.assertTrue(rows[1].startswith("not read: x/y is not a host operator"), rows[1])
        self.assertEqual(" ".join(rows).count("is not a host operator"), 1)
        self.assertEqual(rows.count(f"  {vr.SEE_TOP}"), 8)

    def test_where_a_job_is_listed(self):
        self.assertEqual(rr.find_job(JOBS, CLOSED, "j40")[:2], (vr.open_jobs(JOBS["data"])[1], False))
        self.assertTrue(rr.find_job(JOBS, CLOSED, "j39")[1])
        self.assertEqual(rr.find_job(JOBS, CLOSED, "j999"), (None, False, True), "both lists read: not listed")
        self.assertEqual(rr.find_job(bad("op:jobs", "x"), CLOSED, "j999"), (None, False, False))


# Spec C.2a's fixtures: one open job's jobs-op record and canned `worktree`
# op replies, at the fixture's clock.
C2A_NOW = datetime.datetime(2026, 12, 14, 18, 0, tzinfo=datetime.timezone.utc)
C2A_LOGIN = "rust-ui-dev-02"  # a placed agent of test_snapshot.FakeFleet
BRANCH = "develop-qzapp/rust-ui-dev-01/feat/j403-fleet-deck-c1-c2-read-the"
WORKTREE = "/home/rust-ui-dev-01/projects/herdr-j403-fleet-deck-c1-c2-read-the"
ABSENT = object()
LAST_FETCH = f"as of {C2A_LOGIN}'s last fetch"


def c2a_job(branch=BRANCH, worktree=WORKTREE) -> dict:
    """The jobs op's record of j403: `ABSENT` leaves a key out, as an
    account whose jobs op predates the fields sends it."""
    job = {"id": "j403", "state": "active", "title": "Fleet Deck C1 C2: read the worktree", "project": "herdr",
           "topic": "fleet-deck", "priority": "normal", "source": "owner", "blocked_on": None, "artifacts": [],
           "updated": "2026-12-14T17:00:00Z", "branch": branch, "worktree": worktree}
    return {k: v for k, v in job.items() if v is not ABSENT}


def c2a_jobs(**kw) -> dict:
    return ok("op:jobs", "2026-12-14T17:59:00Z", {"jobs": {"status": "ok", "jobs": [c2a_job(**kw)]}})


def wt_ok(state="clean", **kw) -> dict:
    reply = {"status": "ok", "job": "j403", "state": state, "branch": BRANCH}
    if state != "missing":
        reply["changed"] = 0 if state == "clean" else 3
    return {**reply, **kw}


WT_FAILED = {"status": "failed", "error": "git status did not answer within 10 s"}
WT_REFUSED = {"status": "refused", "reason": "j403 is not an open job of this account"}

# Table 1: (jobs op branch / worktree, the op's reply or None where it is
# not asked, Branch's lines, Worktree's lines).
C2A_TABLE = (
    ({}, wt_ok(pushed=True, ahead=0), [BRANCH, f"pushed {LAST_FETCH}"], [WORKTREE, "clean"]),
    ({}, wt_ok("dirty", pushed=True, ahead=2), [BRANCH, f"pushed, ahead 2 of the pushed branch {LAST_FETCH}"],
     [WORKTREE, "dirty: 3 changed"]),
    ({}, wt_ok(pushed=False, ahead=4), [BRANCH, f"not pushed, ahead 4 of the default branch {LAST_FETCH}"],
     [WORKTREE, "clean"]),
    ({}, wt_ok(pushed=None, ahead=1), [BRANCH, f"push state unknown, ahead 1 of the default branch {LAST_FETCH}"],
     [WORKTREE, "clean"]),
    ({}, wt_ok(pushed=False, ahead=None), [BRANCH, f"not pushed, ahead unknown {LAST_FETCH}"], [WORKTREE, "clean"]),
    ({}, wt_ok("missing"), [BRANCH], [WORKTREE, "missing"]),
    ({}, WT_FAILED, [BRANCH, f"not read: {WT_FAILED['error']}"], [WORKTREE, "not read (see Branch)"]),
    ({}, WT_REFUSED, [BRANCH, f"not read: {WT_REFUSED['reason']}"], [WORKTREE, "not read (see Branch)"]),
    ({"branch": None}, wt_ok(pushed=None, ahead=3), [rr.NONE_ON_RECORD], [WORKTREE, "clean"]),
    ({"branch": None}, WT_FAILED, [rr.NONE_ON_RECORD], [WORKTREE, f"not read: {WT_FAILED['error']}"]),
    ({"worktree": None}, None, [BRANCH], [rr.NONE_ON_RECORD]),
    ({"worktree": ""}, None, [BRANCH], [rr.NONE_ON_RECORD]),
    ({"branch": None, "worktree": None}, None, [rr.NONE_ON_RECORD], [rr.NONE_ON_RECORD]),
    ({"branch": ABSENT, "worktree": ABSENT}, None, ["not sent yet: the jobs op does not send it"],
     ["not sent yet (see Branch)"]),
)

# Table 2: the same, with `fetched` in the reply: (reply, Branch's lines).
F = "2026-12-14T17:20:05Z"
C2A_FETCHED = (
    ({}, wt_ok(pushed=True, ahead=0, fetched=F), [BRANCH, "pushed as of 17:20Z"]),
    ({}, wt_ok(pushed=True, ahead=0, fetched="2026-12-14T17:20:59Z"), [BRANCH, "pushed as of 17:20Z"]),
    ({}, wt_ok(pushed=True, ahead=0, fetched="2026-12-12T17:20:05Z"), [BRANCH, "pushed as of 2026-12-12 17:20Z"]),
    ({}, wt_ok(pushed=True, ahead=0, fetched=None), [BRANCH, "pushed, time not known"]),
    ({}, wt_ok(pushed=True, ahead=0, fetched="yesterday"), [BRANCH, "pushed, time not read: fetched is not a time"]),
    ({}, wt_ok(pushed=True, ahead=0, fetched=1797283320), [BRANCH, "pushed, time not read: fetched is not a time"]),
    ({}, wt_ok(pushed=False, ahead=4, fetched=F), [BRANCH, "not pushed, ahead 4 of the default branch as of 17:20Z"]),
    ({}, wt_ok(pushed=None, ahead=1, fetched=F),
     [BRANCH, "push state unknown, ahead 1 of the default branch as of 17:20Z"]),
    ({}, wt_ok(pushed=False, ahead=None, fetched=None), [BRANCH, "not pushed, ahead unknown, time not known"]),
    ({}, wt_ok(pushed=True, ahead=0, fetched="2026-12-14T18:20:05+01:00"), [BRANCH, "pushed as of 17:20Z"]),
    ({}, wt_ok("missing", fetched=F), [BRANCH]),
    ({"branch": None}, wt_ok(pushed=None, ahead=3, fetched=F), [rr.NONE_ON_RECORD]),
)
ENDINGS = ("as of", "time not known", "time not read")


def section_of(rows, heading):
    """The lines of one section, from under its heading to the blank, unindented."""
    i = rows.index(heading)
    end = rows.index("", i) if "" in rows[i:] else len(rows)
    return [r.strip() for r in rows[i + 1:end]]


def assert_c2a_row(case: unittest.TestCase, rows: list[str], branch: list[str], worktree: list[str] | None,
                   reply) -> None:
    """One C.2a row: Branch and Worktree as the table gives them, and what
    the spec says no row may show."""
    got = section_of(rows, "Branch")
    case.assertEqual(got, branch)
    if worktree is not None:
        case.assertEqual(section_of(rows, "Worktree"), worktree)
    case.assertEqual(section_of(rows, "PR"), ["not sent yet: jobs and PRs are not joined yet"])
    created = section_of(rows, "Created and updated")[0]
    last = branch == ["not sent yet: the jobs op does not send it"]
    case.assertEqual(created, "created: not sent yet (see Branch)" if last
                     else "created: not sent yet: the jobs op does not send it")
    text = " ".join(got)
    for wrong in ("18:00Z", "17:21Z", "no fetch on record"):
        case.assertNotIn(wrong, text)
    words = any(w in text for w in ("pushed", "push state", "ahead"))
    if not words:
        case.assertFalse(any(e in text for e in ENDINGS), got)
    carried = reply if isinstance(reply, dict) and reply.get("status") == "ok" else {}
    shown = " ".join(section_of(rows, "Worktree")) + " " + text
    if carried.get("state") != "clean":
        case.assertNotIn("clean", shown.replace(WORKTREE, ""))
    if carried.get("pushed") is not False:
        case.assertNotIn("not pushed", shown)
    if carried.get("ahead") != 0:
        case.assertNotIn("ahead 0", shown)


class BranchAndWorktree(unittest.TestCase):
    """Spec C2 items 6 and 7, and C.2a's tables, from the jobs op's record
    and the job's `worktree` ask as answered."""

    def rows(self, fields, reply, width=120, read=ABSENT, now=C2A_NOW):
        if read is ABSENT:
            read = None if reply is None else vr.WorktreeRead(reply=reply)
        st = status(snapshot=True, now=now, oldest="2026-12-14T17:59:00Z")
        return [vr.line_text(line) for line in
                rr.job_lines(C2A_LOGIN, "develop-qzapp", "j403", c2a_jobs(**fields), None, st, width, worktree=read)]

    def test_table_one_every_row(self):
        for i, (fields, reply, branch, worktree) in enumerate(C2A_TABLE):
            with self.subTest(row=i + 1):
                assert_c2a_row(self, self.rows(fields, reply), branch, worktree, reply)

    def test_table_two_the_fetched_forms(self):
        for i, (fields, reply, branch) in enumerate(C2A_FETCHED):
            with self.subTest(row=i + 1):
                rows = self.rows(fields, reply)
                assert_c2a_row(self, rows, branch, None, reply)
                self.assertEqual(section_of(rows, "Worktree"),
                                 [WORKTREE, "missing" if reply["state"] == "missing" else "clean"])

    def test_a_fetched_with_no_zone_or_of_another_type_is_not_a_time(self):
        for value in ("2026-12-14T17:20:05", "2026-12-14", True, 1.5, [], "",
                      # Out of the calendar once moved to UTC (#87 r1 F2).
                      "0001-01-01T00:00:00+23:59", "9999-12-31T23:59:59-23:59"):
            with self.subTest(fetched=value):
                rows = self.rows({}, wt_ok(pushed=True, ahead=0, fetched=value))
                self.assertEqual(section_of(rows, "Branch")[1], "pushed, time not read: fetched is not a time")

    def test_a_value_the_reply_did_not_carry_is_unknown(self):
        # No pushed, no ahead keys; ahead a bool or negative; changed absent.
        cases = ((wt_ok(), "push state unknown, ahead unknown"),
                 (wt_ok(pushed=True, ahead=True), "pushed, ahead unknown"),
                 (wt_ok(pushed=False, ahead=-1), "not pushed, ahead unknown"),
                 (wt_ok(pushed="yes", ahead=0), "push state unknown, ahead 0 of the default branch"))
        for reply, words in cases:
            with self.subTest(reply=reply):
                self.assertEqual(section_of(self.rows({}, reply), "Branch")[1], f"{words} {LAST_FETCH}")
        dirty = {k: v for k, v in wt_ok("dirty", pushed=True, ahead=0).items() if k != "changed"}
        self.assertEqual(section_of(self.rows({}, dirty), "Worktree"), [WORKTREE, "dirty"])

    def test_dirty_without_a_positive_count_reads_dirty_alone(self):
        # The op gives `dirty` only with at least one changed path (spec C2
        # item 7, revised j329): `dirty: 0 changed` would contradict itself.
        for changed in (0, -1, "3", True, False, 2.0, None):
            with self.subTest(changed=changed):
                rows = self.rows({}, wt_ok("dirty", pushed=True, ahead=0, changed=changed))
                self.assertEqual(section_of(rows, "Worktree"), [WORKTREE, "dirty"])
        self.assertEqual(section_of(self.rows({}, wt_ok("dirty", pushed=True, ahead=0, changed=1)), "Worktree"),
                         [WORKTREE, "dirty: 1 changed"])

    def test_a_reply_the_deck_cannot_read_is_not_read_never_clean(self):
        for reply in ({"status": "ok", "state": "tidy"}, "clean", {"status": "busy"}, {"status": "ok"}):
            with self.subTest(reply=reply):
                rows = self.rows({}, reply)
                self.assertTrue(section_of(rows, "Branch")[1].startswith("not read: "), rows)
                self.assertEqual(section_of(rows, "Worktree"), [WORKTREE, "not read (see Branch)"])

    def test_an_ask_that_failed_says_its_why(self):
        rows = self.rows({}, None, read=vr.WorktreeRead(why="no answer within 30 s"))
        self.assertEqual(section_of(rows, "Branch"), [BRANCH, "not read: no answer within 30 s"])
        self.assertEqual(section_of(rows, "Worktree"), [WORKTREE, "not read (see Branch)"])
        rows = self.rows({"branch": ABSENT}, None, read=vr.WorktreeRead(why="no answer within 30 s"))
        self.assertEqual(section_of(rows, "Worktree"), [WORKTREE, "not read: no answer within 30 s"])

    def test_while_the_ask_is_out_both_read_unread(self):
        rows = self.rows({}, None, read=None)
        self.assertEqual(section_of(rows, "Branch"), [BRANCH, vr.UNREAD])
        self.assertEqual(section_of(rows, "Worktree"), [WORKTREE, vr.UNREAD])

    def test_the_path_is_alone_on_its_line_and_broken_never_cut(self):
        rows = self.rows({}, wt_ok(pushed=True, ahead=0), width=40)
        under = section_of(rows, "Worktree")
        self.assertEqual("".join(under[:-1]), WORKTREE, "every part of the path, nothing else")
        self.assertFalse(any("…" in r for r in under))

    def worktree_lines(self, path, width, reply=None):
        """Worktree's lines as drawn, not stripped: the indent and every
        space are what is checked."""
        rows = self.rows({"worktree": path}, reply or wt_ok(pushed=True, ahead=0), width=width)
        i = rows.index("Worktree")
        return rows[i + 1:rows.index("", i)]

    def test_a_job_id_the_deck_never_asks_about_reads_not_read_never_unread(self):
        job = dict(c2a_job(), id="-x")
        jobs = ok("op:jobs", "2026-12-14T17:59:00Z", {"jobs": {"status": "ok", "jobs": [job]}})
        st = status(snapshot=True, now=C2A_NOW, oldest="2026-12-14T17:59:00Z")
        rows = [vr.line_text(line) for line in rr.job_lines(C2A_LOGIN, "h", "-x", jobs, None, st, 120)]
        self.assertEqual(section_of(rows, "Branch"), [BRANCH, f"not read: {rr.NOT_A_JOB_ID}"])
        self.assertEqual(section_of(rows, "Worktree"), [WORKTREE, "not read (see Branch)"])

    def test_a_job_id_the_deck_never_asks_about_reads_failed_on_its_row_as_in_detail(self):
        # The row and job detail agree: a worktree on record, never read
        # because its id is no job id, is a failed read on both, `?` on the
        # row and `not read: <why>` in detail, never `-` (none on record).
        job = dict(c2a_job(), id="x1")
        jobs = ok("op:jobs", "2026-12-14T17:59:00Z", {"jobs": {"status": "ok", "jobs": [job]}})
        st = status(snapshot=True, now=C2A_NOW, oldest="2026-12-14T17:59:00Z")
        a = vr.Agent(C2A_LOGIN, "h", "agent", {"jobs": jobs})
        body = [vr.line_text(line) for line in vr.agent_layout(a, vr.Samples(), st, 200, None, worktrees={}).body]
        seconds = [r for r in body if r.startswith("        branch ")]
        self.assertEqual(seconds, [f"        branch {BRANCH.strip()} · worktree ?"])
        rows = [vr.line_text(line) for line in rr.job_lines(C2A_LOGIN, "h", "x1", jobs, None, st, 120)]
        self.assertEqual(section_of(rows, "Branch"), [BRANCH, f"not read: {rr.NOT_A_JOB_ID}"])
        self.assertEqual(section_of(rows, "Worktree"), [WORKTREE, "not read (see Branch)"])

    def test_c2a_the_path_is_broken_after_a_slash_or_at_the_edge_never_at_a_space(self):
        path = "/home/u/my projects/averyveryverylongsegmentwithoutanyslashes/x"
        self.assertEqual(self.worktree_lines(path, 30),
                         ["  /home/u/my projects/", "  averyveryverylongsegmentwith", "  outanyslashes/x", "  clean"])

    def test_the_path_keeps_every_space_and_joins_back_whole(self):
        for path in ("/home/u/My  Projects/x", " /lead/space/x", "/a/b c/d e f/" + "g" * 40 + "/h i"):
            for width in (12, 20, 30, 120):
                with self.subTest(path=path, width=width):
                    parts = self.worktree_lines(path, width)[:-1]
                    self.assertTrue(all(p.startswith("  ") for p in parts), parts)
                    self.assertEqual("".join(p[2:] for p in parts), vr.clean(path), "byte for byte")
                    self.assertTrue(all(vr.cells(p) <= width for p in parts), parts)
                    # Each break is after a `/` or at the line's edge.
                    for p in parts[:-1]:
                        self.assertTrue(p.endswith("/") or vr.cells(p) == width, (p, parts))

    def test_a_wide_character_never_overflows_the_path_line(self):
        parts = rr.wrap_path("/界界界/x", 3)
        self.assertEqual("".join(parts), "/界界界/x")
        self.assertTrue(all(vr.cells(p) <= 3 for p in parts), parts)
        self.assertEqual(rr.wrap_path("界", 1), ["界"], "a character wider than the line still goes")

    def test_dirty_with_changed_zero_reads_dirty_under_the_path(self):
        lines = self.worktree_lines("/w", 30, wt_ok("dirty", pushed=True, ahead=0, changed=0))
        self.assertEqual(lines, ["  /w", "  dirty"])

    def test_none_on_record_is_dim(self):
        st = status(snapshot=True, now=C2A_NOW)
        lines = rr.job_lines(C2A_LOGIN, "h", "j403", c2a_jobs(branch=None, worktree=None), None, st, 100)
        self.assertEqual(style_of(lines, rr.NONE_ON_RECORD), vr.DIM)

    def test_untrusted_text_is_cleaned(self):
        rows = self.rows({"branch": "evil\x1b]0;x\x07", "worktree": "/p\rq"}, wt_ok(pushed=True, ahead=0))
        self.assertFalse(any("\x1b" in r or "\r" in r for r in rows))


class PrDetail(unittest.TestCase):
    def test_the_header_and_five_sections_each_not_read(self):
        rows = [vr.line_text(line) for line in rr.pr_detail_lines(
            "agent-fabric-fleetdeck", 70, status(snapshot=True, oldest=None), 80)]
        self.assertEqual(rows[0], "agent-fabric-fleetdeck#70 · snapshot · nothing read yet")
        self.assertEqual([r for r in rows if r and not r.startswith(" ")][1:], list(rr.PR_SECTIONS))
        self.assertEqual(rows.count(f"  {rr.NO_PR_READER}"), 5)

class StaleJob(unittest.TestCase):
    def test_a_job_from_a_stale_record_says_so_under_its_title(self):
        old = dict(JOBS, status="stale", age_s=600, why="op:jobs: timeout")
        rows = text(rr.job_lines("a", "h", "j40", old, CLOSED, status(), 100))
        i = next(n for n, r in enumerate(rows) if r.startswith("Fleet Deck R1"))
        self.assertEqual(rows[i + 1], "~ stale: the last good value; the fresh read failed: timeout",
                         "the cause without the layer's name")
        fresh = text(rr.job_lines("a", "h", "j40", JOBS, CLOSED, status(), 100))
        self.assertFalse(any("stale" in r for r in fresh))

    def test_a_closed_job_is_stale_by_the_closed_record_not_the_open_one(self):
        old = dict(CLOSED, status="stale", age_s=600, why="hostexec: down")
        rows = text(rr.job_lines("a", "h", "j39", JOBS, old, status(), 100))
        self.assertTrue(any(r.startswith("~ stale") and "hostexec: down" in r for r in rows))
        self.assertFalse(any("stale" in r for r in text(rr.job_lines("a", "h", "j40", JOBS, old, status(), 100))))

    def test_a_closed_job_whose_open_list_failed_says_it_may_have_been_reopened(self):
        down = {"status": "failed", "why": "op:jobs: timeout"}
        rows = text(rr.job_lines("a", "h", "j39", down, CLOSED, status(), 100))
        self.assertIn("? open jobs not read: timeout. A reopened job still shows closed here.", rows)
        unread = text(rr.job_lines("a", "h", "j39", None, CLOSED, status(), 100))
        self.assertIn("… open jobs not read yet; a reopened job still shows closed here", unread)
        self.assertFalse(any("open jobs not read" in r for r in text(rr.job_lines("a", "h", "j39", JOBS, CLOSED,
                                                                                   status(), 100))))

    def test_a_non_operators_open_list_line_carries_the_remedy_wrapped_whole(self):
        down = bad("op:jobs", REFUSED.format(s="jobs"))
        for width, ascii_only in ((40, False), (80, False), (200, False), (80, True)):
            lines = rr.job_lines("a", "h", "j39", down, CLOSED, status(), width, ascii_only)
            rows = text(lines)
            i = next(n for n, r in enumerate(rows) if r.startswith("? open jobs not read:"))
            end = rows.index("", i)
            said = " ".join(" ".join(rows[i:end]).split())
            self.assertEqual(said, f"? open jobs not read: {CAUSE}. {REMEDY} A reopened job still shows closed here.")
            self.assertFalse(any(r.endswith("…") for r in rows[i:end]), "wrapped whole, never cut")
            self.assertEqual(style_of(lines, "? open jobs not read"), vr.FAILED)
            self.assertNotIn(TRANSPORT, " ".join(rows))
            self.assertTrue(all(vr.cells(r) <= width for r in rows))

    def test_a_cause_the_stale_line_gives_is_not_said_again_by_the_open_list_line(self):
        old = dict(CLOSED, status="stale", age_s=600, why=REFUSED.format(s="closed_jobs"))
        down = bad("op:jobs", REFUSED.format(s="jobs"))
        for width in (40, 80, 200):
            rows = text(rr.job_lines("a", "h", "j39", down, old, status(), width))
            joined = " ".join(" ".join(rows).split())
            self.assertIn(f"~ stale: the last good value; the fresh read failed: {CAUSE}. {REMEDY}", joined)
            self.assertIn("? open jobs not read (same cause as above). A reopened job still shows closed here.", joined)
            self.assertEqual(joined.count("is not a host operator"), 1, width)
        other = dict(CLOSED, status="stale", age_s=600, why="hostexec: down")
        rows = text(rr.job_lines("a", "h", "j39", down, other, status(), 200))
        self.assertIn(f"? open jobs not read: {CAUSE}. {REMEDY} A reopened job still shows closed here.", rows,
                      "a different cause is said in full")


SUDO = "closed_jobs: hostexec: fabric-jobs on dq as a: sudo: a password is required"


class HostOfACause(unittest.TestCase):
    """Spec 10, revised: #73 review: a cause read through hostexec is its
    host's; job detail names the host once its title no longer does, and
    the PRs view, which names no host, after the agent."""

    def test_job_detail_names_the_host_only_once_the_title_has_dropped_it(self):
        both = bad("hostexec", SUDO)
        wide = text(rr.job_lines("a", "dq", "j77", both, both, status(), 100))
        self.assertTrue(wide[0].startswith("a @ dq · "), wide[0])
        self.assertEqual(wide[1], "not read: sudo: a password is required. It blocks jobs and closed jobs.")
        narrow = text(rr.job_lines("a", "dq", "j77", both, both, status(), 30))
        self.assertNotIn("@ dq", narrow[0])
        self.assertEqual(narrow[1:4], ["not read on dq: sudo: a", "password is required. It",
                                       "blocks jobs and closed jobs."])

    def test_job_detail_stale_and_open_list_lines_name_the_host_off_the_title(self):
        old = dict(CLOSED, status="stale", age_s=600, why=SUDO)
        wide = text(rr.job_lines("a", "dq", "j39", JOBS, old, status(), 100))
        self.assertIn("~ stale: the last good value; the fresh read failed: sudo: a password is required", wide)
        narrow = " ".join(" ".join(text(rr.job_lines("a", "dq", "j39", JOBS, old, status(), 30))).split())
        self.assertIn("~ stale: the last good value; the fresh read failed on dq: sudo: a password is required",
                      narrow)
        down = bad("hostexec", SUDO)
        wide = text(rr.job_lines("a", "dq", "j39", down, CLOSED, status(), 200))
        self.assertIn("? open jobs not read: sudo: a password is required. A reopened job still shows closed here.",
                      wide)
        narrow = " ".join(" ".join(text(rr.job_lines("a", "dq", "j39", down, CLOSED, status(), 40))).split())
        self.assertIn("? open jobs not read on dq: sudo: a password is required.", narrow)

    def test_the_prs_view_names_the_host_after_the_agent_and_for_the_unplaced_list(self):
        why = "prs: hostexec: fabric-pr on dq as a: sudo: a password is required"
        a = vr.Agent("a", "dq", "agent", {"prs": bad("hostexec", why)})
        rows = text(rr.prs_lines([a], bad("hostexec", why), status(), 0, 120, None)[0])
        self.assertIn("  a on dq: not read: sudo: a password is required", rows)
        self.assertIn("  not a placed agent's: not read on dq: sudo: a password is required", rows)
        plain = text(rr.prs_lines([vr.Agent("a", "dq", "agent", {"prs": bad("pr-gate", "down")})], None, status(),
                                  0, 120, None)[0])
        self.assertIn("  a: not read: down", plain, "a cause no hostexec carried names no host")


class JobNoLongerListed(unittest.TestCase):
    """Spec C2 (#83 r2 F10): a job both read lists stop holding keeps its
    last values DIM under one line, title included."""

    def test_line_first_then_every_last_value_dim(self):
        from test_view_render import CLOSED, JOBS
        st = vr.Status(focused=True, fetching=(), now=NOW, oldest=None, from_cache=False)
        lines, _ = rr.job_screen("alice", "h", "j40", JOBS, CLOSED, st, 0, 100, 40, vr.JOB_KEYS, gone="04:30Z")
        texts = [vr.line_text(l) for l in lines]
        self.assertEqual(texts[0].strip(), "j40 is no longer listed by alice's jobs (as of 04:30Z)")
        self.assertEqual({s for _, s in lines[0]}, {vr.WARN})
        body = [l for l in lines[1:-1] if vr.line_text(l).strip()]
        self.assertTrue(body)
        self.assertTrue(all(s == vr.DIM for l in body for _, s in l), [l for l in body if any(s != vr.DIM for _, s in l)][:2])

    def test_no_last_value_draws_only_the_line(self):
        from test_view_render import CLOSED
        st = vr.Status(focused=True, fetching=(), now=NOW, oldest=None, from_cache=False)
        empty = {"status": "ok", "at": "2026-10-09T12:00:00Z", "data": {"jobs": {"jobs": []}}}
        lines, _ = rr.job_screen("alice", "h", "j40", empty, CLOSED, st, 0, 100, 40, vr.JOB_KEYS, gone="04:30Z")
        texts = [vr.line_text(l).strip() for l in lines if vr.line_text(l).strip()]
        self.assertEqual(texts, ["j40 is no longer listed by alice's jobs (as of 04:30Z)", vr.whole(vr.JOB_KEYS)])


if __name__ == "__main__":
    unittest.main()
