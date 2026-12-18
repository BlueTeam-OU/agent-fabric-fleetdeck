"""fabric-view: Fleet Deck's views of the fleet, in herdr plugin panes.

    fabric-view board                 the fleet tab: every placed agent, one
                                      row each; c compare, p plan, P PRs
    fabric-view agent [--agent L]     one agent; the login defaults to the
                                      herdr tab the pane was opened from
    fabric-view agent --agent L --in-tab
                                      the same, in the account tab's agent
                                      pane: it fetches at the first focus
    fabric-view toggle                for a plugin action: the account tab
                                      between its harness and agent screen
    fabric-view prs                   in-flight pull requests by owner
    fabric-view snapshot VIEW …       a view printed as text, read once
                                      (also `fleet-deck snapshot`)
    fabric-view open board|agent|prs  for a plugin action: open that pane
    fabric-view shell                 for a plugin action (prefix+t): the
                                      account's shell for the job shown in
                                      the focused pane (job_shell.py)
    fabric-view shell-pane            that shell's split pane
    fabric-view bind-shell-key [--write]
                                      bind prefix+t to it, only where herdr
                                      shows notices (ui.toast.delivery)

The data is agent-fabric's tools/fabric/fleet.py, imported from the
agent-fabric checkout, never copied (agent-fabric ADR-046). A view reads on
demand: at open it draws what fleet.py's cache holds, with its time, and
fetches; it refreshes each section by its cost class while the pane has
focus (terminal focus reporting, DECSET 1004) and stops when focus leaves;
`r` refetches every section once. A fetch already running when focus
leaves runs to its end (fleet.py's sources are bounded), and starts
nothing after it.

A view only reads. It calls no herdr socket: `server.socket_access =
"outside_panes"` refuses a pane's process, and the agent view takes its
login from HERDR_PLUGIN_CONTEXT_JSON instead. So the agent pane cannot
leave itself: the way back to the harness is the toggle's chord. `open` and
`toggle` are the only herdr calls, and they run as plugin actions, which
herdr places outside the panes.
"""

from __future__ import annotations

import dataclasses
import datetime
import inspect
import json
import os
import queue
import re
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import job_shell
import report_render as rr
import view_render as vr
from deck_tabs import AGENT, HARNESS, PANE_ROLES
# OPENED_FOCUSED: set by `open` for an overlay, which FleetDeck focuses
# before the view can hear it.
from fabric_deck import (BIN, OPENED_FOCUSED, SAFE_LOGIN, VIEW_START, Herdr, at_bare_shell, is_agent_view,
                         is_overlay_view, start_view, view_lock, view_mark, view_title,
                         wait_ready, DeckError)

FOCUS_ON = "\x1b[?1004h"
FOCUS_OFF = "\x1b[?1004l"
TICK_S = 0.25
# How long a paused agent pane sleeps when nothing reaches it: input (a
# focus report, a key) wakes it at once, so this only bounds how late it
# notices a resize it is not drawing for anyway.
PAUSED_S = 5.0
# What a resting agent pane draws. It keys on its own pane's focus, not its
# tab's: it rests whenever it is not the focused pane, and a tab that shows
# every pane (a hand-added pane, a zoom herdr refused) has it visible, and
# resting, while the person works in another pane of that tab.
PAUSED_LINE = "paused: pane not focused"
TOKENS_DAYS = 7
PLUGIN_ID = "fabric.fleet"


# ── where agent-fabric is ───────────────────────────────────────────

def utc_now() -> datetime.datetime:
    """The wall clock every age on screen is measured against, in one place
    so a test pins it: an age asserted against the real clock ("59 d ago")
    breaks a day after it is written."""
    return datetime.datetime.now(datetime.timezone.utc)


def fabric_root(env: dict[str, str], which: Callable[[str], str | None] = shutil.which) -> str | None:
    """AGENT_FABRIC_ROOT, else the checkout the installed `fabric-ctl`
    belongs to (bin/ is a link into it): the same tree whose fleet.py the
    rest of the fleet runs."""
    root = env.get("AGENT_FABRIC_ROOT")
    if root:
        return root
    ctl = which("fabric-ctl")
    if not ctl:
        return None
    return os.path.dirname(os.path.dirname(os.path.realpath(ctl)))


def import_fleet(root: str):
    tools = os.path.join(root, "tools", "fabric")
    if not os.path.isfile(os.path.join(tools, "fleet.py")):
        raise ImportError(f"{tools} has no fleet.py: agent-fabric there predates fabric-fleet")
    sys.path.insert(0, tools)
    import fleet  # noqa: PLC0415 — found only once the root is known
    return fleet


def placements_of(fleet) -> dict:
    """fleet.py's placed agents. Its reader took the engine root until
    agent-fabric ea9eeafc7 (2026-12-13) dropped the parameter, and the
    checkout the views import may be on either side of that commit."""
    try:
        takes_root = bool(inspect.signature(fleet.load_placements).parameters)
    except (TypeError, ValueError):
        takes_root = False
    return fleet.load_placements(fleet.roots.engine_root()) if takes_root else fleet.load_placements()


def context_login(env: dict[str, str]) -> str | None:
    """The agent of the tab the overlay was opened from: the deck labels
    each agent's tab with its login."""
    try:
        ctx = json.loads(env.get("HERDR_PLUGIN_CONTEXT_JSON") or "{}")
    except ValueError:
        return None
    label = ctx.get("tab_label") if isinstance(ctx, dict) else None
    return label.strip() if isinstance(label, str) and label.strip() else None


# ── input ───────────────────────────────────────────────────────────

FOCUS_IN = "focus-in"
FOCUS_OUT = "focus-out"
UP, DOWN, PAGE_UP, PAGE_DOWN, HOME, END = "up", "down", "page-up", "page-down", "home", "end"
LEFT, RIGHT = "left", "right"
ENTER, ESCAPE, BACK = "enter", "escape", "back"

SEQUENCES = {
    b"\x1b[I": FOCUS_IN, b"\x1b[O": FOCUS_OUT,
    b"\x1b[A": UP, b"\x1bOA": UP, b"\x1b[B": DOWN, b"\x1bOB": DOWN,
    b"\x1b[C": RIGHT, b"\x1bOC": RIGHT, b"\x1b[D": LEFT, b"\x1bOD": LEFT,
    b"\x1b[5~": PAGE_UP, b"\x1b[6~": PAGE_DOWN,
    b"\x1b[H": HOME, b"\x1bOH": HOME, b"\x1b[1~": HOME,
    b"\x1b[F": END, b"\x1bOF": END, b"\x1b[4~": END,
}
SINGLE = {b"\r": ENTER, b"\n": ENTER, b"\x7f": BACK, b"\x08": BACK, b"\x03": "q"}


def parse_input(buf: bytes, final: bool) -> tuple[list[str], bytes]:
    """Events from raw terminal bytes, and the bytes of an unfinished escape
    sequence to keep for the next read. `final` (no more bytes came) makes a
    lone ESC the Escape key. An unknown sequence is dropped whole, so its
    letters never act as keys."""
    events: list[str] = []
    i = 0
    while i < len(buf):
        b = buf[i:i + 1]
        if b != b"\x1b":
            events.append(SINGLE.get(b, b.decode("latin-1")))
            i += 1
            continue
        rest = buf[i:]
        if len(rest) == 1:
            if final:
                events.append(ESCAPE)
                i += 1
                continue
            return events, rest
        if rest[1:2] not in (b"[", b"O"):
            events.append(ESCAPE)   # ESC then a key: Escape, and the key next
            i += 1
            continue
        end = 2
        while end < len(rest) and not (0x40 <= rest[end] <= 0x7e):
            end += 1
        if end >= len(rest):
            if final:
                return events, b""
            return events, rest
        seq = rest[: end + 1]
        if seq in SEQUENCES:
            events.append(SEQUENCES[seq])
        i += end + 1
    return events, b""


# ── fetching ────────────────────────────────────────────────────────

@dataclass
class Refresher:
    """Which sections to fetch, and when: each section once at open,
    whatever the focus; then again once its TTL has passed since its last
    fetch ended, and only while focused. Pure: the clock and the starting
    are the caller's."""
    ttl: dict[str, float]
    finished: dict[str, float] = field(default_factory=dict)
    running: set[str] = field(default_factory=set)
    # Even the first fetch waits for focus: the agent pane of every account
    # tab starts with the deck, and one look per tab would be the fleet
    # fetched N times at once, for screens nobody sees.
    lazy: bool = False

    def due(self, now: float, focused: bool | None) -> list[str]:
        if self.lazy and focused is not True:
            return []
        return [s for s, ttl in self.ttl.items()
                if s not in self.running
                and (s not in self.finished or (focused is True and now - self.finished[s] >= ttl))]

    def refetch(self) -> list[str]:
        """`r`: every section not already being read."""
        return [s for s in self.ttl if s not in self.running]

    def started(self, section: str) -> None:
        self.running.add(section)

    def ended(self, section: str, now: float) -> None:
        self.running.discard(section)
        self.finished[section] = now


@dataclass
class Result:
    section: str
    records: dict[str, dict]      # login -> record
    why: str | None = None         # the whole fetch failed (fleet refused)
    asker: object = None           # the view whose fetch this was
    # Other records the same answer carried: {section: {key: record}}.
    extra: dict[str, dict[str, dict]] = field(default_factory=dict)


# The store's key for a record of the whole fleet rather than of one agent.
FLEET = ""
# Sections fleet.py answers once for the fleet, at the document's top level:
# a plan's steps belong to many agents, and to some not placed here.
FLEET_WIDE = frozenset({"plans"})
# The pull requests whose owner is no placed agent: one record, which fleet.py
# sends with any answer for `prs`.
UNPLACED = "prs_unplaced"


class Store:
    """The records a view shows, cached or fetched, per section and login."""

    def __init__(self) -> None:
        self.records: dict[str, dict[str, dict]] = {}
        self.fetched = False
        # login -> the read time (`at`) of the first proc record that found
        # no inbox watch, since the watch was last seen: how long it has
        # been missing, as far as this view has read.
        self.watch_missing: dict[str, str] = {}

    def put(self, section: str, records: dict[str, dict], fetched: bool = True) -> None:
        """Records to show. Only a fetched proc read times a missing watch:
        fleet.py's cache, put at open, may be days old, and the watch may
        have run any number of times since it was written."""
        self.records.setdefault(section, {}).update(records)
        if section == "proc" and fetched:
            for login, rec in records.items():
                running = inbox_watch(rec)
                if running is False and vr.parse_utc(rec.get("at")) is not None:
                    self.watch_missing.setdefault(login, rec["at"])
                elif running is True:
                    self.watch_missing.pop(login, None)

    def get(self, section: str, login: str) -> dict | None:
        return self.records.get(section, {}).get(login)


