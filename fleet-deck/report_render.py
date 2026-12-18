"""Fleet reports: the compare view, the plan view and the PRs popup, laid
out as lines.

Pure, like view_render: fleet.py's records in, lines out, every word a
person reads tested here without a terminal. The per-agent records are the
board's; `plans` is one fleet-wide record (a plan's steps belong to many
agents, and some to none placed here), and so is the list of pull requests
whose owner is not a placed agent.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Callable

from view_render import (HELP, Footer, make_footer, footer_text, BOLD, DIM, FAILED, HELP_KEY, NONE, NORMAL, NOT_READ, QUIT_HELP, REFETCH_HELP, SCROLL_HELP,
                         SEE_TOP, SELF_HELP, STALE, UNREAD, WARN, Agent, Line, failed, Status, banner_lines, cells, clean,
                         clip, clock, count, delivered_jobs, fit, fit_line, ok_data, open_jobs, pad, parse_utc,
                         sees_top, shared_causes, working_jobs, age, pr_number, size_kb, stale, stale_text,
                         status_line, tokens_total, wrap_cells, sep, said_whole, cause_key, MORE_IN_SECTIONS,
                         SECTION_WORDS, failure_groups, failure_text, not_read_why, on_host,
                         Step, cut_name, flow, leading_steps, line_cells, ordered_line_one,
                         WorktreeRead, changed_count, recorded, worktree_answer, worktree_asked, take)

# Four keys a footer and `?`, which lists the rest (view_render.HELP_KEY).
PLAN_KEYS = make_footer("↑↓ scroll", "b board", "r refetch", "q close", HELP)
PRS_KEYS = make_footer("↑↓ scroll", "r refetch", "q close", HELP)
PRS_IN_TAB_KEYS = make_footer("↑↓ scroll", "r refetch", "Esc back", "q close", HELP)
SCREENS_HELP = {"b": ("b", "the board"), "c": ("c", "compare"), "p": ("p", "plan"), "P": ("P", "pull requests in flight")}
PLAN_HELP = (*SCROLL_HELP, SCREENS_HELP["b"], SCREENS_HELP["c"], SCREENS_HELP["P"], REFETCH_HELP, QUIT_HELP, SELF_HELP)
PRS_HELP = (*SCROLL_HELP, REFETCH_HELP, ("Esc, Backspace", "close the popup"), QUIT_HELP, SELF_HELP)
PRS_IN_TAB_HELP = (*SCROLL_HELP, REFETCH_HELP, ("Esc, Backspace", "back to the screen PRs was opened from"),
                   SCREENS_HELP["b"], SCREENS_HELP["c"], SCREENS_HELP["p"], QUIT_HELP, SELF_HELP)

BAR = "█"
BAR_ASCII = "#"
HOLLOW = "░"
HOLLOW_ASCII = "-"
NOW_MARK = "│"
NOW_MARK_ASCII = "|"


# ── compare ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Metric:
    key: str
    title: str
    section: str
    value: Callable[[dict], float | None]
    show: Callable[[float], str]


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def jobs_done(data: dict) -> float | None:
    """Jobs closed as done, never dropped: fleet.py's done_total, else a
    count of the closed list when that list is the whole of it."""
    if _num(data.get("done_total")) is not None:
        return _num(data["done_total"])
    closed = data.get("closed")
    total = data.get("closed_total")
    if isinstance(closed, list) and isinstance(total, int) and len(closed) == total:
        return float(sum(1 for j in closed if isinstance(j, dict) and j.get("state") == "done"))
    return None


METRICS = (
    Metric("rss", "RSS", "proc", lambda d: _num(d.get("rss_kb")), size_kb),
    Metric("cpu", "CPU", "proc", lambda d: _num(d.get("cpu_pct")), lambda v: f"{v:.1f}%"),
    Metric("swap", "swap", "proc", lambda d: _num(d.get("swap_kb")), size_kb),
    Metric("tokens", "tokens, 7 days", "tokens", lambda d: _num(tokens_total(d)), count),
    Metric("done", "jobs done", "closed_jobs", jobs_done, lambda v: f"{v:.0f}"),
    Metric("working", "working jobs", "jobs",
           lambda d: float(len(working_jobs(open_jobs(d)))) if isinstance(d.get("jobs"), dict) else None,
           lambda v: f"{v:.0f}"),
    Metric("delivered", "delivered jobs", "jobs",
           lambda d: float(len(delivered_jobs(open_jobs(d)))) if isinstance(d.get("jobs"), dict) else None,
           lambda v: f"{v:.0f}"),
)

# The digit keys pick a metric by its place: the hint names as many as there are.
COMPARE_KEYS = make_footer("←→ metric", "↑↓ scroll", "b board", "q close", HELP)
COMPARE_HELP = (("← →, h l, Tab", "the previous, the next metric"), (f"1-{len(METRICS)}", "that metric, by its place"),
                *SCROLL_HELP, SCREENS_HELP["b"], SCREENS_HELP["p"], SCREENS_HELP["P"], REFETCH_HELP, QUIT_HELP,
                SELF_HELP)
COMPARE_SECTIONS = ("proc", "tokens", "closed_jobs", "jobs")
MISSING = {"done": "fleet.py gave no done_total, and the closed list it gave is not the whole of it"}


def metric_value(a: Agent, m: Metric) -> tuple[float | None, str, str]:
    """(value, text, style): the value to draw a bar for, if there is one."""
    rec = a.sections.get(m.section)
    if rec is None:
        return None, UNREAD, DIM
    data = ok_data(rec)
    if data is None:
        return None, NOT_READ, FAILED
    v = m.value(data)
    if v is None:
        return None, NOT_READ, FAILED
    if stale(rec):
        return v, m.show(v) + STALE, WARN
    return v, m.show(v), NORMAL


def compare_lines(agents: list[Agent], metric: int, st: Status, scroll: int, width: int, height: int | None,
                  ascii_only: bool = False) -> tuple[list[Line], int]:
    """One bar per agent for one metric, longest first, scaled to the
    largest. Operational, not a score: the label says so where the metric
    is named, since a ranked bar reads as one."""
    m = METRICS[metric % len(METRICS)]
    top = [status_line(f"Compare{sep(ascii_only)}{m.title}", st, width, ascii_only),
           [(fit(f"{m.title}: operational, not a score", width), DIM)]]
    rows = [(a, *metric_value(a, m)) for a in agents]
    # Unknown values last, in the board's order; known ones largest first.
    known = sorted((r for r in rows if r[1] is not None), key=lambda r: -r[1])
    rows = known + [r for r in rows if r[1] is None]
    name_w = max([5] + [cells(clean(a.login)) for a in agents])
    text_w = max([4] + [cells(t) for _, _, t, _ in rows])
    bar_w = max(1, width - name_w - text_w - 4)
    peak = max((r[1] for r in known), default=0.0)
    glyph = BAR_ASCII if ascii_only else BAR
    body: list[Line] = []
    for a, v, text, style in rows:
        if v is None:
            bar = ""
        elif peak <= 0:
            bar = ""
        else:
            # A non-zero value is never drawn as no bar at all.
            n = max(1, round(v / peak * bar_w)) if v > 0 else 0
            bar = glyph * n
        body.append([(pad(a.login, name_w, False) + "  ", BOLD), (pad(text, text_w, True) + "  ", style),
                     (bar, NORMAL if style != FAILED else FAILED)])
    if not agents:
        body = [[("  no placed agents in the hosts registry", DIM)]]
    whys = section_problems(agents, m.section, st.now)
    unknown = [a for a, v, text, _ in rows
               if v is None and text == NOT_READ and ok_data(a.sections.get(m.section)) is not None]
    if unknown:
        # The section answered, but without this metric's number: say
        # whose and why, rather than a bare `?`.
        whys.insert(0, f"? {m.title} not in the answer for {len(unknown)} agent(s): {MISSING.get(m.key, 'no value')}")
    # A why is wrapped, and kept to three lines so the chart keeps the
    # pane; a longer one ends its third line in the cut mark, never
    # silently (its remedy is at its end, and the agent view says it whole).
    footer = [[(part, FAILED if why.startswith("?") else WARN)]
              for why in whys for part in three_lines(clean(why), width)]
    footer += [[(fit(metric_tabs(metric, width), width), DIM)], [(footer_text(COMPARE_KEYS, width), DIM)]]
    return framed(top, body, footer, scroll, width, height)


def three_lines(text: str, width: int) -> list[str]:
    parts = wrap_cells(text, width, indent="  ")
    if len(parts) <= 3:
        return parts
    return parts[:2] + [fit(parts[2] + " " + " ".join(p.strip() for p in parts[3:]), width)]


def metric_tabs(metric: int, width: int) -> str:
    """Every metric, the chosen one bracketed: in words, so the choice
    reads without colour. Where they do not fit, only the chosen one and
    its place, so the choice is never what gets cut."""
    i = metric % len(METRICS)
    full = metric_list(i)
    return full if cells(full) <= width else f"[{i + 1} of {len(METRICS)}: {METRICS[i].title}]"


def metric_list(metric: int) -> str:
    return "  ".join(f"[{i + 1} {m.title}]" if i == metric else f"{i + 1} {m.title}"
                     for i, m in enumerate(METRICS))


def section_problems(agents: list[Agent], section: str, now: datetime.datetime) -> list[str]:
    """Why some bars are missing (`?`) and why some are marked stale (`~`),
    each said once: both can hold at once, for different agents. The `?`
    lines are the board footer's, one a cause with its own count (spec 10);
    compare draws no banner, so every cause has its own line."""
    _, groups = failure_groups(agents, section)
    out = [failure_text(SECTION_WORDS.get(section, section), who, agents, why) for why, who in groups]
    olds = [a for a in agents if stale(a.sections.get(section))]
    if olds:
        out.append(stale_text(section, olds, agents, now))
    return out


def framed(top: list[Line], body: list[Line], footer: list[Line], scroll: int, width: int,
           height: int | None) -> tuple[list[Line], int]:
    """A height of None is as tall as the body: a snapshot."""
    room = max(1, len(body) if height is None else height - len(top) - len(footer))
    scroll = max(0, min(scroll, len(body) - room))
    shown = body[scroll: scroll + room]
    shown += [[("", NORMAL)]] * (room - len(shown))
    return [clip(line, width) for line in (top + shown + footer)][:height], scroll


# ── plans ───────────────────────────────────────────────────────────

# The board's lanes, in the order work moves; each lane holds the step
# states named beside it. A state no lane names goes to "other", shown.
LANES = (
    ("to do", ("planned", "waiting")),
    ("queued", ("queued",)),
    ("doing", ("active", "blocked")),
    ("delivered", ("delivered",)),
    ("done", ("done", "dropped")),
)
OTHER_LANE = "other"
# A step with no time from its job is drawn this long unless the plan says.
DEFAULT_EST_DAYS = 1.0
GANTT_LABEL_MAX = 34


def lane_of(state: str) -> str:
    for name, states in LANES:
        if state in states:
            return name
    return OTHER_LANE


def steps_of(plan: dict) -> list[dict]:
    steps = plan.get("steps")
    return [s for s in steps if isinstance(s, dict)] if isinstance(steps, list) else []


def text_of(value, default: str = NONE) -> str:
    return value if isinstance(value, str) and value else default


def plan_lines(record: dict | None, st: Status, scroll: int, width: int, height: int | None,
               ascii_only: bool = False, keys: Footer = PLAN_KEYS) -> tuple[list[Line], int]:
    top = [status_line("Plans", st, width, ascii_only)]
    footer = [[(footer_text(keys, width), DIM)]]
    body: list[Line] = []
    if record is None:
        body.append([(f"  {UNREAD} not read yet", DIM)])
    elif ok_data(record) is None:
        why = clean(not_read_why(record.get("why") or "no answer"))
        body += [[("  " + part, FAILED)] for part in wrap_cells(why, max(10, width - 4), indent="  ")]
    else:
        if stale(record):
            why = record.get("why") or "the last read failed"
            body.append([(fit(f"  stale{on_host(cause_key(why))}: {said_whole(why)}", width), WARN)])
        plans = [p for p in (ok_data(record).get("plans") or []) if isinstance(p, dict)]
        if not plans:
            # fabric-plan reads the plan files of the login it runs as: on
            # any but the coordinator's, none is the answer, not a fault.
            whose = ok_data(record).get("login")
            body.append([(fit(f"  no plans kept by {whose}" if isinstance(whose, str) and whose else "  no plans", width), DIM)])
        for plan in plans:
            body += plan_body(plan, st.now, width, ascii_only)
            body.append([("", NORMAL)])
    return framed(top, body, footer, scroll, width, height)


def plan_body(plan: dict, now: datetime.datetime, width: int, ascii_only: bool) -> list[Line]:
    steps = steps_of(plan)
    done = sum(1 for s in steps if s.get("state") == "done")
    head = f"{text_of(plan.get('id'), '?')}  {text_of(plan.get('title'), '')}"
    out: list[Line] = [[(fit(head, width), BOLD)],
                       [(fit(f"  {text_of(plan.get('status'))}{sep(ascii_only)}{done} of {len(steps)} steps done", width), DIM)]]
    out += board(steps, width, ascii_only)
    out.append([("", NORMAL)])
    out += gantt(steps, now, width, ascii_only)
    return out


def card(step: dict, ascii_only: bool = False) -> tuple[str, str]:
    state = text_of(step.get("state"), "unknown")
    lane = lane_of(state)
    # The lane says most of the state; the card says what the lane does not.
    mark = "" if state in (lane, "planned", "queued", "active", "delivered", "done") else f"{state}: "
    style = WARN if state in ("blocked", "unknown") else DIM if state == "dropped" else NORMAL
    return f"{text_of(step.get('id'), '?')} {mark}{text_of(step.get('title'), '')}{sep(ascii_only)}{text_of(step.get('owner'))}", style


def board(steps: list[dict], width: int, ascii_only: bool = False) -> list[Line]:
    """The steps by state: lanes side by side where they fit, one lane per
    line block where they do not. An empty lane is drawn, so the board
    keeps its shape from plan to plan."""
    lanes = [(name, [s for s in steps if lane_of(text_of(s.get("state"), "unknown")) == name]) for name, _ in LANES]
    other = [s for s in steps if lane_of(text_of(s.get("state"), "unknown")) == OTHER_LANE]
    if other:
        lanes.append((OTHER_LANE, other))
    col = (width - 2 - (len(lanes) - 1)) // len(lanes)
    if col >= 12:
        out: list[Line] = [[("  " + " ".join(pad(f"{name} ({len(ss)})", col, False) for name, ss in lanes), BOLD)]]
        for i in range(max(len(ss) for _, ss in lanes)):
            line: Line = [("  ", NORMAL)]
            for j, (_, ss) in enumerate(lanes):
                text, style = card(ss[i], ascii_only) if i < len(ss) else ("", NORMAL)
                line.append(((" " if j else "") + pad(text, col, False), style))
            out.append(line)
        return out
    out = []
    for name, ss in lanes:
        out.append([(fit(f"  {name} ({len(ss)})", width), BOLD)])
        for s in ss:
            text, style = card(s, ascii_only)
            out.append([(fit(f"    {text}", width), style)])
    return out


@dataclass(frozen=True)
class Span:
    start: datetime.datetime
    end: datetime.datetime
    estimated: bool


def spans(steps: list[dict], now: datetime.datetime) -> dict[str, Span]:
    """When each step ran, from its job's log, or, without that, an estimate:
    after the steps it waits for (or now, whichever is later), for its
    est_days. A step that started and has not finished runs to now."""
    by_id = {text_of(s.get("id"), f"#{i}"): s for i, s in enumerate(steps)}
    out: dict[str, Span] = {}

    def one(sid: str, seen: frozenset[str]) -> Span:
        if sid in out:
            return out[sid]
        s = by_id[sid]
        started, finished = parse_utc(s.get("started")), parse_utc(s.get("finished"))
        est = _num(s.get("est_days"))
        length = datetime.timedelta(days=est if est and est > 0 else DEFAULT_EST_DAYS)
        if started is not None:
            span = Span(started, max(finished or now, started), False)
        else:
            after = [one(d, seen | {sid}).end for d in (s.get("depends_on") or [])
                     if isinstance(d, str) and d in by_id and d not in seen and d != sid]
            begin = max([now] + after) if finished is None else finished - length
            span = Span(begin, begin + length if finished is None else finished, True)
        out[sid] = span
        return span

    for sid in by_id:
        one(sid, frozenset())
    return out


def gantt(steps: list[dict], now: datetime.datetime, width: int, ascii_only: bool) -> list[Line]:
    """One row per step: its label (id, owner, title, what it waits for),
    then its bar on a time axis shared by the plan, with a now-line. A
    bar from the job's times is solid; an estimate is hollow and says
    `est`, since its place is a guess."""
    if not steps:
        return [[("  no steps", DIM)]]
    ids = [text_of(s.get("id"), f"#{i}") for i, s in enumerate(steps)]
    sp = spans(steps, now)
    lo = min([now] + [x.start for x in sp.values()])
    hi = max([now] + [x.end for x in sp.values()])
    label_w = min(GANTT_LABEL_MAX, max(12, width // 3))
    axis_w = max(4, width - label_w - 2 - 4)   # room for " est"
    total = max((hi - lo).total_seconds(), 1.0)

    def x(t: datetime.datetime) -> int:
        return min(axis_w - 1, max(0, int((t - lo).total_seconds() / total * (axis_w - 1))))

    solid, hollow = (BAR_ASCII, HOLLOW_ASCII) if ascii_only else (BAR, HOLLOW)
    now_mark = NOW_MARK_ASCII if ascii_only else NOW_MARK
    now_x = x(now)
    out: list[Line] = [[(pad(f"step{sep(ascii_only)}owner", label_w, False) + "  ", BOLD),
                        (axis_line(lo, hi, now, axis_w, now_x), DIM)]]
    for sid, s in zip(ids, steps):
        span = sp[sid]
        a, b = x(span.start), x(span.end)
        row = [" "] * axis_w
        for i in range(a, max(a, b) + 1):
            row[i] = hollow if span.estimated else solid
        if row[now_x] == " ":
            row[now_x] = now_mark
        deps = [d for d in (s.get("depends_on") or []) if isinstance(d, str)]
        label = f"{sid} {text_of(s.get('owner'))} {text_of(s.get('title'), '')}"
        if deps:
            label += f" ⇠{','.join(deps)}" if not ascii_only else f" <-{','.join(deps)}"
        state = text_of(s.get("state"), "unknown")
        style = WARN if state in ("blocked", "unknown") else DIM if span.estimated or state == "dropped" else NORMAL
        out.append([(pad(label, label_w, False) + "  ", NORMAL), ("".join(row), style),
                    (" est" if span.estimated else "", DIM)])
    out.append([(fit(f"  {now_mark} now {clock(now.isoformat(), now)}{sep(ascii_only)}solid: from the job's log{sep(ascii_only)}"
                     f"{hollow} est: no time recorded, drawn after what it waits for", width), DIM)])
    return out


def axis_line(lo: datetime.datetime, hi: datetime.datetime, now: datetime.datetime, width: int, now_x: int) -> str:
    left, right = clock(lo.isoformat(), now), clock(hi.isoformat(), now)
    gap = width - cells(left) - cells(right)
    return left + " " * max(1, gap) + right if gap >= 1 else left


# ── pull requests ───────────────────────────────────────────────────

def verdict_style(verdict: str) -> str:
    if verdict.startswith("BLOCKED") or "held" in verdict:
        return WARN
    if verdict.startswith("MERGEABLE"):
        return BOLD
    return NORMAL


def pr_rows(data: dict | None) -> list[dict]:
    rows = (data or {}).get("prs")
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def pr_entry(p: dict, width: int, ascii_only: bool = False) -> list[Line]:
    num = pr_number(p.get("number", p.get("pr")))
    label = f"#{num}" if num else "no PR"
    repo = text_of(p.get("repo"), "")
    title = text_of(p.get("title"), text_of(p.get("branch"), ""))
    first = f"    {label}  {repo + '  ' if repo else ''}{title}"
    out: list[Line] = [[(fit(first, width), NORMAL)]]
    facts = []
    if isinstance(p.get("work_commits"), int):
        facts.append(f"{p['work_commits']} work, {p.get('fix_commits') or 0} fix")
    elif isinstance(p.get("ahead"), int):
        facts.append(f"{p['ahead']} ahead")
    for key, name in (("checks", "checks"), ("review", "review"), ("armed", "armed")):
        if isinstance(p.get(key), str) and p[key]:
            facts.append(f"{name} {p[key]}")
    if p.get("draft") is True:
        facts.append("draft")
    if facts:
        out.append([(fit("      " + sep(ascii_only).join(facts), width), DIM)])
    verdict = p.get("verdict")
    if isinstance(verdict, str) and verdict:
        out.append([(fit(f"      {verdict}", width), verdict_style(verdict))])
    elif num:
        out.append([(fit("      no gate verdict", width), DIM)])
    return out


def split_prs(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """(pull requests, pushed branches without one): pr-gate's in-flight
    rows are both, and a branch is work in flight, not a PR at a gate."""
    prs = [r for r in rows if pr_number(r.get("number", r.get("pr")))]
    return prs, [r for r in rows if not pr_number(r.get("number", r.get("pr")))]


def pr_count(n: int) -> str:
    return "no PR" if n == 0 else f"{n} PR{'s' if n > 1 else ''}"


def bare_line(bare: list[dict], width: int) -> list[Line]:
    if not bare:
        return []
    n = len(bare)
    return [[(fit(f"    + {n} pushed branch{'es' if n > 1 else ''} without a PR", width), DIM)]]


def stale_caveat(rec: dict | None, now: datetime.datetime) -> str:
    if not stale(rec):
        return ""
    why = rec.get("why") or "the last read failed"
    # The view names no host: one host's cause says it, as a `?` line does.
    return f"  {STALE} stale, read {age(rec.get('at'), now)}{on_host(cause_key(why))}: {said_whole(why)}"


def pr_caveat(data: dict) -> str:
    if data.get("prs_ok") is False or data.get("fetch_ok") is False:
        return "  (as of the last fetch: GitHub or origin did not answer)"
    if data.get("gate_ok") is False:
        return f"  (gate not read: {text_of(data.get('gate_why'), 'no answer')})"
    return ""


def why_lines(text: str, width: int) -> list[Line]:
    """A failed list's line, wrapped whole under its owner's indent: the
    cause rule puts the remedy after the cause, so a cut would lose the
    one part a person can act on."""
    return [[("  " + part, FAILED)] for part in wrap_cells(clean(text), max(10, width - 2), indent="  ")]


def prs_lines(agents: list[Agent], unplaced: dict | None, st: Status, scroll: int, width: int,
              height: int | None, keys: Footer = PRS_KEYS, ascii_only: bool = False) -> tuple[list[Line], int]:
    """In-flight pull requests by owner, each with the gate's verdict. An
    agent with none is left out; one whose PRs were not read is said."""
    body: list[Line] = []
    shown = 0
    unread = [a.login for a in agents if a.sections.get("prs") is None]
    for a in agents:
        rec = a.sections.get("prs")
        if rec is None:
            continue
        data = ok_data(rec)
        if data is None:
            # The view names no host: `on <host>` after the agent, as the
            # board's footer gives it after the count (spec 10).
            why = rec.get("why") or "no answer"
            body += why_lines(f"{a.login}{on_host(cause_key(why))}: not read: {said_whole(why)}", width)
            continue
        prs, bare = split_prs(pr_rows(data))
        if not prs and not bare:
            continue
        shown += len(prs)
        mark = stale_caveat(rec, st.now) or pr_caveat(data)
        body.append([(a.login, BOLD), (f"{sep(ascii_only)}{pr_count(len(prs))}{mark}", WARN if mark else DIM)])
        for p in prs:
            body += pr_entry(p, width, ascii_only)
        body += bare_line(bare, width)
    others, others_bare = split_prs(pr_rows(ok_data(unplaced)))
    if failed(unplaced):
        body += why_lines(f"not a placed agent's: {not_read_why(unplaced.get('why') or 'no answer')}", width)
    elif others or others_bare:
        shown += len(others)
        mark = stale_caveat(unplaced, st.now) or pr_caveat(ok_data(unplaced) or {})
        body.append([("not a placed agent's", BOLD), (f"{sep(ascii_only)}{pr_count(len(others))}{mark}", WARN if mark else DIM)])
        for p in others:
            body += [[(fit(f"    {text_of(p.get('owner'), '?')}", width), DIM)]] + pr_entry(p, width, ascii_only)
        body += bare_line(others_bare, width)
    if unread:
        body.append([(fit(f"  {UNREAD} not read yet for {len(unread)} agent(s)", width), DIM)])
    if not body:
        body = [[("  no pull requests in flight", DIM)]]
    # fleet.py reads the gate in agent-fabric's checkout only; each row's
    # repo says so too, but the scope belongs where the count is.
    top = [status_line(f"Pull requests in flight{sep(ascii_only)}{shown}", st, width, ascii_only),
           [(fit("agent-fabric only: other repositories are not read", width), DIM)]]
    return framed(top, body, [[(footer_text(keys, width), DIM)]], scroll, width, height)


# ── job detail (spec C2) ────────────────────────────────────────────
#
# The jobs op's record of one job (agent-fabric control/jobs.py: id, state,
# title, project, topic, priority, source as its kind, blocked_on,
# artifacts, updated, and blockers/cleared where checkable). What it does
# not send yet is said so in its section, never drawn as none.

# A section empty because its source does not carry the value is neither
# `…` nor a failure (spec C2): `not kept` where the source holds no such
# value, `not sent yet` where the account has it and the ops do not send
# it. Each reason is said whole once, and pointed at after that.
NOT_KEPT = "not kept"
NOT_SENT = "not sent yet"
CLOSED_KEEPS_NONE = "the closed jobs list does not keep it"
OP_SENDS_NONE = "the jobs op does not send it"
NOT_JOINED = "jobs and PRs are not joined yet"
JOB_FIELDS_CLOSED = ("id", "title", "state", "topic", "project", "updated")
# A branch or worktree key present and null or empty: a value, not a reason,
# so it is said in each section where it holds and never pointed at.
NONE_ON_RECORD = "none on record"
NOT_A_TIME = "fetched is not a time"
NOT_A_JOB_ID = "the job's id is not one the deck asks about"


def fetched_time(value) -> datetime.datetime | None:
    """The `worktree` op's `fetched` as a time, only from an ISO 8601
    string that carries its zone. view_render.parse_utc reads a zone-less
    stamp as UTC, which here would claim a time the op did not say."""
    if not isinstance(value, str) or not value:
        return None
    try:
        t = datetime.datetime.fromisoformat(value.replace("Z", "+00:00") if value.endswith("Z") else value)
        if t.tzinfo is None or t.utcoffset() is None:
            return None
        # A stamp at the calendar's edge with an offset that carries it
        # past year 1 or 9999 parses, and only its move to UTC overflows.
        return t.astimezone(datetime.timezone.utc)
    except (ValueError, OverflowError):
        return None


def fetched_ending(reply: dict, login: str, now: datetime.datetime) -> str:
    """How old the push and ahead words are (spec C2 item 6): the time the
    ref `ahead` counts from last moved, in UTC, cut to the minute and
    never rounded up, so the line never claims a newer time than the op
    read. The deck never fetches, so the words are never dated by the read."""
    if "fetched" not in reply:
        # An op from before `fetched`: its refs are as old as that
        # account's last fetch, which is all the deck can say.
        return f" as of {clean(login)}'s last fetch"
    value = reply["fetched"]
    if value is None:
        return ", time not known"
    t = fetched_time(value)
    if t is None:
        return f", time not read: {NOT_A_TIME}"
    if t.date() == now.astimezone(datetime.timezone.utc).date():
        return f" as of {t.strftime('%H:%MZ')}"
    return f" as of {t.strftime('%Y-%m-%d %H:%MZ')}"


def push_words(reply: dict) -> str:
    """`pushed` and `ahead` as the op counted them. `ahead` counts from the
    pushed ref when `pushed` is true and from the default branch otherwise,
    so the words name the base. Only a value the reply carried is shown:
    an unknown is said unknown, never `not pushed` or `ahead 0`."""
    pushed = reply.get("pushed")
    ahead = reply.get("ahead")
    ahead = ahead if isinstance(ahead, int) and not isinstance(ahead, bool) and ahead >= 0 else None
    if pushed is True:
        if ahead == 0:
            return "pushed"
        return "pushed, ahead unknown" if ahead is None else f"pushed, ahead {ahead} of the pushed branch"
    words_ = "not pushed" if pushed is False else "push state unknown"
    return f"{words_}, ahead unknown" if ahead is None else f"{words_}, ahead {ahead} of the default branch"


def wrap_path(path: str, width: int) -> list[str]:
    """A path in lines of at most `width` cells, broken only after a `/`,
    and a part wider than a line on its own at the line's edge. Walked by
    cells and never split on whitespace: a space is part of the path, and
    wrap_cells would break at it, collapse a run of them and drop a leading
    one, so the lines would no longer join into the path (spec C2 item 7,
    revised j329)."""
    width = max(1, width)
    parts = []
    start = 0
    for i, c in enumerate(path):
        if c == "/":
            parts.append(path[start:i + 1])
            start = i + 1
    if start < len(path):
        parts.append(path[start:])
    lines: list[str] = []
    line = ""
    for part in parts:
        if cells(line + part) <= width:
            line += part
            continue
        if line:
            lines.append(line)
        while cells(part) > width:
            # One character wider than the line still goes, on its own line:
            # every character of the path is drawn.
            head = take(part, width) or part[0]
            lines.append(head)
            part = part[len(head):]
        line = part
    if line or not lines:
        lines.append(line)
    return lines


def branch_and_worktree(j: dict, read: WorktreeRead | None, login: str, now: datetime.datetime, width: int,
                        unsent: Callable[[str], list[Line]]) -> tuple[list[Line], list[Line]]:
    """C2's Branch and Worktree sections of an open job: the name and the
    path from the jobs op, the rest from the job's `worktree` ask. A key
    the jobs op did not send is `unsent`'s; a key sent null or empty is
    none on record. A failure is said whole once, in Branch where Branch
    names a branch, and pointed at from Worktree."""
    room = max(10, width - 4)

    def lines(text: str, style: str) -> list[Line]:
        return [[("  " + part, style)] for part in wrap_cells(clean(text), room, indent="  ")]

    none = [[(f"  {NONE_ON_RECORD}", DIM)]]
    on_record = "worktree" in j and recorded(j["worktree"]) is not None
    asked = worktree_asked(j)
    if on_record and not asked:
        # A path on record for an id the deck never puts in an ask's argv
        # (vr.job_id): not read, said so, never `…` for an ask never made.
        read = WorktreeRead(why=NOT_A_JOB_ID)
    reply, why = worktree_answer(read) if on_record and read is not None else (None, None)
    name = recorded(j.get("branch"))

    if "branch" not in j:
        branch = unsent("Branch")
    elif name is None:
        # The op's ahead and pushed would describe no recorded branch.
        branch = none
    else:
        branch = lines(name, NORMAL)
        if on_record and read is None:
            branch += [[(f"  {UNREAD}", DIM)]]
        elif why is not None:
            branch += lines(f"not read: {why}", FAILED)
        elif reply is not None and reply["state"] != "missing":
            branch += lines(push_words(reply) + fetched_ending(reply, login, now), NORMAL)
    said_in_branch = why is not None and name is not None and "branch" in j

    if "worktree" not in j:
        tree = unsent("Worktree")
    elif not on_record:
        tree = none
    else:
        # Alone on its line, broken after a `/` where it is wider than the
        # pane, never cut: it is there to be copied whole (spec C2 item 7).
        tree = [[("  " + part, NORMAL)] for part in wrap_path(clean(j["worktree"]), max(1, width - 2))]
        if read is None:
            tree += [[(f"  {UNREAD}", DIM)]]
        elif why is not None:
            tree += [[("  not read (see Branch)", FAILED)]] if said_in_branch else lines(f"not read: {why}", FAILED)
        elif reply["state"] == "dirty":
            n = changed_count(reply)
            tree += [[("  dirty" if n is None else f"  dirty: {n} changed", WARN)]]
        elif reply["state"] == "missing":
            tree += [[("  missing", WARN)]]
        else:
            tree += [[("  clean", NORMAL)]]
    return branch, tree


def find_job(jobs_rec: dict | None, closed_rec: dict | None, job_id: str) -> tuple[dict | None, bool, bool]:
    """(the job, whether it came from the closed list, whether its absence
    is known): only both lists read can say a job is not listed."""
    for j in open_jobs(ok_data(jobs_rec)):
        if j.get("id") == job_id:
            return j, False, False
    closed = (ok_data(closed_rec) or {}).get("closed")
    for j in closed if isinstance(closed, list) else []:
        if isinstance(j, dict) and j.get("id") == job_id:
            return j, True, False
    return None, False, ok_data(jobs_rec) is not None and ok_data(closed_rec) is not None


def words(value) -> str:
    return clean(" ".join(value.split())) if isinstance(value, str) and value.strip() else NONE


def job_title_lines(login: str, host: str, job_id: str, state: str, priority: str | None, title: str | None,
                    st: Status, width: int, j: str) -> list[Line]:
    return job_title(login, host, job_id, state, priority, title, st, width, j)[0]


def job_title(login: str, host: str, job_id: str, state: str, priority: str | None, title: str | None,
              st: Status, width: int, j: str) -> tuple[list[Line], bool]:
    """(the title lines, whether line 1 still holds `@ <host>`): a why on
    this screen names its host once the title no longer does (spec 10).

    Spec C2's title lines. Line 1 gives up, whole and in this order:
    the paused hint, the reading tail, the priority, the host (the agent
    view names it), the long status words; then the login moves to line
    2, then the state, then the job id. A job id names a job only with
    its login, so the login moves down whole rather than being cut, and
    the job id and state stay on line 1 longest: they tell this screen
    from the next. Line 2 is what moved, each part on the line before it
    where it fits and on a new line where not, then ` · ` and the job's
    title, wrapped whole. A closed-only job has no priority piece: its
    list keeps none, and `?` would read as failed."""
    # Measured as drawn: a format character counts no cell but is drawn as
    # one, and would push the age off a line that measured as fitting.
    login, at, job_id, state = clean(login), f" @ {clean(host)}", clean(job_id), clean(state)
    rest = f"{j}{job_id}{j}{state}"
    prio = f"{j}{priority}" if priority is not None else ""
    droppable = ([f"{login}{at}{rest}"] if prio else []) + [f"{login}{rest}"]
    steps = [*leading_steps(f"{login}{at}{rest}{prio}", droppable, len(droppable)),
             Step(f"{job_id}{j}{state}", (login,)), Step(job_id, (login, state)),
             Step("", (login, job_id, state))]
    line1, step = ordered_line_one(steps, st, width, j)
    # The host is dropped, never moved below: line 1 names it or nothing does.
    holds_host = at in step.title
    out: list[Line] = [line1]
    below: list[Line] = []
    style = line1[0][1]
    for piece in step.moved:
        flow(below, [(cut_name(piece, width) if piece == login else piece, style)], j, width)
    words_ = title.split() if title else []
    if below and words_:
        # The title goes on after what moved down, as many words as fit
        # there, and wraps whole under it.
        room = width - line_cells(below[-1]) - cells(j)
        taken: list[str] = []
        while words_ and cells(" ".join(taken + words_[:1])) <= room:
            taken.append(words_.pop(0))
        if taken:
            below[-1] = below[-1] + [(j, style), (" ".join(taken), NORMAL)]
        if words_ and taken:
            # Every line after the title's first is indented, as when nothing moved.
            below += [[("  " + part, NORMAL)] for part in wrap_cells(" ".join(words_), max(1, width - 2))]
        elif words_:
            below += [[(part, NORMAL)] for part in wrap_cells(" ".join(words_), width, indent="  ")]
        return out + below, holds_host
    return out + below + [[(part, NORMAL)] for part in wrap_cells(" ".join(words_), width, indent="  ")], holds_host


def open_list_line(jobs_rec: dict | None, source: dict | None, named=frozenset()) -> tuple[str, str]:
    """(text, style) of the line under a closed-only job's title when the
    open list is not read: a reopened job is in the open list only, so
    "closed" is the closed list's word, not a fact about now. The mark is
    the cell's: `?` failed, `…` not read yet. A cause the stale line above
    already gives is pointed at, so it is said once. Its host is said
    where the title does not name it (`named`)."""
    if not failed(jobs_rec):
        return f"{UNREAD} open jobs not read yet; a reopened job still shows closed here", WARN
    why = jobs_rec.get("why") or "no answer"
    if stale(source) and cause_key(source.get("why") or "no answer") == cause_key(why):
        return f"{NOT_READ} open jobs not read (same cause as above). A reopened job still shows closed here.", FAILED
    return (f"{NOT_READ} open jobs {not_read_why(why, named).rstrip('.')}. A reopened job still shows closed here.",
            FAILED)


def job_lines(login: str, host: str, job_id: str, jobs_rec: dict | None, closed_rec: dict | None, st: Status,
              width: int, ascii_only: bool = False, worktree: WorktreeRead | None = None) -> list[Line]:
    """One job's nine sections, in the spec's order, every line: a
    snapshot."""
    top, body = job_parts(login, host, job_id, jobs_rec, closed_rec, st, width, ascii_only, worktree)
    return [fit_line(line, width) for line in top + body]


def job_screen(login: str, host: str, job_id: str, jobs_rec: dict | None, closed_rec: dict | None, st: Status,
               scroll: int, width: int, height: int, keys: Footer, ascii_only: bool = False,
               gone: str | None = None, worktree: WorktreeRead | None = None) -> tuple[list[Line], int]:
    """Job detail in a pane, and the scroll it was drawn at: the title
    lines stay at the top, as every view's status line, and the sections
    scroll under them. `gone` is the time both lists, read, stopped
    holding the job (spec C2): the records passed are then the last ones
    that held it, drawn DIM under a line that says so."""
    top, body = job_parts(login, host, job_id, jobs_rec, closed_rec, st, width, ascii_only, worktree)
    if gone is not None:
        found = find_job(jobs_rec, closed_rec, job_id)[0] is not None
        line = [[(part, WARN)] for part in wrap_cells(
            clean(f"{job_id} is no longer listed by {login}'s jobs (as of {gone})"), width, indent="  ")]
        # The line first, and every last value under it DIM, the title's
        # state and `live` included, so none reads as current (spec C2).
        # Without a last value there is nothing to keep, and no title or
        # section claims that a read which was made was not (#83 r2 F10).
        dim = lambda lines: [[(text, DIM) for text, _ in ln] for ln in lines]  # noqa: E731
        top, body = (line + dim(top), dim(body)) if found else (line, [])
    return framed(top, body, [[(footer_text(keys, width), DIM)]], scroll, width, height)


def job_parts(login: str, host: str, job_id: str, jobs_rec: dict | None, closed_rec: dict | None, st: Status,
              width: int, ascii_only: bool = False,
              worktree: WorktreeRead | None = None) -> tuple[list[Line], list[Line]]:
    """(title lines, sections) of one job. A job no list could be read for
    draws every section as not read, under one banner: the one refusal
    blocks them all. `worktree` is the job's `worktree` ask as answered,
    None while it is out or was never made."""
    j_ = sep(ascii_only)
    dot = j_.strip()
    job, closed, _ = find_job(jobs_rec, closed_rec, job_id)
    pairs = [(n, r.get("why") or "no answer") for n, r in (("jobs", jobs_rec), ("closed_jobs", closed_rec)) if failed(r)]
    causes = shared_causes(pairs, least=1 if job is None else 2)
    j = job or {}
    state = words(j.get("state")) if job else NOT_READ
    priority = None if job and closed else words(j.get("priority")) if job else NOT_READ
    title, holds_host = job_title(login, host, job_id, state, priority, words(j.get("title")) if job else None,
                                  st, width, j_)
    # A why names its host once C2's drop order has taken `@ <host>` off
    # line 1, and not while the title still names it (spec 10).
    named = frozenset({host}) if holds_host else frozenset()
    top = [*title, *banner_lines(causes, width, MORE_IN_SECTIONS, named=named)]
    if job is not None:
        source = closed_rec if closed else jobs_rec
        # No banner can stand above a found job: its own list was read, so at
        # most one list failed, and a banner needs two. The why that bears on
        # this job is said here; a failed closed list says nothing about a job
        # the open list holds, so it is not.
        if stale(source):
            why = source.get("why") or "no answer"
            failed_on = f"the fresh read failed{on_host(cause_key(why), named)}"
            top += [[(part, WARN)] for part in
                    wrap_cells(clean(f"{STALE} stale: the last good value; {failed_on}: {said_whole(why)}"), width,
                               indent="  ")]
        if closed and ok_data(jobs_rec) is None:
            text, style = open_list_line(jobs_rec, source, named)
            # Wrapped whole, never cut: the remedy is at its end.
            top += [[(part, style)] for part in wrap_cells(clean(text), width, indent="  ")]

    said: dict[tuple[str, str], str] = {}

    def empty(word: str, why: str, title: str, lead: str = "") -> list[Line]:
        """`<word>: <why>` the first time a reason is given, wrapped whole,
        then pointed at from each later section, so each is read once."""
        first = said.setdefault((word, why), title)
        text = f"{lead}{word}: {why}" if first == title else f"{lead}{word} (see {first})"
        return [[("  " + part, DIM)] for part in wrap_cells(text, max(10, width - 4), indent="  ")]

    def missing(title: str) -> list[Line]:
        """Why a section has no value: the source that does not carry it,
        or the list that could not be read."""
        if job is not None:
            # A closed-only job's list keeps none of these; that holds even
            # for a value an op does not send yet, so `not kept` wins.
            return empty(NOT_KEPT, CLOSED_KEEPS_NONE, title)
        for rec in (jobs_rec, closed_rec):
            if sees_top(rec, causes):
                return [[(f"  {SEE_TOP}", FAILED)]]
        rec = jobs_rec if failed(jobs_rec) else closed_rec
        if failed(rec):
            text = clean(not_read_why(rec.get("why") or "no answer", named))
            return [[("  " + part, FAILED)] for part in wrap_cells(text, max(10, width - 4), indent="  ")]
        return [[(f"  {UNREAD} not read yet", DIM)]]

    def unsent(title: str, why: str = OP_SENDS_NONE) -> list[Line]:
        return empty(NOT_SENT, why, title) if job is not None and not closed else missing(title)

    def known(*fields) -> bool:
        return job is not None and (not closed or all(f in JOB_FIELDS_CLOSED for f in fields))

    body: list[Line] = []

    def section(title: str, lines: list[Line]) -> None:
        if body:
            body.append([("", NORMAL)])
        body.append([(title, BOLD)])
        body.extend(lines)

    section("Project and topic", [[(f"  project {words(j.get('project'))} {dot} topic {words(j.get('topic'))}", NORMAL)]]
            if known("project", "topic") else missing("Project and topic"))
    section("Source", [[(f"  {words(j.get('source'))}", NORMAL)]] if known("source") else missing("Source"))
    if known("blocked_on"):
        waiting = [[(f"  blocked on {words(j.get('blocked_on'))}", WARN)]] if j.get("blocked_on") else \
            [[("  not blocked", DIM)]]
        for b in j.get("blockers") or []:
            if isinstance(b, dict):
                detail = f" {dot} {words(b.get('detail'))}" if b.get("detail") else ""
                waiting.append([(f"  {words(b.get('spec'))} {words(b.get('state'))}{detail}", NORMAL)])
        if j.get("cleared") is True:
            waiting.append([("  cleared: every checkable blocker passed", NORMAL)])
        section("Waiting", waiting)
    else:
        section("Waiting", missing("Waiting"))
    if known("artifacts"):
        arts = j.get("artifacts") if isinstance(j.get("artifacts"), list) else []
        section("Artifacts", [[(f"  {words(a) if isinstance(a, str) else clean(str(a))}", NORMAL)] for a in arts]
                or [[("  none", DIM)]])
    else:
        section("Artifacts", missing("Artifacts"))
    if job is not None and not closed:
        branch_lines, worktree_lines = branch_and_worktree(j, worktree, login, st.now, width, unsent)
        section("Branch", branch_lines)
        section("Worktree", worktree_lines)
    else:
        section("Branch", unsent("Branch"))
        section("Worktree", unsent("Worktree"))
    # The ops make no job-to-PR join yet (spec Q-P4): its own reason.
    section("PR", unsent("PR", NOT_JOINED))
    if job is not None:
        updated = j.get("updated")
        when = f"{clock(updated, st.now)} ({age(updated, st.now)})" if parse_utc(updated) else NONE
        # Only the missing value carries the word; updated is in both lists.
        title = "Created and updated"
        created = (empty(NOT_KEPT, CLOSED_KEEPS_NONE, title, "created: ") if closed
                   else empty(NOT_SENT, OP_SENDS_NONE, title, "created: "))
        section(title, created + [[(f"  updated {when}", NORMAL)]])
    else:
        section("Created and updated", missing("Created and updated"))
    return top, [[("", NORMAL)]] + body


# ── PR detail (spec C3) ─────────────────────────────────────────────

PR_SECTIONS = ("Title, state and author", "Gate facts", "Description", "Reviews and threads", "Commits and files")
NO_PR_READER = "not read: no PR detail reader yet"


def pr_detail_lines(repo: str, number: int, st: Status, width: int, ascii_only: bool = False) -> list[Line]:
    """C3's five sections, each said not read: nothing reads a PR's detail
    yet (spec Q-P6), and saying so is the screen until something does."""
    out: list[Line] = [status_line(f"{clean(repo)}#{number}", st, width, ascii_only)]
    for title in PR_SECTIONS:
        out += [[("", NORMAL)], [(title, BOLD)], [(f"  {NO_PR_READER}", DIM)]]
    return [fit_line(line, width) for line in out]