def cached_records(fleet, section: str, env: dict[str, str]) -> dict[str, dict]:
    """fleet.py's cache as it is, however old: drawn at open with its own
    `at`, so a person sees the last answer before the first fetch ends."""
    directory, _ = fleet.cache_dir(env)
    days = TOKENS_DAYS if section == "tokens" else None
    name = fleet.cache_name(type("Q", (), {"days": days})(), fleet.SECTIONS[section])
    return {login: e["record"] for login, e in fleet.cache_read(directory, name).items()}


class Fetcher:
    """Runs fleet.fetch for one section in a thread, results to a queue."""

    def __init__(self, fleet, agent: str | None, results: "queue.Queue[Result]", asker: object) -> None:
        self.fleet = fleet
        self.agent = agent
        self.results = results
        self.asker = asker

    def start(self, section: str, force: bool) -> None:
        threading.Thread(target=self._run, args=(section, force), daemon=True).start()

    def _run(self, section: str, force: bool) -> None:
        days = TOKENS_DAYS if section == "tokens" else None
        try:
            doc = self.fleet.fetch([section], self.agent, 0 if force else None, days=days)
            records, why, extra = answer_of(doc, section)
            self.results.put(Result(section, records, why, self.asker, extra))
        except Exception as e:  # noqa: BLE001 — a refusal is shown as that section's failure, never a crash
            self.results.put(Result(section, {}, f"{type(e).__name__}: {e}", self.asker))


def answer_of(doc: dict, section: str) -> tuple[dict[str, dict], str | None, dict[str, dict[str, dict]]]:
    """(records, why, extra) of fleet.py's document for one section."""
    if section in FLEET_WIDE:
        rec = doc.get(section)
        if not isinstance(rec, dict):
            return {}, f"fleet.py's answer has no {section}", {}
        return {FLEET: rec}, None, {}
    records = {a["login"]: a["sections"][section] for a in doc["agents"]}
    extra = {}
    if section == "prs":
        # An answer without it comes from a fleet.py that does not list
        # them: said, so their absence never reads as none in flight.
        extra[UNPLACED] = {FLEET: doc[UNPLACED] if isinstance(doc.get(UNPLACED), dict) else {
            "status": "failed", "src": "fleet", "at": doc.get("at"),
            "why": "agent-fabric's fleet.py here does not list them (no prs_unplaced)"}}
    return records, None, extra


# ── a job's worktree (spec C1, C2) ──────────────────────────────────
#
# Asked per job, never through fleet.fetch(["worktrees"]): fleet.py's
# section asks every job of the account one after another, the rows out
# of sight included, where C1 wants only the rows in sight, all out at
# once, so a slow row delays only itself (C.1a).

# fleet.py's `worktrees` section's ctl wait and TTL where its checkout has
# no such section (before agent-fabric 47e13baea): COST_CLASSES C2's first
# number, and that section's TTL there. Its own values win when it has one.
WORKTREE_WAIT_FALLBACK_S = 30.0
WORKTREE_TTL_FALLBACK_S = 60.0
# How long past its wait an ask's fabric-ctl is left to end on its own
# before it is killed. The row reads `?` at the wait whatever the process
# does: this only bounds the process.
WORKTREE_KILL_AFTER_S = 5.0


@dataclass
class WorktreeAnswer:
    """One ask's answer, through the views' results queue."""
    login: str
    job: str
    read: vr.WorktreeRead
    token: int
    at: float                     # the asker's clock when it came
    # The wall clock then, as a record's `at`: the reading's age on the
    # status line (vr.with_readings).
    wall: str | None = None


@dataclass
class WorktreeAsk:
    token: int
    asked: float
    # The last answer kept for the row, and when it came: drawn while a
    # re-ask is out, so a refresh never blanks a known state to `…`.
    read: vr.WorktreeRead | None = None
    answered: float | None = None
    out: bool = True
    # `r` made it due: asked at the next look, its reading and its age
    # untouched until the answer, so pressing `r` never ages what is shown.
    due: bool = False


def ctl_path(env: dict[str, str]) -> str:
    root = fabric_root(env)
    return os.path.join(root, "bin", "fabric-ctl") if root else "fabric-ctl"


def ask_worktree(login: str, job: str, wait_s: float, ctl: str | None = None) -> vr.WorktreeRead:
    """`fabric-ctl <login> worktree <job> --json --timeout <W>`, read as
    fleet.py's worktrees_read reads its row: the row whose account is the
    login, `ok` when the control agent replied, the op's answer under
    `worktree`."""
    argv = [ctl or ctl_path(dict(os.environ)), login, "worktree", job, "--json", "--timeout", f"{wait_s:g}"]
    try:
        # Its own process group, so the kill below reaches what fabric-ctl
        # started too: a child left holding the pipes would hold this read.
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, encoding="utf-8", errors="replace", start_new_session=True)
    except OSError as e:
        return vr.WorktreeRead(why=f"fabric-ctl could not run: {e.strerror or e}")
    try:
        out, err = p.communicate(timeout=wait_s + WORKTREE_KILL_AFTER_S)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.communicate()
        return vr.WorktreeRead(why=f"fabric-ctl did not answer within {wait_s:g} s")
    rows = []
    for ln in out.splitlines():
        try:
            row = json.loads(ln)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("account") == login:
            rows.append(row)
    if not rows:
        last = next((ln.strip() for ln in reversed(err.splitlines()) if ln.strip()), "")
        return vr.WorktreeRead(why=f"fabric-ctl worktree: {last[:200] or f'exit {p.returncode}, no row'}")
    row = rows[0]
    if row.get("status") != "ok":
        return vr.WorktreeRead(why=f"the control agent did not answer: {row.get('status') or 'no status'}")
    if "worktree" not in row:
        return vr.WorktreeRead(why="the control agent answered without a worktree result "
                                   "(an agentd that does not know the op)")
    return vr.WorktreeRead(reply=row["worktree"])


class Worktrees:
    """The `worktree` asks of the views: one per (login, job), each in its
    own thread, none waiting on another, answers through the results
    queue. An ask unanswered at its wait is failed by this clock, whatever
    its thread is still doing, so a hung fabric-ctl never holds a row at
    `…`. `ask`, `clock` and `wall` are the tests' to replace."""

    def __init__(self, fleet, results: queue.Queue, ask: Callable[[str, str, float], vr.WorktreeRead] | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], datetime.datetime] | None = None) -> None:
        spec = getattr(fleet, "SECTIONS", {}).get("worktrees")
        self.wait_s = float(getattr(spec, "ctl_s", WORKTREE_WAIT_FALLBACK_S)) if spec else WORKTREE_WAIT_FALLBACK_S
        self.ttl = float(getattr(spec, "ttl", WORKTREE_TTL_FALLBACK_S)) if spec else WORKTREE_TTL_FALLBACK_S
        self.results = results
        self.ask = ask or ask_worktree
        self.clock = clock
        # Looked up at each answer, so a test that pins utc_now pins this.
        self.wall = wall or (lambda: utc_now())
        self.asks: dict[tuple[str, str], WorktreeAsk] = {}
        self.tokens = 0

    def want(self, login: str, jobs: list[str], focused: bool | None) -> None:
        """Ask for each job not asked yet, and again for one whose answer
        is older than the TTL or that `r` made due, only while the pane is
        focused: a resting pane refreshes nothing, as no other section does."""
        now = self.clock()
        for job in jobs:
            a = self.asks.get((login, job))
            if a is None or (not a.out and focused is True and a.answered is not None
                             and (a.due or now - a.answered >= self.ttl)):
                self.start(login, job, now)

    def start(self, login: str, job: str, now: float) -> None:
        self.tokens += 1
        old = self.asks.get((login, job))
        self.asks[(login, job)] = WorktreeAsk(self.tokens, now, old.read if old else None,
                                              old.answered if old else None)
        threading.Thread(target=self._run, args=(login, job, self.tokens), daemon=True).start()

    def _run(self, login: str, job: str, token: int) -> None:
        try:
            read = self.ask(login, job, self.wait_s)
        except Exception as e:  # noqa: BLE001 — an ask that throws is that row's failure, never a crash
            read = vr.WorktreeRead(why=f"{type(e).__name__}: {e}")
        if not isinstance(read, vr.WorktreeRead):
            read = vr.WorktreeRead(why="the ask gave no answer")
        at = self.clock()
        wall = self.wall().astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.results.put(WorktreeAnswer(login, job, read, token, at, wall))

    def take(self, answer: WorktreeAnswer) -> None:
        a = self.asks.get((answer.login, answer.job))
        if a is None or a.token != answer.token or not a.out:
            return
        if answer.at - a.asked >= self.wait_s:
            # Came after the row was drawn failed: kept failed, so a row
            # never turns from `?` to a state the person was told is unread.
            self.expire(a, a.asked + self.wait_s)
            return
        a.read, a.answered, a.out = dataclasses.replace(answer.read, at=answer.wall), answer.at, False

    def expire(self, a: WorktreeAsk, at: float) -> None:
        a.read = vr.WorktreeRead(why=f"no answer within {self.wait_s:g} s")
        a.answered, a.out = at, False

    def settle(self) -> None:
        """Fail each ask its wait has passed: the TTL counts from then."""
        now = self.clock()
        for a in self.asks.values():
            if a.out and now - a.asked >= self.wait_s:
                self.expire(a, a.asked + self.wait_s)

    def pending(self) -> bool:
        self.settle()
        return any(a.out for a in self.asks.values())

    def next_deadline(self) -> float | None:
        out = [a.asked + self.wait_s for a in self.asks.values() if a.out]
        return min(out) if out else None

    def refetch(self, login: str) -> None:
        """`r`: each answered row of the login is due again, so the next
        look asks the ones shown at once rather than after the TTL."""
        for (who, _), a in self.asks.items():
            if who == login and not a.out:
                a.due = True

    def reads(self, login: str) -> dict[str, vr.WorktreeRead]:
        """{job: its last answer} for a login; a job asked and never
        answered is absent, drawn `…`."""
        self.settle()
        return {job: a.read for (who, job), a in self.asks.items() if who == login and a.read is not None}


def asked_jobs(jobs_rec: dict | None, ids: list[str]) -> list[str]:
    """Of these job ids, those of open jobs whose record names a worktree:
    the only ones the op answers for. A closed-only job is never asked,
    nor one whose id is no job id (vr.job_id)."""
    asked = {vr.job_id(j) for j in vr.open_jobs(vr.ok_data(jobs_rec)) if vr.worktree_asked(j)}
    return [i for i in ids if isinstance(i, str) and i in asked]


# ── the views ───────────────────────────────────────────────────────

class View:
    """One screen: its sections, its refresher, its fetcher."""

    def __init__(self, fleet, sections: tuple[str, ...], agent: str | None, store: Store,
                 results: "queue.Queue[Result]", lazy: bool = False) -> None:
        self.sections = sections
        self.agent = agent
        self.store = store
        # A derived section is told here from the records its inputs' own
        # fetches bring (derive), never fetched: fleet.py gives it no TTL
        # and no cache, so a refresher would ask for it on every tick.
        self.refresher = Refresher({s: fleet.SECTIONS[s].ttl for s in sections
                                    if s in fleet.SECTIONS and not derived(fleet, s)}, lazy=lazy)
        self.fetcher = Fetcher(fleet, agent, results, self)
        # A section this agent-fabric's fleet.py does not serve yet is said,
        # never asked for: the view runs against whatever checkout is there.
        self.whys: dict[str, str] = {s: f"agent-fabric's fleet.py here serves no {s} section yet"
                                     for s in sections if s not in fleet.SECTIONS
                                     or (derived(fleet, s) and s not in DERIVE)}
        self.fleet = fleet
        # Read once and printed (`snapshot`): its status line says so, and
        # it marks no row selected.
        self.snapshot = False

    def tick(self, focused: bool | None) -> None:
        for s in self.refresher.due(time.monotonic(), focused):
            self.refresher.started(s)
            self.fetcher.start(s, force=False)

    def refetch(self) -> None:
        for s in self.refresher.refetch():
            self.refresher.started(s)
            self.fetcher.start(s, force=True)

    def busy(self) -> bool:
        """A fetch of this view's is still running: its answer is waited for."""
        return bool(self.refresher.running)

    def owns(self, result: Result) -> bool:
        return result.asker is self

    def take(self, result: Result) -> None:
        self.refresher.ended(result.section, time.monotonic())
        if result.why:
            self.whys[result.section] = result.why
        else:
            self.whys.pop(result.section, None)


def inbox_watch(rec: dict | None) -> bool | None:
    """fleet.py's proc `inbox_watch`: True, False, or None where it is not
    reported (a fleet.py from before it, a stale or failed read, null)."""
    if not isinstance(rec, dict) or rec.get("status") != "ok":
        return None
    value = (vr.ok_data(rec) or {}).get("inbox_watch")
    return value if isinstance(value, bool) else None


def watch_of(proc: dict | None, missing_since: str | None) -> dict | None:
    """The `watch` record the views draw: the proc read's answer and, when
    missing, since when. None while proc is unread."""
    if proc is None:
        return None
    running = inbox_watch(proc)
    return {"status": "ok", "src": "derived:proc", "at": proc.get("at"),
            "data": {"running": running, "missing_since": missing_since if running is False else None}}


def derived(fleet, section: str) -> bool:
    spec = fleet.SECTIONS.get(section)
    return bool(getattr(spec, "derives", ()))


def attention_of(fleet, recs: dict[str, dict | None], now: float) -> dict | None:
    """fleet.py's own attention record, told from the states and jobs
    records this view holds (fleet.attention_record: imported, never
    copied, so the board and fabric-fleet --json cannot disagree). None
    while either is unread: not known yet, never "nothing waits"."""
    states, jobs = recs.get("states"), recs.get("jobs")
    if states is None or jobs is None:
        return None
    try:
        return fleet.attention_record(states, jobs, now)
    except Exception as e:  # noqa: BLE001 — a record fleet.py cannot read is that agent's failure, never a crash
        return {"status": "failed", "src": "fleet", "at": None, "why": f"{type(e).__name__}: {e}"}


# The derived sections this view can tell, and the fleet.py reader for each.
DERIVE: dict[str, Callable] = {"attention": attention_of}


def agents_of(placements, store: Store, sections: tuple[str, ...], whys: dict[str, str],
              fleet=None) -> list[vr.Agent]:
    out = []
    now = utc_now().timestamp()
    for login, a in placements.items():
        recs = {}
        for s in sections:
            rec = store.get(s, login)
            if s in whys:
                # The last fetch of the whole section failed: an older
                # record drawn as current would hide it.
                rec = {"status": "failed", "src": "fleet", "at": None, "why": whys[s]}
            recs[s] = rec
        for s, reader in DERIVE.items():
            if s in sections and s not in whys and fleet is not None:
                recs[s] = reader(fleet, recs, now)
        if "proc" in sections:
            recs["watch"] = watch_of(recs.get("proc"), store.watch_missing.get(login))
        out.append(vr.Agent(login, a.host, a.kind, recs))
    return out


def status(view: View, agents: list[vr.Agent], focused: bool, store: Store,
           sections: tuple[str, ...] | None = None) -> vr.Status:
    """The status of the view's sections, or of `sections` among them."""
    sections = view.sections if sections is None else tuple(s for s in sections if s in view.sections)
    records = [r for a in agents for s, r in a.sections.items() if s in sections]
    return vr.Status(focused=focused, fetching=tuple(s for s in sections if s in view.refresher.running),
                     now=utc_now(), oldest=vr.oldest_at(records),
                     from_cache=not store.fetched, snapshot=view.snapshot)


# ── the terminal ────────────────────────────────────────────────────

class Painter:
    def __init__(self, curses, screen) -> None:
        self.curses = curses
        self.screen = screen
        c = curses
        self.attrs = {vr.NORMAL: c.A_NORMAL, vr.DIM: c.A_DIM, vr.BOLD: c.A_BOLD,
                      vr.SELECTED: c.A_REVERSE, vr.FAILED: c.A_BOLD, vr.WARN: c.A_BOLD,
                      vr.NEEDS: c.A_BOLD, vr.WAITING: c.A_NORMAL}
        if c.has_colors() and not os.environ.get("NO_COLOR"):
            c.start_color()
            c.use_default_colors()
            c.init_pair(1, c.COLOR_RED, -1)
            c.init_pair(2, c.COLOR_YELLOW, -1)
            c.init_pair(3, c.COLOR_MAGENTA, -1)
            c.init_pair(4, c.COLOR_CYAN, -1)
            self.attrs[vr.FAILED] = c.color_pair(1)
            self.attrs[vr.WARN] = c.color_pair(2)
            # Not red or yellow, which mean failed and stale here: wanted is
            # neither. Bold too, so it stands out where hues are hard to tell.
            self.attrs[vr.NEEDS] = c.color_pair(3) | c.A_BOLD
            self.attrs[vr.WAITING] = c.color_pair(4)

    def paint(self, lines: list[vr.Line]) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()
        for y, line in enumerate(lines[:height]):
            x = 0
            # The last row gets every cell: a footer is sized to the pane's
            # width (spec section 8), and one cell less cut `? keys` to
            # `? ke…` wherever the footer filled the row (#93 r1 F1). curses
            # writes the bottom-right cell without scrolling (ncurses turns
            # autowrap off around it, checked in a pty) and then raises,
            # since the cursor cannot move past it; the text is on screen.
            for part, style in vr.fit_line(line, width):
                try:
                    self.screen.addstr(y, x, part, self.attrs.get(style, 0))
                except (self.curses.error, UnicodeEncodeError):
                    pass   # the corner's raise, or a cell the terminal cannot take: never a crash
                x += vr.cells(part)
        self.screen.refresh()


# The fleet tab's screens, and the PRs popup's one.
BOARD, COMPARE, PLAN, PRS = "board", "compare", "plan", "prs"
SCREEN_SECTIONS = {BOARD: vr.BOARD_SECTIONS, COMPARE: rr.COMPARE_SECTIONS, PLAN: ("plans",), PRS: ("prs",)}
SCREEN_KEYS = {"b": BOARD, "c": COMPARE, "p": PLAN, "P": PRS}
QUIT, OPEN_AGENT, REFETCH = "quit", "open-agent", "refetch"


@dataclass
class Nav:
    """Where a person is in a fleet pane, moved by keys. Pure: the loop
    draws what it says and does what `key` returns. `back` is the screen Esc
    returns to from the PRs screen; None where PRs is the pane itself (the
    popup), so Esc closes it as any overlay."""
    screen: str
    metric: int = 0
    selected: int = 0
    scroll: int = 0
    back: str | None = None
    # The board: the rows as last drawn, and the agent selected among them.
    # The selection follows the agent, not the row, when the order changes.
    rows: list[vr.Agent] = field(default_factory=list)
    login: str | None = None
    needs_first: bool = True
    compact: bool = False
    notice: str | None = None
    # `?`'s list of this screen's keys is shown over the screen, which
    # keeps its scroll and selection beneath it (F16).
    help: bool = False

    def place(self, rows: list[vr.Agent]) -> None:
        """The board's rows in the order drawn: the selection stays on its
        agent wherever that agent now is."""
        self.rows = rows
        logins = [a.login for a in rows]
        if self.login in logins:
            self.selected = logins.index(self.login)
        self.selected = max(0, min(self.selected, len(rows) - 1))
        self.login = logins[self.selected] if rows else None

    def go(self, screen: str) -> None:
        if screen == self.screen:
            return
        self.back = self.screen if screen == PRS else None
        self.screen, self.scroll = screen, 0

    def key(self, ev: str, rows: int, page: int) -> str | None:
        # Any key closes the help, and does nothing else: a person pressing
        # q or Esc to leave it must not leave the screen too.
        if self.help:
            self.help = False
            return None
        if ev == "?":
            self.help = True
            return None
        self.notice = None
        if ev in ("q", "Q"):
            return QUIT
        if ev == "r":
            return REFETCH
        if self.screen == PRS and ev in (ESCAPE, BACK):
            if self.back is None:
                return QUIT
            self.screen, self.scroll, self.back = self.back, 0, None
            return None
        # The popup is PRs alone; in the fleet tab every screen is a key away.
        if ev in SCREEN_KEYS and (self.screen != PRS or self.back is not None):
            self.go(SCREEN_KEYS[ev])
            return None
        if self.screen == BOARD:
            if ev == ENTER and rows:
                return OPEN_AGENT
            if ev == "s":
                self.needs_first = not self.needs_first
                return None
            if ev == "v":
                self.compact = not self.compact
                return None
            if ev in ("n", "N"):
                found = vr.next_needing(self.rows, self.selected, 1 if ev == "n" else -1) if self.rows else None
                if found is None:
                    self.notice = vr.none_needing(self.rows)
                else:
                    self.selected = found
            else:
                self.selected = max(0, min(move(self.selected, ev, page, rows - 1), max(0, rows - 1)))
            if self.rows:
                self.login = self.rows[min(self.selected, len(self.rows) - 1)].login
            return None
        if self.screen == COMPARE:
            n = len(rr.METRICS)
            if ev in (RIGHT, "l", "\t"):
                self.metric = (self.metric + 1) % n
            elif ev in (LEFT, "h"):
                self.metric = (self.metric - 1) % n
            elif len(ev) == 1 and ev.isdigit() and 1 <= int(ev) <= n:
                self.metric = int(ev) - 1
            else:
                self.scroll = move(self.scroll, ev, page, 1 << 16)
            return None
        self.scroll = move(self.scroll, ev, page, 1 << 16)
        return None


# The agent view's three contexts (spec C4).
FROM_BOARD, OVERLAY, IN_TAB = "from-board", "overlay", "in-tab"
BACK_TO_BOARD = "back-to-board"


# The levels below the agent view (C4). PR detail (C3) is the next: a
# level pushed from a PR line, kind and id beside JOB's, and popped by the
# same Esc.
JOB = "job"


@dataclass
class Level:
    kind: str
    ident: str
    scroll: int = 0
    # A job level's last (jobs, closed_jobs) records that held its job:
    # kept so a job that leaves both lists is drawn from them (spec C2).
    last: tuple | None = None


@dataclass
class AgentNav:
    """Where a person is in the agent view, moved by keys. Pure, like Nav:
    the loop does what `key` returns, and tells `place` the job rows each
    time it lays the view out."""
    context: str
    scroll: int = 0
    help: bool = False
    # Item D's key, named on job detail only when the operator's config
    # binds it (job_shell.bound_key): a key the footer names must work.
    shell_key: str | None = None
    # C1: the job rows as last laid out, (body line, job id) in drawn
    # order, and the body's length and the lines of it in sight then.
    # None until the first layout: nothing is known to clamp a scroll to.
    rows: list[tuple[int, str]] = field(default_factory=list)
    # The lines each row takes, in rows' order: a row with C1's second
    # line is two. Selection keys on a row's first line; sight and the
    # worktree asks on all of it.
    spans: list[int] = field(default_factory=list)
    room: int = 1
    length: int | None = None
    # The selection is the job id, kept with its index: the id follows a
    # job that moves section (F10), the index stands in when it leaves
    # (F11), and one id in two lists marks one row only.
    job: str | None = None
    index: int = 0
    # F9's first-open default holds until the open jobs list has answered
    # or the person has moved: closed jobs read first would otherwise pin
    # it to a closed row. Ended any earlier, it would stop F10 following
    # a job the person never moved to.
    settled: bool = False
    # C4's depth: the screens opened over the agent view, innermost last.
    # Each keeps its own scroll, and the agent view's stays as it was.
    depth: list[Level] = field(default_factory=list)
    # Going back reveals the row that was opened: it may have moved
    # section while its detail was shown (F12 with F10).
    reveal_next: bool = False
    # The job rows whose worktree readings made the status line's age older
    # than the sections', as agent_screen last counted them: on a pane with
    # no fixed point they are in sight only in the first layout, and are
    # asked with the rows drawn, or the age they set would never be
    # refreshed.
    counted: list[str] = field(default_factory=list)

    @property
    def detail(self) -> str | None:
        """The job whose detail is shown, if that is the screen."""
        return self.depth[-1].ident if self.depth and self.depth[-1].kind == JOB else None

    def place(self, rows: list[tuple[int, str]], room: int, length: int, open_read: bool = True,
              spans: list[int] | None = None) -> None:
        """The job rows as laid out; `open_read` says the open jobs list
        has answered, so the rows are as many as there will be."""
        self.rows, self.room, self.length = rows, max(1, room), length
        self.spans = list(spans) if spans is not None and len(spans) == len(rows) else [1] * len(rows)
        ids = [job for _, job in rows]
        if not ids:
            self.job = None
            return
        if not self.settled:
            self.index, self.settled = 0, open_read
        elif not (self.index < len(ids) and ids[self.index] == self.job):
            self.index = ids.index(self.job) if self.job in ids else min(self.index, len(ids) - 1)
        self.job = ids[self.index]
        if self.reveal_next:
            self.reveal_next = False
            self.scroll = min(self.scroll, self.last_scroll())
            self.reveal()

    def selected_row(self) -> int | None:
        return self.rows[self.index][0] if self.job is not None else None

    def in_sight(self) -> list[int]:
        """The indexes of the job rows in sight at the current scroll."""
        return [i for i, (at, _) in enumerate(self.rows) if self.scroll <= at < self.scroll + self.room]

    def drawn(self) -> list[int]:
        """The indexes of the job rows with any line in sight: a row whose
        second line alone shows is read too."""
        return [i for i, (at, _) in enumerate(self.rows)
                if at < self.scroll + self.room and at + self.spans[i] > self.scroll]

    def last_scroll(self) -> int:
        return 1 << 16 if self.length is None else max(0, self.length - self.room)

    def reveal(self) -> None:
        at = self.rows[self.index][0]
        # The whole row where the room holds it, its first line always.
        end = at + min(self.spans[self.index] if self.index < len(self.spans) else 1, self.room)
        if at < self.scroll:
            self.scroll = at
        elif end > self.scroll + self.room:
            self.scroll = end - self.room

    def step(self, d: int) -> None:
        """↑/↓ among job rows (C1, R3): the next row from a selection in
        sight; from one a page scroll left out of sight, the first (↓) or
        last (↑) row in sight, so the view never jumps back to it; with
        none in sight, a line."""
        sight = self.in_sight()
        if self.job is not None and self.index in sight:
            nxt = self.index + d
            if 0 <= nxt < len(self.rows):
                self.index, self.job, self.settled = nxt, self.rows[nxt][1], True
                self.reveal()
                return
            # Past the first or the last job row, a line: what lies above
            # and below the job sections stays a key away.
        elif sight:
            self.index = sight[0] if d > 0 else sight[-1]
            self.job, self.settled = self.rows[self.index][1], True
            return
        self.scroll = max(0, min(self.scroll + d, self.last_scroll()))

    def key(self, ev: str, page: int) -> str | None:
        if self.help:
            # Closing the help is all a key does here: Esc in the account
            # tab's pane, q on the overlay, are not the screen's.
            self.help = False
            return None
        if ev == "?":
            self.help = True
            return None
        if ev == "r":
            return REFETCH
        if self.depth:
            return self.deeper_key(ev, page)
        if self.context == IN_TAB and ev in ("q", "Q", ESCAPE):
            # Nothing to close: ended, the pane would be a bare shell where
            # the agent's screen was. The chord leaves it.
            return None
        if ev in ("q", "Q") or (ev == ESCAPE and self.context == OVERLAY):
            return QUIT
        if ev in (ESCAPE, BACK, "h") and self.context == FROM_BOARD:
            return BACK_TO_BOARD
        if ev in (UP, DOWN, "k", "j") and self.rows:
            self.step(-1 if ev in (UP, "k") else 1)
            return None
        if ev == ENTER:
            # Only a selection the person can see: Enter on a row a page
            # key has scrolled away would open a job not on screen.
            if self.job is not None and self.index in self.in_sight():
                self.depth.append(Level(JOB, self.job))
                self.settled = True
            return None
        # A page key scrolls and leaves the selection where it is (R3), so
        # it may leave it out of sight.
        self.scroll = min(move(self.scroll, ev, page, 1 << 16), self.last_scroll())
        return None

    def deeper_key(self, ev: str, page: int) -> str | None:
        """A key on a screen opened over the agent view: Esc and Backspace
        go back one level in every context (C4), and `q` closes the pane
        where it does at the top."""
        if ev in (ESCAPE, BACK):
            level = self.depth.pop()
            if level.kind == JOB and not self.depth:
                self.job, self.settled, self.reveal_next = level.ident, True, True
            return None
        if ev in ("q", "Q"):
            return None if self.context == IN_TAB else QUIT
        level = self.depth[-1]
        level.scroll = move(level.scroll, ev, page, 1 << 16)
        return None

    def keys(self) -> vr.Footer:
        if self.depth and self.shell_key:
            return vr.job_shell_keys(self.shell_key, self.context == IN_TAB)
        if self.depth:
            return vr.JOB_TAB_KEYS if self.context == IN_TAB else vr.JOB_KEYS
        if self.rows:
            return {IN_TAB: vr.TAB_JOB_KEYS, OVERLAY: vr.OVERLAY_JOB_KEYS}.get(self.context, vr.AGENT_JOB_KEYS)
        return {IN_TAB: vr.TAB_KEYS, OVERLAY: vr.OVERLAY_KEYS}.get(self.context, vr.AGENT_KEYS)

    def help_keys(self) -> tuple:
        if self.depth:
            keys = vr.JOB_TAB_HELP if self.context == IN_TAB else vr.JOB_HELP
            return (*keys[:-1], vr.shell_help(self.shell_key), keys[-1]) if self.shell_key else keys
        keys = {IN_TAB: vr.TAB_HELP, OVERLAY: vr.OVERLAY_HELP}.get(self.context, vr.AGENT_HELP)
        # The context's own keys after the arrows' lines are the same either way.
        return (*vr.JOB_SELECT_HELP, *keys[len(vr.SCROLL_HELP):]) if self.rows else keys


class HandOver:
    """Item D's hand-over (job_shell): kept while a job's detail is the
    pane's screen, renewed when the pane gains focus, removed when the
    screen leaves it and when the view ends. Keyed on depth, not on what
    is drawn: a resting pane or `?` over the detail still shows that job,
    and `prefix+t` moves the focus away right after it is pressed (F17)."""

    def __init__(self, env, write: Callable = job_shell.write_selection,
                 remove: Callable = job_shell.remove_selection) -> None:
        self.env, self.write, self.remove = env, write, remove
        self.kept: tuple[str, str] | None = None

    def keep(self, wanted: tuple[str, str] | None, focus_in: bool = False) -> None:
        if wanted is not None and (wanted != self.kept or focus_in):
            # A write that fails leaves no file: the action then says no job
            # is open, and the next focus tries again.
            self.write(self.env, *wanted)
        elif wanted is None and self.kept is not None:
            self.remove(self.env)
        self.kept = wanted

    def close(self) -> None:
        # Whatever was kept: remove_selection takes only this process's file.
        self.remove(self.env)
        self.kept = None


def exit_on_signals() -> None:
    """SIGTERM and SIGHUP end the view through sys.exit, so `run`'s finally
    removes the hand-over. herdr closes a pane with SIGHUP first
    (src/pane.rs shutdown_pane_processes), and Python's default for it
    ends the process without running a finally."""
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(0))


def run(curses, screen, fleet, mode: str, login: str | None, in_tab: bool = False) -> int:
    """The view in its pane, its hand-over removed however it ends: a
    return, `q`, SIGTERM or SIGHUP (exit_on_signals), or an exception."""
    handover = HandOver(os.environ)
    try:
        return _run(curses, screen, fleet, mode, login, in_tab, handover)
    finally:
        handover.close()


def _run(curses, screen, fleet, mode: str, login: str | None, in_tab: bool, handover: HandOver) -> int:
    curses.curs_set(0)
    curses.raw()
    curses.noecho()
    # In the tab, the title after focus reporting: its sign, read from
    # outside, that a focus change now reaches it (fabric_deck.start_view).
    title = in_tab_title(login, os.environ) if in_tab else None
    sys.stdout.write(FOCUS_ON + (f"\x1b]2;{title}\x07" if title else ""))
    sys.stdout.flush()
    painter = Painter(curses, screen)
    ascii_only = "utf" not in (sys.stdout.encoding or "").lower()
    env = dict(os.environ)
    try:
        placements = placements_of(fleet)
    except Exception as e:  # noqa: BLE001
        return show_message(curses, screen, painter, "Fleet", f"The hosts registry could not be read:\n{e}")
    if mode == "agent" and login not in placements:
        where = f"the tab {login!r}" if login else "this tab"
        return show_message(curses, screen, painter, "Agent",
                            f"{where} is not a placed agent's.\n"
                            "Open this view from an agent's tab, whose label is its login.")

    store = Store()
    for s in set(vr.BOARD_SECTIONS) | set(vr.AGENT_SECTIONS) | set(rr.COMPARE_SECTIONS):
        if s in fleet.SECTIONS and derived(fleet, s):
            continue    # no cache of its own: told from its inputs' records
        try:
            store.put(s, cached_records(fleet, s, env), fetched=False)
        except Exception:  # noqa: BLE001 — a cache that cannot be read is an empty one
            pass
    results: "queue.Queue[Result]" = queue.Queue()
    worktrees = Worktrees(fleet, results)
    # One View per screen, made when first shown: a screen never looked at
    # never fetches.
    views: dict[str, View] = {}

    def view_of(name: str) -> View:
        if name not in views:
            views[name] = View(fleet, SCREEN_SECTIONS[name], None, store, results)
        return views[name]

    nav = Nav(PRS if mode == "prs" else BOARD)
    agent_view = View(fleet, vr.AGENT_SECTIONS, login, store, results, lazy=in_tab) if mode == "agent" else None
    samples = vr.Samples()
    # Read once at open: a key bound later is named by the next view. Every
    # AgentNav this view makes gets it, the board's Enter's too (#83 r1 F4).
    shell_key = job_shell.bound_key(env)
    agent_nav = AgentNav(IN_TAB if in_tab else OVERLAY, shell_key=shell_key)
    # Unknown until herdr reports focus or a key arrives, unless `open`
    # says the pane was opened focused. herdr answers FOCUS_ON with the
    # pane's real focus; an older server reports changes only, and a pane
    # opened in the background never had focus to lose there: assuming
    # focus at open would fetch in the background. A marked view
    # (in an agent pane) started by the toggle on a person's key is told its
    # focus once it can hear it (fabric_deck.start_view); one the deck starts
    # is told nothing, and waits for a report or a key. It trusts no hint.
    focused = initial_focus(env)
    # A refetch asked for with `r`, run once the input it came with is read.
    refetch_asked: View | None = None
    pending = b""
    size = None
    while True:
        current = agent_view or view_of(nav.screen)
        while True:
            try:
                r = results.get_nowait()
            except queue.Empty:
                break
            if isinstance(r, WorktreeAnswer):
                worktrees.take(r)
                continue
            store.put(r.section, r.records)
            for section, records in r.extra.items():
                store.put(section, records)
            store.fetched = store.fetched or not r.why
            for v in [*views.values(), agent_view]:
                if v is not None and v.owns(r):
                    v.take(r)
            if agent_view and r.section == "proc":
                samples.add(store.get("proc", agent_view.agent))
        now_size = os.get_terminal_size(sys.stdout.fileno())
        if now_size != size:
            size = now_size
            curses.resizeterm(size.lines, size.columns)
        height, width = screen.getmaxyx()
        # Not the agent's screen while resting: a person glancing at a pane
        # not focused reads no stale view as live, and nothing is built.
        resting = paused(in_tab, focused, agent_view)
        if resting:
            lines = [[(PAUSED_LINE, vr.DIM)]]
        elif agent_view is not None:
            lines = agent_screen(agent_nav, agent_view, placements, store, samples, focused, width, height, ascii_only,
                                 worktrees)
            ask_shown(agent_nav, agent_view, store, worktrees, focused)
        else:
            lines = screen_lines(nav, current, placements, store, focused, width, height, ascii_only)
        painter.paint(lines)

        ready, _, _ = select.select([sys.stdin], [], [], wait_s(resting, agent_view))
        if ready:
            chunk = os.read(sys.stdin.fileno(), 4096)
            if not chunk:
                return 0
            events, pending = parse_input(pending + chunk, final=False)
        else:
            events, pending = parse_input(pending, final=True)
        page = max(1, height - 4)
        focus_in = False
        for ev in events:
            if ev in (FOCUS_IN, FOCUS_OUT):
                focused = ev == FOCUS_IN
                focus_in = focus_in or focused
                continue
            focused = True    # a key reached this pane, so it has focus
            if agent_view is not None:
                action = agent_nav.key(ev, page)
                if action == REFETCH:
                    refetch_asked = agent_view
                    worktrees.refetch(agent_view.agent)
                elif action == QUIT:
                    return 0
                elif action == BACK_TO_BOARD:
                    agent_view, samples = None, vr.Samples()
                continue
            action = nav.key(ev, len(placements), page)
            if action == QUIT:
                return 0
            if action == REFETCH:
                refetch_asked = view_of(nav.screen)
            elif action == OPEN_AGENT:
                target = nav.login if nav.login in placements else list(placements)[max(0, min(nav.selected, len(placements) - 1))]
                agent_view = View(fleet, vr.AGENT_SECTIONS, target, store, results)
                samples, agent_nav = vr.Samples(), AgentNav(FROM_BOARD, shell_key=shell_key)
                samples.add(store.get("proc", target))
        # Once per batch of input, after all of it: the screen it leaves is
        # the one the hand-over says, before it is drawn.
        handover.keep((agent_view.agent, agent_nav.detail) if agent_view is not None and agent_nav.detail
                      else None, focus_in)
        # Fetches are decided after the input is read, never before: a focus
        # report queued while the view started (a second press moving the
        # focus away) is applied first, so nothing is fetched for a pane
        # already hidden. The first fetch waits one tick for it.
        # `r` too: run once the focus that came with it is known, and only
        # while focused (pressed and left at once, it waits for the focus to
        # come back). Before the tick: a section the tick would start unforced
        # is then already running, forced, as `r` asks.
        if refetch_asked is not None and focused is True:
            refetch_asked.refetch()
            refetch_asked = None
        (agent_view or view_of(nav.screen)).tick(focused)


def agent_screen(agent_nav: AgentNav, view: View, placements, store: Store, samples: vr.Samples,
                 focused: bool | None, width: int, height: int, ascii_only: bool,
                 worktrees: Worktrees | None = None) -> list[vr.Line]:
    """The agent pane's screen at its depth: the agent view, a job's
    detail over it, or `?` over either."""
    if agent_nav.help:
        title = view.agent + (f" {agent_nav.detail}" if agent_nav.detail else "")
        return vr.help_lines(title, agent_nav.help_keys(), width, height, ascii_only)
    a = agents_of({view.agent: placements[view.agent]}, store, view.sections, view.whys, view.fleet)[0]
    reads = worktrees.reads(view.agent) if worktrees is not None else {}
    if agent_nav.detail is not None:
        level = agent_nav.depth[-1]
        # Its age is its two lists', as `snapshot job` gives it: the agent
        # view's other sections are not on this screen.
        jobs_rec, closed_rec = a.sections.get("jobs"), a.sections.get("closed_jobs")
        found, _, absent = rr.find_job(jobs_rec, closed_rec, level.ident)
        gone = None
        if found is not None:
            level.last = (jobs_rec, closed_rec)
        elif absent:
            # Both lists read and neither holds it: "not read" would be false.
            gone = vr.clock((jobs_rec or {}).get("at"), utc_now())
            jobs_rec, closed_rec = level.last or (jobs_rec, closed_rec)
        read = reads.get(level.ident) if asked_jobs(jobs_rec, [level.ident]) else None
        st = vr.with_readings(status(view, [a], focused, store, JOB_SECTIONS), [read])
        lines, level.scroll = rr.job_screen(a.login, a.host, level.ident, jobs_rec, closed_rec, st, level.scroll,
                                            width, height, agent_nav.keys(), ascii_only, gone=gone,
                                            worktree=read)
        return lines
    st = status(view, [a], focused, store)
    jobs_read = vr.ok_data(a.sections.get("jobs")) is not None

    def draw(st: vr.Status) -> list[vr.Line]:
        layout = vr.agent_layout(a, samples, st, width, height, ascii_only, reads)
        # Placed before it is drawn: the row marked is the one a key acts on.
        agent_nav.place(layout.jobs, layout.room, len(layout.body), jobs_read, layout.spans)
        lines, agent_nav.scroll = vr.layout_lines(layout, agent_nav.scroll, agent_nav.selected_row(),
                                                  agent_nav.keys(), width, height)
        return lines

    # Which rows are in sight is known only once laid out, and the status
    # line is drawn with the layout (spec C1, revised j329): when a reading
    # in sight is older than the age drawn, the screen is laid out again
    # with that reading's age, until a layout draws no reading older than
    # its own age. The body is the same, but the room need not be: an older
    # age can be longer in cells (`10 min ago` beside `10 s ago`), and on a
    # narrow pane its title then takes a line and the last row out of sight
    # (#87 r2 F5), or shorter (`1 h ago`), and its title then gives a line
    # and draws a row the layout before did not, whose reading counts too
    # (#89 r3 F8, C1 "a row drawn with the counted age counts too"). The
    # age only grows older, so this ends. A row hidden by a longer age has
    # no fixed point (the younger age's shorter title shows it again), and
    # the older age is kept: it claims less than is known, where the
    # younger one would name an age younger than a value the pane can show.
    # The rows whose readings made the age older than the sections' are
    # asked as well as the rows drawn (ask_shown), so a reading that sets
    # the age from a row a later layout hides is still refreshed: once
    # fresh it no longer lengthens the title, and the next frame finds the
    # fixed point (#87 r3 F5). Only those rows: one a layout showed with no
    # such reading set nothing, and is asked only once in sight (#87 r4 F7;
    # C1 asks for the rows in sight).
    jobs_rec = a.sections.get("jobs")
    cur = st
    lines = draw(cur)
    counted_rows: list[str] = []
    while True:
        in_sight = asked_jobs(jobs_rec, [agent_nav.rows[i][1] for i in agent_nav.drawn()])
        counted_rows += [job for job in in_sight if job not in counted_rows
                         and vr.with_readings(st, [reads.get(job)]) is not st]
        older = vr.with_readings(cur, [reads.get(job) for job in in_sight])
        if older is cur:
            break
        cur = older
        lines = draw(cur)
    agent_nav.counted = counted_rows
    return lines


def ask_shown(agent_nav: AgentNav, view: View, store: Store, worktrees: Worktrees, focused: bool | None) -> None:
    """Ask the `worktree` op for what the agent pane shows, after it is laid
    out: an open job's detail asks for its job; the agent view for the job
    rows in sight, all at once (C1), and the rows whose readings set the
    status line's age. A row out of sight is not asked otherwise: the op
    answers one job per ask (section 9, Q-P9)."""
    if agent_nav.help:
        return
    jobs_rec = store.get("jobs", view.agent)
    if agent_nav.depth:
        ids = [agent_nav.detail] if agent_nav.detail else []
    else:
        drawn = [agent_nav.rows[i][1] for i in agent_nav.drawn()]
        ids = drawn + [job for job in agent_nav.counted if job not in drawn]
    worktrees.want(view.agent, asked_jobs(jobs_rec, ids), focused)


def paused(in_tab: bool, focused: bool | None, view: "View | None") -> bool:
    """An account tab's agent pane rests while it is not the focused pane: it
    draws one line saying so and builds no screen. The fleet tab's board
    and the overlay view are never paused."""
    return in_tab and focused is not True and view is not None


def wait_s(resting: bool, view: "View | None") -> float:
    """How long the loop waits for input: a resting pane sleeps until input
    reaches it, unless a fetch it started is still running, whose answer it
    takes as it comes."""
    return PAUSED_S if resting and not (view is not None and view.busy()) else TICK_S


def screen_lines(nav: Nav, view: View, placements, store: Store, focused: bool | None,
                 width: int, height: int | None, ascii_only: bool) -> list[vr.Line]:
    """The fleet pane's current screen. Each screen reads its own view's
    sections, so its status line says how old what it shows is. A height
    of None draws the whole screen, unscrolled: a snapshot."""
    if nav.help:
        return vr.help_lines(SCREEN_TITLES[nav.screen], screen_help(nav), width, height, ascii_only)
    agents = agents_of(placements, store, view.sections, view.whys, view.fleet)
    if nav.screen == BOARD:
        nav.place(vr.board_order(agents, nav.needs_first, utc_now()))
        return vr.board_lines(nav.rows, host_records(agents), status(view, agents, focused, store),
                              None if view.snapshot else nav.selected, width, height, nav.needs_first,
                              nav.compact, nav.notice, ascii_only)
    if nav.screen == COMPARE:
        lines, nav.scroll = rr.compare_lines(agents, nav.metric, status(view, agents, focused, store),
                                             nav.scroll, width, height, ascii_only)
        return lines
    if nav.screen == PLAN:
        rec = fleet_record(store, "plans", view.whys)
        st = fleet_status(view, [rec], focused, store)
        lines, nav.scroll = rr.plan_lines(rec, st, nav.scroll, width, height, ascii_only)
        return lines
    keys = rr.PRS_KEYS if nav.back is None else rr.PRS_IN_TAB_KEYS
    unplaced = store.get(UNPLACED, FLEET)
    lines, nav.scroll = rr.prs_lines(agents, unplaced, status(view, agents, focused, store),
                                     nav.scroll, width, height, keys, ascii_only)
    return lines


SCREEN_TITLES = {BOARD: "board", COMPARE: "compare", PLAN: "plan", PRS: "pull requests"}


def screen_help(nav: Nav) -> tuple:
    """Every key the fleet pane's current screen takes, for `?`."""
    if nav.screen == BOARD:
        return vr.board_help(nav.needs_first, nav.compact)
    if nav.screen == COMPARE:
        return rr.COMPARE_HELP
    if nav.screen == PLAN:
        return rr.PLAN_HELP
    return rr.PRS_HELP if nav.back is None else rr.PRS_IN_TAB_HELP


def fleet_record(store: Store, section: str, whys: dict[str, str]) -> dict | None:
    if section in whys:
        return {"status": "failed", "src": "fleet", "at": None, "why": whys[section]}
    return store.get(section, FLEET)


def fleet_status(view: View, records: list, focused: bool | None, store: Store) -> vr.Status:
    return vr.Status(focused=focused, fetching=tuple(s for s in view.sections if s in view.refresher.running),
                     now=utc_now(), oldest=vr.oldest_at(records),
                     from_cache=not store.fetched, snapshot=view.snapshot)


def host_records(agents: list[vr.Agent]) -> dict[str, dict | None]:
    """One `host` record per machine: every agent on it carries the same
    machine, so the freshest answer stands for it."""
    out: dict[str, dict | None] = {}
    for a in agents:
        rec = a.sections.get("host")
        best = out.get(a.host)
        if a.host not in out or (rec is not None and (best is None or vr.failed(best)
                                                      or (vr.ok_data(rec) is not None and str(rec.get("at")) > str(best.get("at"))))):
            out[a.host] = rec
    return out


def move(pos: int, ev: str, page: int, last: int) -> int:
    step = {UP: -1, "k": -1, DOWN: 1, "j": 1, PAGE_UP: -page, PAGE_DOWN: page}.get(ev)
    if step is not None:
        return max(0, pos + step)
    if ev in (HOME, "g"):
        return 0
    if ev in (END, "G"):
        return last
    return pos


def show_message(curses, screen, painter: Painter, title: str, text: str) -> int:
    pending = b""
    while True:
        height, width = screen.getmaxyx()
        painter.paint(vr.message_lines(title, text, vr.make_footer("q close"), width, height))
        ready, _, _ = select.select([sys.stdin], [], [], TICK_S)
        if ready:
            chunk = os.read(sys.stdin.fileno(), 64)
            if not chunk:
                return 0
            events, pending = parse_input(pending + chunk, final=False)
        else:
            events, pending = parse_input(pending, final=True)
        # A focus report is not a key: only a key closes this.
        if any(ev in ("q", "Q", ESCAPE, ENTER) for ev in events):
            return 0


# ── snapshot: a view as text ────────────────────────────────────────

# How long a snapshot waits for its fetches. fleet.py bounds each source;
# this bounds the whole, and a section still being read when it passes is
# printed as the pane draws one: `…`, and `reading <section>` in the
# status line.
SNAPSHOT_WAIT_S = 120.0
# The width when stdout is no terminal (an agent's shell): every column the
# board has, so nothing is cut that the owner's wide pane would show.
SNAPSHOT_WIDTH = 200
SNAPSHOT_USAGE = (f"usage: snapshot board | agent LOGIN | compare [--metric 1-{len(rr.METRICS)}] | plan | prs | hosts "
                  "| job LOGIN jN | pr REPO#N  [--width N]")
JOB_SECTIONS = ("jobs", "closed_jobs")
JOB_ID = vr.JOB_ID
PR_REF = re.compile(r"([A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)?)#([1-9][0-9]*)")


class SnapshotError(Exception):
    """The data a snapshot needs could not be read: one line, exit 1."""


def collect(view: View, store: Store, results: "queue.Queue[Result]", wait_s: float,
            clock: Callable[[], float] = time.monotonic, worktrees: Worktrees | None = None,
            ask_for: Callable[[], None] | None = None) -> list[str]:
    """Fetch each of the view's sections once and put what comes back in
    the store, as the pane does at open. The whys of the sections whose
    fetch failed whole, in the order they came. `ask_for` starts the
    `worktree` asks once the jobs list has come, and the asks are waited
    for within the same wait: each until it is answered or its own wait
    has failed it."""
    view.tick(focused=None)       # at open: every section once, whatever the focus
    failures: list[str] = []
    deadline = clock() + wait_s
    while view.refresher.running or (worktrees is not None and worktrees.pending()):
        left = deadline - clock()
        if left <= 0:
            break
        due = worktrees.next_deadline() if worktrees is not None else None
        if due is not None:
            # Woken when the nearest ask's wait ends, to fail it then: a
            # hung ask is a `?`, never a wait to the snapshot's end.
            left = min(left, max(0.01, due - worktrees.clock()))
        try:
            r = results.get(timeout=left)
        except queue.Empty:
            continue
        if isinstance(r, WorktreeAnswer):
            if worktrees is not None:
                worktrees.take(r)
            continue
        store.put(r.section, r.records)
        for section, records in r.extra.items():
            store.put(section, records)
        store.fetched = store.fetched or not r.why
        view.take(r)
        if r.why:
            failures.append(f"{r.section}: {r.why}")
        elif r.section == "jobs" and ask_for is not None:
            ask_for()
    return failures


def snapshot_lines(fleet, screen: str, login: str | None, width: int, metric: int = 0,
                   ascii_only: bool = False, wait_s: float = SNAPSHOT_WAIT_S, job: str | None = None,
                   pr: tuple[str, int] | None = None, ask: Callable | None = None) -> list[vr.Line]:
    """One screen as the pane draws it, read afresh, every row shown, each
    line cut as the painter cuts it. SnapshotError when the registry cannot
    be read, or every section it fetched failed: there is nothing of the
    fleet to print. LookupError for a login no agent is, or a job its lists
    do not hold."""
    return [vr.fit_line(line, width) for line in
            _snapshot_lines(fleet, screen, login, width, metric, ascii_only, wait_s, job, pr, ask)]


def host_order(fleet) -> list[str]:
    """The registry's hosts, in its order: the order every host view keeps.
    Empty where it cannot be told; the views then follow the placement."""
    try:
        hosts = fleet.load_registry(fleet.roots.engine_root()).get("hosts")
    except Exception:  # noqa: BLE001 — the placement was read; only the order is lost
        return []
    return [h for h in hosts if isinstance(h, str)] if isinstance(hosts, (dict, list)) else []


def printed_jobs(jobs_rec: dict | None) -> list[str]:
    """The ids of the open job rows the agent view prints with a second
    line: Working and Delivered, in drawn order."""
    jobs = vr.open_jobs(vr.ok_data(jobs_rec))
    return [j["id"] for j in vr.working_jobs(jobs) + vr.delivered_jobs(jobs)
            if isinstance(j.get("id"), str) and j["id"]]


def _snapshot_lines(fleet, screen, login, width, metric, ascii_only, wait_s, job, pr, ask=None) -> list[vr.Line]:
    if screen == "pr":
        # No reader of a PR's detail exists yet: nothing is fetched, and
        # the screen says so in each section.
        st = vr.Status(focused=None, fetching=(), now=utc_now(), oldest=None,
                       from_cache=False, snapshot=True)
        return rr.pr_detail_lines(pr[0], pr[1], st, width, ascii_only)
    try:
        placements = placements_of(fleet)
    except Exception as e:  # noqa: BLE001 — said in one line, never a traceback
        raise SnapshotError(f"the hosts registry could not be read: {e}") from e
    if screen in ("agent", "job") and login not in placements:
        raise LookupError(f"{login} is not a placed agent (runtime/hosts/registry.json)")
    store = Store()
    results: "queue.Queue[Result]" = queue.Queue()
    sections = {"agent": vr.AGENT_SECTIONS, "job": JOB_SECTIONS, "hosts": vr.HOSTS_SECTIONS}.get(screen) \
        or SCREEN_SECTIONS[screen]
    view = View(fleet, sections, login if screen in ("agent", "job") else None, store, results)
    view.snapshot = True
    asked = set(view.refresher.ttl)
    worktrees = Worktrees(fleet, results, ask) if screen in ("agent", "job") else None

    def ask_for() -> None:
        # A snapshot asks for every row it prints (C1), and a job's for that
        # job: never one whose record names no worktree, nor a closed one.
        rec = store.get("jobs", login)
        worktrees.want(login, asked_jobs(rec, [job] if screen == "job" else printed_jobs(rec)), None)

    failures = collect(view, store, results, wait_s, worktrees=worktrees,
                       ask_for=ask_for if worktrees is not None else None)
    reads = worktrees.reads(login) if worktrees is not None else {}
    jobs_rec = store.get("jobs", login) if worktrees is not None else None
    # Read is what answered without failing: a section still being read
    # at the wait is no more read than one that failed.
    pending = sorted(view.refresher.running)
    if asked and len(failures) + len(pending) == len(asked):
        parts = ([f"still reading after {wait_s:.0f} s: {', '.join(pending)}"] if pending else []) + failures[:1]
        raise SnapshotError("no section could be read; " + "; ".join(parts))
    if screen == "agent":
        a = agents_of({login: placements[login]}, store, view.sections, view.whys, fleet)[0]
        samples = vr.Samples()
        samples.add(store.get("proc", login))
        # The Enter view, as it opens over the board: its keys are the board's.
        # Every printed row is in sight: each reading drawn is counted.
        st = vr.with_readings(status(view, [a], None, store),
                              [reads.get(i) for i in asked_jobs(jobs_rec, printed_jobs(jobs_rec))])
        return vr.agent_lines(a, samples, st, 0, width, None, vr.AGENT_KEYS, ascii_only, reads)[0]
    if screen == "job":
        a = agents_of({login: placements[login]}, store, view.sections, view.whys, fleet)[0]
        jobs_rec, closed_rec = a.sections.get("jobs"), a.sections.get("closed_jobs")
        found, _, absent = rr.find_job(jobs_rec, closed_rec, job)
        if found is None and absent:
            shown = len((vr.ok_data(closed_rec) or {}).get("closed") or [])
            raise LookupError(f"{login} lists no job {job}: not among its open jobs nor its {shown} newest closed ones")
        read = reads.get(job) if asked_jobs(jobs_rec, [job]) else None
        st = vr.with_readings(status(view, [a], None, store), [read])
        return rr.job_lines(login, a.host, job, jobs_rec, closed_rec, st, width, ascii_only, read)
    if screen == "hosts":
        agents = agents_of(placements, store, view.sections, view.whys, fleet)
        return vr.hosts_lines(agents, host_order(fleet), host_records(agents), status(view, agents, None, store),
                              width, ascii_only)
    return screen_lines(Nav(screen, metric=metric), view, placements, store, None, width, None, ascii_only)


def snapshot_text(lines: list[vr.Line]) -> str:
    """The lines as plain text: every state the pane colours has its word
    or mark beside it, so dropping the styles drops no meaning."""
    return "".join(vr.line_text(line).rstrip() + "\n" for line in lines)


def snapshot_main(args: list[str], env: dict[str, str] | None = None) -> int:
    """`snapshot <view> …`: print one view as text and exit, for an agent to
    read what the owner sees. Opens no pane and reads no herdr socket, so
    it runs inside one too."""
    import argparse  # noqa: PLC0415

    env = dict(os.environ) if env is None else env
    parser = argparse.ArgumentParser(
        prog="snapshot", usage=SNAPSHOT_USAGE.removeprefix("usage: "),
        description="Print one Fleet Deck view as text, read afresh, every row shown. "
        "Exit 0 with the view, 1 when the fleet's data cannot be read, 2 on usage.")
    parser.add_argument("view", choices=["board", "agent", "compare", "plan", "prs", "hosts", "job", "pr"])
    parser.add_argument("args", nargs="*", metavar="ARG",
                        help="agent: the agent's login; job: the login and the job id (jN); pr: REPO#N")
    parser.add_argument("--metric", type=int, choices=range(1, len(rr.METRICS) + 1), default=1,
                        metavar=f"1-{len(rr.METRICS)}", help="compare only: " + rr.metric_list(-1).strip())
    parser.add_argument("--width", type=int, help=f"columns (default: the terminal's, else {SNAPSHOT_WIDTH})")
    a = parser.parse_args(args)
    login, job, pr = None, None, None
    if a.view == "agent":
        if len(a.args) != 1:
            parser.error("a login goes with agent, and only with it")
        login = a.args[0]
    elif a.view == "job":
        if len(a.args) != 2 or not JOB_ID.fullmatch(a.args[1]):
            parser.error("job takes a login and a job id, as: job rust-ui-dev-01 j369")
        login, job = a.args
    elif a.view == "pr":
        m = PR_REF.fullmatch(a.args[0]) if len(a.args) == 1 else None
        if m is None:
            parser.error("pr takes one REPO#N, as: pr agent-fabric-fleetdeck#70")
        pr = (m.group(1), int(m.group(2)))
    elif a.args:
        parser.error("a login goes with agent, and only with it")
    if a.width is not None and a.width < 20:
        parser.error("--width is at least 20")
    width = a.width or (os.get_terminal_size(sys.stdout.fileno()).columns
                        if sys.stdout.isatty() else SNAPSHOT_WIDTH)
    if a.view == "pr":
        # Reads nothing yet, so it needs no fleet.py either.
        sys.stdout.write(snapshot_text(snapshot_lines(None, "pr", None, width, pr=pr)))
        return 0
    root = fabric_root(env)
    if root is None:
        print("snapshot: agent-fabric not found: set AGENT_FABRIC_ROOT, or put fabric-ctl on PATH", file=sys.stderr)
        return 1
    try:
        fleet = import_fleet(root)
    except Exception as e:  # noqa: BLE001 — a fleet.py that fails to load is one line, never a traceback
        print(f"snapshot: agent-fabric's fleet.py could not be loaded: {vr.clean(f'{type(e).__name__}: {e}')}",
              file=sys.stderr)
        return 1
    try:
        lines = snapshot_lines(fleet, a.view, login, width, a.metric - 1,
                               ascii_only="utf" not in (sys.stdout.encoding or "").lower(), job=job, pr=pr)
    except LookupError as e:
        print(f"snapshot: {e}", file=sys.stderr)
        return 2
    except SnapshotError as e:
        print(f"snapshot: {vr.clean(str(e))}", file=sys.stderr)
        return 1
    sys.stdout.write(snapshot_text(lines))
    return 0


# ── the commands ────────────────────────────────────────────────────

USAGE = ("usage: fabric-view board | agent [--agent LOGIN [--in-tab]] | prs | snapshot VIEW … "
         "| open board|agent|prs|stop | toggle | shell | shell-pane | bind-shell-key [--write]")


def plugin_context(env: dict[str, str]) -> dict:
    try:
        ctx = json.loads(env.get("HERDR_PLUGIN_CONTEXT_JSON") or "{}")
    except ValueError:
        return {}
    return ctx if isinstance(ctx, dict) else {}


def tab_roles(panes: list[dict], tab_id: str | None) -> dict[str, str]:
    """The tab's panes by the role the deck labelled them with: the last of
    each label, as read_tab takes it, so a label a person repeated names
    the same pane to the toggle as to the deck."""
    roles: dict[str, str] = {}
    for pane in panes:
        label = pane.get("label")
        if tab_id is not None and pane.get("tab_id") == tab_id and isinstance(label, str):
            roles[label] = pane.get("pane_id")
    return roles


def toggle_step(roles: dict[str, str], focused: str | None, alone: bool = True) -> tuple[str, str] | None:
    """The zoom that turns the tab over: from the agent screen to the harness,
    from anywhere else in the tab to the agent screen; herdr's zoom focuses
    the pane it names. A tab of exactly the deck's four panes (`alone`) shows
    one at a time, the one its second row marks (ui.pane_tabs), so the
    harness is zoomed too; any other tab has no second row, and the harness
    comes back with the tab's other panes, zoom off. None for a tab without
    both panes: not one the deck keeps."""
    harness, agent = roles.get(HARNESS), roles.get(AGENT)
    if not harness or not agent:
        return None
    if focused == agent:
        return (harness, "--on" if alone else "--off")
    return (agent, "--on")


def only_roles(panes: list[dict], tab_id: str | None) -> bool:
    """Whether the tab holds the deck's four panes and nothing else, each
    role once: the tab the second row is drawn for."""
    labels = sorted(str(p.get("label")) for p in panes if tab_id is not None and p.get("tab_id") == tab_id)
    return labels == sorted(PANE_ROLES)


# Where view_lock is taken, for a test only; never set on a host.
LOCK_DIR_ENV = "FABRIC_DECK_LOCK_DIR"


def toggle(env: dict[str, str], herdr, sleep: Callable[[float], None] = time.sleep) -> int:
    """A plugin action's command: one chord, the account tab between its
    harness and its agent screen. The harness's session runs on in its
    pane; only the zoom and the focus change. In a tab without an agent
    pane (one the deck has not restored yet), the agent's overlay, as
    before the pane existed, and the same chord closes it. Each press acts
    under view_lock on the tab as it is then, its focus read from the pane
    list, never from the context captured at the key, which a press still
    running may have made stale."""
    ctx = plugin_context(env)
    tab = ctx.get("tab_id")
    with view_lock(env.get(LOCK_DIR_ENV)):
        panes = herdr.call("pane", "list").get("panes", [])
        if left_tab(panes, tab):
            # The person has left the tab the press was made in (presses
            # queued, then another tab): FleetDeck would open an overlay in
            # the tab shown now, which no press here was about.
            return 0
        focused = next((p.get("pane_id") for p in panes if p.get("focused") is True and p.get("tab_id") == tab),
                       ctx.get("focused_pane_id"))
        roles = tab_roles(panes, tab)
        step = toggle_step(roles, focused, only_roles(panes, tab))
        if step is None:
            # Known by what runs in it, never by its label: a person may set
            # "this agent" on any pane, and the close ends what runs there.
            overlays = [p.get("pane_id") for p in panes
                        if tab is not None and p.get("tab_id") == tab and any(
                            is_overlay_view(fp.get("argv") or [])
                            for fp in herdr.process_info(p.get("pane_id")).get("foreground_processes") or [])]
            closed = []
            for overlay in overlays:
                try:
                    herdr.call("plugin", "pane", "close", overlay)
                    closed.append(overlay)
                except DeckError as error:
                    # Only a pane herdr says is no plugin pane (a person's own
                    # view, or a label set by hand) is passed over. Any other
                    # failure is raised: opening another overlay beside one
                    # that would not close is the stacking this refuses.
                    if "plugin_pane_not_found" not in str(error):
                        raise
                    print(f"fabric-view toggle: {overlay} is no overlay to close: {error}", file=sys.stderr)
            # Opened before the lock is let go, so the next press finds it.
            return 0 if closed else open_overlay(env)
        return _turn(ctx, herdr, step, roles.get(AGENT), sleep)


def left_tab(panes: list[dict], tab: str | None) -> bool:
    """Whether the person is now in another tab than `tab`: FleetDeck marks
    one pane focused, the active tab's."""
    return any(p.get("focused") is True for p in panes) and \
        not any(p.get("focused") is True and p.get("tab_id") == tab for p in panes)


def _turn(ctx: dict, herdr, step: tuple[str, str], agent: str | None,
          sleep: Callable[[float], None]) -> int:
    pane, zoom = step
    login = ctx.get("tab_label")
    if pane != agent or not isinstance(login, str) or not SAFE_LOGIN.match(login):
        herdr.call("pane", "zoom", pane, zoom)
        return 0
    info = herdr.process_info(pane)
    if at_bare_shell(info):
        # The view ended (or never started): started again where the person
        # is about to look, in the operator's own shell there. Zoomed first,
        # so it starts at the size it is seen at; the zoom focuses the pane
        # before the view turns focus reporting on, so no focus-in reaches
        # it: start_view tells it its focus once it can hear (on a timeout
        # it waits for a key), and the lock is held until then, so the next
        # press's focus change reaches it.
        herdr.call("pane", "zoom", pane, zoom)
        start_view(herdr, pane, login, True, sleep)
        return 0
    view = next((p for p in info.get("foreground_processes") or []
                 if is_agent_view(p.get("argv") or [], login) and isinstance(p.get("pid"), int)), None)
    if view is not None:
        # This login's view, which the deck may have started a moment ago:
        # focus moved onto it before it turns focus reporting on is dropped,
        # and it would wait for a key before its first fetch. Its own start's
        # title is waited for, bounded; anything else in the pane is zoomed
        # at once.
        if not wait_ready(herdr, pane, login, sleep, view_mark(view["pid"])):
            # Shown anyway: a chord that shows nothing reads as broken. Said
            # in the plugin's log; the screen fetches at its first key.
            print(f"fabric-view toggle: {login}'s agent screen in {pane} did not report ready "
                  "within the bound; shown, and it fetches at the first key", file=sys.stderr)
        if left_tab(herdr.call("pane", "list").get("panes", []), ctx.get("tab_id")):
            # The person went elsewhere while the view came up: the zoom
            # would focus this pane and take them back to the tab they left.
            return 0
    herdr.call("pane", "zoom", pane, zoom)
    return 0


def open_overlay(env: dict[str, str]) -> int:
    """The agent's overlay, opened and waited for: the toggle holds its lock
    until FleetDeck has the pane, where `open` hands its process over. Bound
    as every other herdr call is (Herdr.text): a server that never answers
    must not hold every later press at the lock."""
    herdr = env.get("HERDR_BIN_PATH") or shutil.which(BIN)
    if not herdr:
        print("fabric-view: no agent-fabric-fleetdeck to ask (HERDR_BIN_PATH is not set)", file=sys.stderr)
        return 2
    try:
        return subprocess.run(open_argv(herdr, env.get("HERDR_PLUGIN_ID") or PLUGIN_ID, "agent"),
                              stdout=subprocess.DEVNULL, timeout=OPEN_TIMEOUT_S).returncode
    except subprocess.TimeoutExpired:
        print(f"fabric-view: FleetDeck did not open the overlay within {OPEN_TIMEOUT_S} s", file=sys.stderr)
        return 1


OPEN_TIMEOUT_S = 30


def open_pane(entrypoint: str, env: dict[str, str]) -> int:
    """A plugin action's command: open the entrypoint's pane. The pane then
    runs with its own context, so the overlay learns the tab it covers."""
    herdr = env.get("HERDR_BIN_PATH") or shutil.which("agent-fabric-fleetdeck")
    if not herdr:
        print("fabric-view: no agent-fabric-fleetdeck to ask (HERDR_BIN_PATH is not set)", file=sys.stderr)
        return 2
    plugin = env.get("HERDR_PLUGIN_ID") or PLUGIN_ID
    # --focus: the person pressed a key to see this view. herdr focuses the
    # pane before the view turns focus reporting on, so no focus-in reaches
    # it; the view is told instead.
    os.execv(herdr, open_argv(herdr, plugin, entrypoint))
    return 0   # not reached


# A popup's size: rows of PRs read best wide, and the tab stays visible
# around it, so the person knows where Esc returns them.
POPUP_SIZE = {"prs": ("80%", "80%"), "stop": ("70%", "40%")}


def open_argv(herdr: str, plugin: str, entrypoint: str) -> list[str]:
    argv = [herdr, "plugin", "pane", "open", "--plugin", plugin, "--entrypoint", entrypoint]
    if entrypoint in POPUP_SIZE:
        w, h = POPUP_SIZE[entrypoint]
        argv += ["--width", w, "--height", h]
    return argv + ["--focus", "--env", f"{OPENED_FOCUSED}=1"]


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(USAGE, file=sys.stderr if not args else sys.stdout)
        return 0 if args else 2
    mode, rest = args[0], args[1:]
    if mode == "snapshot":
        return snapshot_main(rest)
    if mode == "open":
        if rest not in (["board"], ["agent"], ["prs"], ["stop"]):
            print(USAGE, file=sys.stderr)
            return 2
        return open_pane(rest[0], dict(os.environ))
    if mode == "toggle" and not rest:
        env = dict(os.environ)
        try:
            return toggle(env, Herdr(binary=env.get("HERDR_BIN_PATH") or shutil.which(BIN) or BIN))
        except Exception as e:  # noqa: BLE001 — herdr's refusal, said in the plugin's log
            print(f"fabric-view toggle: {e}", file=sys.stderr)
            return 1
    if mode == "bind-shell-key":
        return job_shell.setup_main(rest, dict(os.environ))
    if mode in ("shell", "shell-pane") and not rest:
        # Item D: the action prefix+t fires, and the split it opens.
        env = dict(os.environ)
        if mode == "shell-pane":
            return job_shell.pane_main(env)
        root = fabric_root(env)
        fleet, why = None, "agent-fabric not found: set AGENT_FABRIC_ROOT, or put fabric-ctl on PATH"
        if root is not None:
            try:
                fleet, why = import_fleet(root), None
            except ImportError as e:
                why = str(e)
        return job_shell.action_main(env, fleet, why, (lambda: placements_of(fleet)) if fleet else None)
    if mode not in ("board", "agent", "prs"):
        print(USAGE, file=sys.stderr)
        return 2
    login = None
    in_tab = False
    if mode == "agent":
        if rest[:1] == ["--agent"] and len(rest) == 2:
            login = rest[1]
        elif rest[:1] == ["--agent"] and rest[2:] == ["--in-tab"]:
            login, in_tab = rest[1], True
        elif rest:
            print(USAGE, file=sys.stderr)
            return 2
        else:
            login = context_login(dict(os.environ))
    elif rest:
        print(USAGE, file=sys.stderr)
        return 2
    root = fabric_root(dict(os.environ))
    if root is None:
        print("fabric-view: agent-fabric not found: set AGENT_FABRIC_ROOT, or put fabric-ctl on PATH", file=sys.stderr)
        return 2
    try:
        fleet = import_fleet(root)
    except ImportError as e:
        print(f"fabric-view: {e}", file=sys.stderr)
        return 2

    import curses  # noqa: PLC0415 — `open` and the refusals above need no terminal
    os.environ.setdefault("ESCDELAY", "25")
    exit_on_signals()
    try:
        return curses.wrapper(lambda screen: run(curses, screen, fleet, mode, login, in_tab))
    except KeyboardInterrupt:
        return 0
    finally:
        try:
            sys.stdout.write(closing(in_tab))
            sys.stdout.flush()
        except OSError:
            pass    # a hung-up terminal: nothing left to restore


def initial_focus(env) -> bool | None:
    """A view's focus before any report: True for an overlay `open` focused,
    unknown otherwise, and unknown for a marked view whatever it is told:
    one the toggle starts has its start report it once it can hear
    (fabric_deck.start_view), one the deck starts waits for a report or a
    key."""
    return True if env.get(OPENED_FOCUSED) == "1" and not env.get(VIEW_START) else None


def in_tab_title(login: str | None, env) -> str | None:
    """The title an in-tab view sets once it hears focus: its start's own
    (fabric_deck.view_title), the sign the deck and the toggle wait for."""
    return view_title(login, env.get(VIEW_START)) if login else None


def closing(in_tab: bool) -> str:
    """What a view writes as it ends: focus reporting off, and in the tab its
    title cleared. Left set, the title would read as the next view in the
    pane ready before that view can hear focus (fabric_deck.view_ready)."""
    return FOCUS_OFF + ("\x1b]2;\x07" if in_tab else "")
