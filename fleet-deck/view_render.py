"""Fleet views: what the board and the agent view say, laid out as lines.

Pure: records in, lines out. A record is fleet.py's section record
({"status": "ok", "src", "at", "data"} or {"status": "failed", "src", "at",
"why"}); a section not read yet, from the cache or a fetch, is None. The
curses loop in fabric_view.py only paints what this module returns, so every
word a person reads is tested here without a terminal.

A line is a list of segments (text, style). Styles are names the painter
maps to attributes: every state they carry is also in the text, so the
views read the same without colour (NO_COLOR, a monochrome terminal).
"""

from __future__ import annotations

import datetime
import re
import unicodedata
from dataclasses import dataclass, field, replace

Seg = tuple[str, str]
Line = list[Seg]

NORMAL = "normal"
DIM = "dim"
BOLD = "bold"
SELECTED = "selected"
FAILED = "failed"
WARN = "warn"
# A session waits on a person; a job waits on something that is not one.
# Each is drawn beside its word, never as a colour alone.
NEEDS = "needs"
WAITING = "waiting"

# A cell no source has answered for yet, from the cache or a fetch.
UNREAD = "…"
# A cell whose section failed for this agent; the why is in the footer
# (board) or beside the section (agent view).
NOT_READ = "?"
NONE = "-"
# After a value that is fleet.py's last good one, kept while a fresh read
# fails: a mark in the text, so it reads without colour and on the
# selected row, explained where the screen says why.
STALE = "~"

SPARK = "▁▂▃▄▅▆▇█"
SPARK_ASCII = "_.-=+*#@"

# A footer names a screen's four most used keys and `?`, which lists every
# key the screen takes (help_lines): the footer is one line on every screen,
# however many keys the screens grow.
HELP_KEY = "? keys"


@dataclass(frozen=True)
class Key:
    """One footer key. A footer is data, not a string, because the spec
    (section 8, "Every footer") gives keys up whole in a stated order, and an
    order read back out of text would break on the operator's own spelling of
    item D's key. Lowest `rank` is given up first; `keep` keys are never
    given up, and `short` is what a kept key shrinks to when it alone is
    still too wide (the word goes, the key stays)."""
    label: str
    rank: int = 0
    keep: bool = False
    short: str | None = None


Footer = tuple[Key, ...]
HELP = Key(HELP_KEY, 0, keep=True)
HARNESS = Key("prefix+a harness", 0, keep=True, short="prefix+a")


def make_footer(*labels: "str | Key", drop: tuple[int, ...] | None = None) -> Footer:
    """`labels` in display order; `drop` names positions in the order they are
    given up (positions, not texts: the labels may hold any spelling), and
    where a screen states none the keys go from the right."""
    keys = [k if isinstance(k, Key) else Key(k) for k in labels]
    order = drop if drop is not None else tuple(reversed(range(len(keys))))
    ranks = {at: n for n, at in enumerate(order)}
    return tuple(k if k.keep else replace(k, rank=ranks[at]) for at, k in enumerate(keys))


def _joined(keys: "list[str]") -> str:
    return "  ".join(keys)


def whole(keys: Footer) -> str:
    return _joined([k.label for k in keys])


def footer_text(keys: Footer, width: int) -> str:
    """The footer on one line of `width`: every key whole, else the droppable
    keys given up one at a time in rank order, never put back; then the kept
    keys shortened; `fit` only where even that overflows, so nothing does."""
    shown = list(keys)
    for key in sorted((k for k in keys if not k.keep), key=lambda k: k.rank):
        if cells(_joined([k.label for k in shown])) <= width:
            break
        shown.remove(key)
    text = _joined([k.label for k in shown])
    if cells(text) <= width:
        return text
    return fit(_joined([k.short or k.label for k in shown]), width)


BOARD_KEYS = make_footer("↑↓ select", "Enter agent", "n/N needs you", "q close", HELP, drop=(3, 2, 1, 0, 4))
AGENT_KEYS = make_footer("↑↓ scroll", "r refetch", "Esc back", "q close", HELP)
OVERLAY_KEYS = make_footer("↑↓ scroll", "r refetch", "q close", HELP)
# The agent pane of an account tab: nothing to close, and the way back to the
# harness is the toggle's chord (README, Views). The chord stays in the
# footer: it is the only way out of the pane.
TAB_KEYS = make_footer("↑↓ scroll", "r refetch", HARNESS, HELP, drop=(1, 0, 2, 3))
# With a job row to select (C1), the arrows move the selection and Enter
# opens it: those two take the footer's first places, and `r` moves to `?`.
AGENT_JOB_KEYS = make_footer("↑↓ job", "Enter open", "Esc back", "q close", HELP)
OVERLAY_JOB_KEYS = make_footer("↑↓ job", "Enter open", "q close", HELP)
TAB_JOB_KEYS = make_footer("↑↓ job", "Enter open", HARNESS, HELP, drop=(1, 0, 2, 3))
# Job detail (C2), at depth in every context (C4).
JOB_KEYS = make_footer("↑↓ scroll", "r refetch", "Esc back", "q close", HELP)
JOB_TAB_KEYS = make_footer("↑↓ scroll", "Esc back", HARNESS, HELP)

# The keys every scrolling screen takes, as `move` reads them.
SCROLL_HELP = (("↑ ↓, k j", "scroll a line"), ("PgUp PgDn", "scroll a page"),
               ("Home End, g G", "to the top, to the bottom"))
QUIT_HELP = ("q, Ctrl+C", "close the pane")
REFETCH_HELP = ("r", "refetch this screen's sections")
SELF_HELP = ("?", "this list; any key closes it")
AGENT_HELP = (*SCROLL_HELP, REFETCH_HELP, ("Esc, Backspace, h", "back to the board"), QUIT_HELP, SELF_HELP)
OVERLAY_HELP = (*SCROLL_HELP, REFETCH_HELP, ("Esc", "close the overlay"), QUIT_HELP, SELF_HELP)
HARNESS_HELP = ("prefix+a", "the harness (FleetDeck's chord, not this pane's)")
TAB_HELP = (*SCROLL_HELP, REFETCH_HELP, HARNESS_HELP,
            ("q, Esc", "nothing here: the pane cannot close itself"), SELF_HELP)
# The arrows' line where a job row can be selected (C1, R3): the rest of
# SCROLL_HELP still scrolls.
JOB_SELECT_HELP = (("↑ ↓, k j", "the previous, the next job; a line where no job is in sight"),
                   *SCROLL_HELP[1:], ("Enter", "open the selected job"))
JOB_BACK_HELP = ("Esc, Backspace", "back to the agent view")


def job_shell_keys(key: str, in_tab: bool) -> Footer:
    """Job detail's footer with item D's key: four keys, as every footer.
    `r` gives its place and stays in `?`; in the tab the footer had three.
    D's key outlasts the arrows, which are any pane's habit and the footer
    is the only place outside `?` that says D exists."""
    if in_tab:
        return make_footer("↑↓ scroll", "Esc back", HARNESS, f"{key} shell", HELP, drop=(1, 0, 3, 2, 4))
    return make_footer("↑↓ scroll", f"{key} shell", "Esc back", "q close", HELP, drop=(3, 2, 0, 1, 4))


def shell_help(key: str) -> tuple[str, str]:
    # K1: spec section 6 "The words" (j324); 50 cells, whole at 80 columns.
    return (key, "open the shell of this job's account in a new pane")
JOB_HELP = (*SCROLL_HELP, REFETCH_HELP, JOB_BACK_HELP, QUIT_HELP, SELF_HELP)
JOB_TAB_HELP = (*SCROLL_HELP, REFETCH_HELP, JOB_BACK_HELP, HARNESS_HELP,
                ("q", "nothing here: the pane cannot close itself"), SELF_HELP)


# ── values ──────────────────────────────────────────────────────────

def ok_data(record: dict | None) -> dict | None:
    """The record's value: an answer, or the last good one fleet.py keeps
    while a fresh read fails within the section's stale window."""
    if isinstance(record, dict) and record.get("status") in ("ok", "stale") and isinstance(record.get("data"), dict):
        return record["data"]
    return None


def stale(record: dict | None) -> bool:
    return isinstance(record, dict) and record.get("status") == "stale" and ok_data(record) is not None


def failed(record: dict | None) -> bool:
    return isinstance(record, dict) and record.get("status") == "failed"


def parse_utc(stamp) -> datetime.datetime | None:
    if not isinstance(stamp, str) or not stamp:
        return None
    try:
        t = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)


def clock(stamp, now: datetime.datetime) -> str:
    """A UTC time as the person compares it with now: HH:MMZ today, else the
    date. Always UTC, because every source stamps UTC and two time zones on
    one screen would be read as two times."""
    t = parse_utc(stamp)
    if t is None:
        return NONE
    t = t.astimezone(datetime.timezone.utc)
    if t.date() == now.astimezone(datetime.timezone.utc).date():
        return t.strftime("%H:%MZ")
    return t.strftime("%b %d")


def age(stamp, now: datetime.datetime) -> str:
    t = parse_utc(stamp)
    if t is None:
        return "never"
    s = int((now - t).total_seconds())
    if s < 0:
        return "just now"
    if s < 60:
        return f"{s} s ago"
    if s < 3600:
        return f"{s // 60} min ago"
    if s < 86400:
        return f"{s // 3600} h ago"
    return f"{s // 86400} d ago"


def size_kb(kb) -> str:
    if not isinstance(kb, (int, float)):
        return NONE
    mb = kb / 1024
    if mb < 1000:
        return f"{mb:.0f}M"
    return f"{mb / 1024:.1f}G"


def count(n) -> str:
    if not isinstance(n, (int, float)):
        return NONE
    for div, unit in ((1e9, "G"), (1e6, "M"), (1e3, "k")):
        if n >= div:
            return f"{n / div:.1f}{unit}"
    return f"{n:.0f}"


def short_age(stamp, now: datetime.datetime) -> str:
    """An age for a cell: 45s, 12m, 3h, 2d; empty where the time is unknown."""
    t = parse_utc(stamp)
    if t is None:
        return ""
    s = max(0, int((now - t).total_seconds()))
    for div, unit in ((86400, "d"), (3600, "h"), (60, "m")):
        if s >= div:
            return f"{s // div}{unit}"
    return f"{s}s"


def pct(v) -> str:
    return f"{v:.0f}%" if isinstance(v, (int, float)) else NONE


def sparkline(values: list[float], width: int, ascii_only: bool = False) -> str:
    """The last `width` values, scaled between their own min and max. A flat
    series is drawn at the bottom: no change reads as no change."""
    glyphs = SPARK_ASCII if ascii_only else SPARK
    vals = [v for v in values if isinstance(v, (int, float))][-width:] if width > 0 else []
    if not vals:
        return ""
    lo, hi = min(vals), max(vals)
    if hi == lo:
        return glyphs[0] * len(vals)
    top = len(glyphs) - 1
    return "".join(glyphs[round((v - lo) / (hi - lo) * top)] for v in vals)


# What stands for a character that would move the cursor if drawn.
CONTROL = "\ufffd"


def clean(text: str) -> str:
    """Text as it may be drawn. A job title, a branch or a why comes from
    another account, and a control character in it (\\r, \\b, \\n, a C1
    code) moves the terminal's cursor: \\r alone repaints the row's agent
    and state from a title. Each is shown as one visible placeholder."""
    return "".join(CONTROL if unicodedata.category(c)[0] == "C" else c for c in text)


def char_cells(c: str) -> int:
    if unicodedata.combining(c) or unicodedata.category(c) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1


def cells(text: str) -> int:
    """Terminal cells, not characters: a CJK title is twice its length."""
    return sum(char_cells(c) for c in text)


def take(text: str, width: int) -> str:
    """The longest prefix of `text` that fits `width` cells."""
    out, used = [], 0
    for c in text:
        w = char_cells(c)
        if used + w > width:
            break
        out.append(c)
        used += w
    return "".join(out)


def fit(text: str, width: int) -> str:
    """Clean, then cut to `width` cells, marking the cut."""
    text = clean(text)
    if width <= 0:
        return ""
    if cells(text) <= width:
        return text
    return take(text, width - 1) + "…" if width > 1 else take(text, 1)


def fit_line(line: Line, width: int) -> Line:
    """A drawn line, cleaned and cut to `width` cells. Every line passes
    here, the painter's and a snapshot's alike, so no drawn text moves the
    cursor or wraps, and a cut line ends in `…`: a word cut short never
    reads as a whole one (a host line cut to `develop-qz` did). Only
    padding past the width goes without the mark, since nothing is lost.
    A cell is fit; a line is this."""
    line = [(clean(text), style) for text, style in line]
    if sum(cells(text) for text, _ in line) <= width:
        return line
    if width <= 0:
        return []

    def cut(room: int) -> tuple[Line, str]:
        out: Line = []
        rest: list[str] = []
        for text, style in line:
            part = take(text, room) if room > 0 else ""
            if part:
                out.append((part, style))
            # A segment not taken whole ends the line: a narrow one after
            # it would fill the room a wide character left, out of order.
            room = room - cells(part) if part == text else 0
            rest.append(text[len(part):])
        return out, "".join(rest)

    out, rest = cut(width)
    if not rest.strip():
        return out
    out, _ = cut(width - 1)
    style = out[-1][1] if out else line[0][1]
    return out + [("…", style)]


def line_text(line: Line) -> str:
    return "".join(t for t, _ in line)


# ── the cells, one rule each ────────────────────────────────────────

def cell(record: dict | None, value) -> tuple[str, str]:
    """(text, style) for a value read from a record: unread, failed, or the
    value as the caller formatted it."""
    if record is None:
        return UNREAD, DIM
    if failed(record):
        return NOT_READ, FAILED
    if ok_data(record) is None:
        return NOT_READ, FAILED
    # A stale value is drawn in WARN, which on the board means stale and
    # nothing else: board_row adds the `~` after fitting the value, so a
    # value cut to its column keeps its mark.
    return value(ok_data(record)), WARN if stale(record) else NORMAL


def state_word(data: dict) -> str:
    state = data.get("state")
    if isinstance(state, str) and state:
        return state
    return "no session" if not data.get("sessions") else NONE


def open_jobs(data: dict | None) -> list[dict]:
    jobs = (data or {}).get("jobs")
    jobs = jobs.get("jobs") if isinstance(jobs, dict) else None
    return [j for j in jobs if isinstance(j, dict)] if isinstance(jobs, list) else []


# ADR-037 counts a delivered job as open: handed over, it waits on someone
# else's merge. A person reads "open" as work the agent has to do, so the deck
# counts the two apart. Every other open job is work, blocked included, and so
# is a state the deck does not know yet: a job is never left out of both
# counts. Done and dropped are closed, never counted, whatever a list holds.
NOT_WORKING = ("delivered", "done", "dropped")


def working_jobs(jobs: list[dict]) -> list[dict]:
    return [j for j in jobs if j.get("state") not in NOT_WORKING]


def delivered_jobs(jobs: list[dict]) -> list[dict]:
    return [j for j in jobs if j.get("state") == "delivered"]


def current_job(jobs: list[dict]) -> dict | None:
    """The job the agent is on: an active one; else a blocked one, which is
    what it waits on. A queued or delivered job is not what it is doing."""
    for state in ("active", "blocked"):
        for j in jobs:
            if j.get("state") == state:
                return j
    return None


def job_label(job: dict | None) -> str:
    if job is None:
        return NONE
    mark = "" if job.get("state") == "active" else f"({job.get('state')}) "
    return f"{job.get('id', '?')} {mark}{job.get('title') or ''}".strip()


def tokens_total(data: dict) -> int | None:
    tok = data.get("tokens")
    if not isinstance(tok, dict):
        return None
    if tok.get("status") == "no-records":
        return 0
    total = 0
    for path in ("claude", "broker"):
        p = tok.get(path)
        if isinstance(p, dict):
            total += sum(p.get(k) or 0 for k in ("input", "cache_write", "cache_read", "output")
                         if isinstance(p.get(k), (int, float)))
    return total


def window(data: dict, name: str) -> str:
    w = data.get(name)
    if isinstance(w, dict) and isinstance(w.get("utilization"), (int, float)):
        return pct(w["utilization"])
    status = data.get("usage_status")
    return "n/a" if status and status != "ok" else NONE


def pr_label(data: dict) -> str:
    prs = data.get("prs")
    if data.get("prs_ok") is False:
        return NOT_READ
    if not isinstance(prs, list) or not prs:
        return NONE
    head = pr_number(prs[0].get("pr"))
    return (f"#{head}" if head else "no PR") + (f" +{len(prs) - 1}" if len(prs) > 1 else "")


def pr_number(value) -> str | None:
    """pr-gate names a pushed branch without a PR by a word (`none`), not a
    null: only a number is a PR."""
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return value if isinstance(value, str) and value.isdigit() else None


# ── attention: who needs the person ─────────────────────────────────
#
# fleet.py's `attention` record (agent-fabric tools/fabric/fleet.py,
# ATTENTION): data = {level: needs_input | waiting | none, reason, since,
# blocked, pending, context_pct, context_at, output}. A field fleet.py
# could not tell is null, and is shown as unknown, never as 0 or quiet.

NEEDS_INPUT, WAITS, CLEAR = "needs_input", "waiting", "none"
# What a session waits on a person for, as the session-state hook says.
NEEDS_REASONS = ("permission", "question")
# A session that waits on a person and does not say why: the level's word,
# never a guessed reason (the same word as the deck's tab).
NEEDS_YOU = "needs you"


def attention_level(record: dict | None) -> str | None:
    """needs_input, waiting or none; None where it is not known (unread,
    failed, or a level this view does not know)."""
    level = (ok_data(record) or {}).get("level")
    return level if level in (NEEDS_INPUT, WAITS, CLEAR) else None


def attention_words(data: dict, now: datetime.datetime) -> tuple[str, str]:
    """(text, style) of the needs-you cell for fleet.py's attention level. A
    job blocked on someone else (level waiting) is not the owner's: it is
    drawn in the waiting-on column, and here as nothing."""
    level, reason = data.get("level"), data.get("reason")
    age = short_age(data.get("since"), now)
    if level == NEEDS_INPUT:
        word = reason if reason in NEEDS_REASONS else NEEDS_YOU
        return (f"{word} {age}" if age else word), NEEDS
    if level in (WAITS, CLEAR):
        return NONE, DIM
    return "unknown", FAILED


# ── the inbox watch ──────────────────────────────────────────────────
#
# An idle agent whose account runs no `gzcoord-inbox` watch reads no message
# until a person wakes it. The board flags it; nothing is typed into its
# session (the owner, 2026-10-11). The fact is fleet.py's proc data
# `inbox_watch` (true, false, or null where it could not be read); the view
# derives a `watch` record with the time the watch was first read missing.

# A watch missing for less than this is a session between two runs of it.
UNWATCHED_AFTER_S = 120
UNWATCHED = "no inbox watch"
# The board cell's word: short enough that "inbox off 23h" fits the needs-you
# column whole; the title and the agent view say it in full. The flag is
# never stale: only an ok proc read can raise it.
UNWATCHED_CELL = "inbox off"


def unwatched_since(a: Agent, now: datetime.datetime) -> str | None:
    """When an idle agent's inbox watch was first read missing, once that is
    UNWATCHED_AFTER_S ago and nothing else asks for the person; else None.
    A watch not known (null, unread) is never flagged as missing."""
    states = a.sections.get("states")
    # A stale idle may be over: the last good value is not the session now.
    if not isinstance(states, dict) or states.get("status") != "ok" or (ok_data(states) or {}).get("state") != "idle":
        return None
    if attention_level(a.sections.get("attention")) != CLEAR:
        return None
    data = ok_data(a.sections.get("watch")) or {}
    since = data.get("missing_since")
    first = parse_utc(since)
    if data.get("running") is not False or first is None:
        return None
    return since if (now - first).total_seconds() >= UNWATCHED_AFTER_S else None


# ── blocked jobs: what waits on the owner, what on someone else ──────
#
# fleet.py's jobs records list each open job with state, blocked_on (the
# agent's own words) and updated; a job with checkable blockers adds
# `cleared` (true when every one passed its check, false when one still
# waits, null when none was checked), from fabric-jobs (python-dev-04,
# REPLY 01a12bb0). Missing or null is not said. Whom a job waits on has no
# field (`waits_on` holds a message id, not a who): a job is the owner's
# when the agent's own words name the owner, as the agent says it.

# "owner" as a word, any case, with what may follow it ("owner's",
# "owner-approved"): "the Owner arms #15", not "owners" or "co-owner".
OWNER_WORD = re.compile(r"(?<![\w-])owner(?!\w)", re.IGNORECASE)


def names_owner(job: dict) -> bool:
    words = job.get("blocked_on")
    return isinstance(words, str) and OWNER_WORD.search(words) is not None


def blocked_jobs(a: Agent) -> list[dict]:
    """The agent's blocked jobs, the longest blocked first (an unknown time last)."""
    jobs = [j for j in open_jobs(ok_data(a.sections.get("jobs"))) if j.get("state") == "blocked"]
    return sorted(jobs, key=lambda j: (parse_utc(j.get("updated")) is None, str(parse_utc(j.get("updated")) or "")))


def owner_job(a: Agent) -> dict | None:
    """The longest-blocked job whose blocker is the owner and not cleared."""
    return next((j for j in blocked_jobs(a) if names_owner(j) and j.get("cleared") is not True), None)


def waiting_job(a: Agent) -> dict | None:
    """The longest-blocked job that is not the owner's to act on: one that
    waits on someone else, or whose blocker is cleared."""
    return next((j for j in blocked_jobs(a) if not names_owner(j) or j.get("cleared") is True), None)


def blocker_words(job: dict) -> str:
    words = job.get("blocked_on")
    return " ".join(words.split()) if isinstance(words, str) and words.strip() else "not said"


def waiting_cell(a: Agent, now: datetime.datetime) -> tuple[str, str]:
    """The waiting-on column: the longest-blocked job's blocker and how long;
    a cleared one is the agent's to move on, not a wait."""
    def text(_data: dict) -> str:
        job = waiting_job(a)
        if job is None:
            return NONE
        if job.get("cleared") is True:
            return f"cleared: {blocker_words(job)}"
        age = short_age(job.get("updated"), now)
        return f"{age}: {blocker_words(job)}" if age else blocker_words(job)
    value, style = cell(a.sections.get("jobs"), text)
    if style == NORMAL:
        job = waiting_job(a)
        style = DIM if job is None else NORMAL if job.get("cleared") is True else WAITING
    return value, style


# What the needs-you column and order know of an agent, most wanting first.
OWNER_JOB = "owner_job"


def needs_level(a: Agent, now: datetime.datetime) -> str | None:
    """needs_input, owner_job, the unwatched flag, None (not known) or none.
    A job waiting on someone other than the owner is not the owner's."""
    level = attention_level(a.sections.get("attention"))
    if level == NEEDS_INPUT:
        return NEEDS_INPUT
    if owner_job(a) is not None:
        return OWNER_JOB
    if unwatched_since(a, now) is not None:
        return UNWATCHED
    return None if level is None else CLEAR


def needs_you_cell(a: Agent, now: datetime.datetime) -> tuple[str, str]:
    level = needs_level(a, now)
    if level == OWNER_JOB:
        job = owner_job(a) or {}
        age = short_age(job.get("updated"), now)
        # A fixed word first: the agent's own, which name the owner, are what
        # the narrow column cuts. Stale jobs keep their mark, as every cell's.
        text = f"owner {age}: {blocker_words(job)}" if age else f"owner: {blocker_words(job)}"
        return text, WARN if stale(a.sections.get("jobs")) else NEEDS
    if level == UNWATCHED:
        since = unwatched_since(a, now)
        age = short_age(since, now)
        return (f"{UNWATCHED_CELL} {age}" if age else UNWATCHED_CELL), WAITING
    if level == CLEAR:
        return NONE, DIM
    return attention_cell(a.sections.get("attention"), now)


def attention_cell(record: dict | None, now: datetime.datetime) -> tuple[str, str]:
    text, style = cell(record, lambda d: attention_words(d, now)[0])
    if style == NORMAL:
        style = attention_words(ok_data(record) or {}, now)[1]
    return text, style


# The needs-you order: a session waiting on the person, then a job blocked
# on the owner, then an idle agent with no inbox watch, then what is not
# known (it may be any of them), then the rest: a job waiting on someone
# else is in the waiting-on column, not here.
RANK = {NEEDS_INPUT: 0, OWNER_JOB: 1, UNWATCHED: 2, None: 3, CLEAR: 4}


def board_order(agents: list[Agent], needs_first: bool, now: datetime.datetime) -> list[Agent]:
    """The board's rows: the registry's order, or the needs-you order, the
    longest waiting first within a level (an unknown since last). Stable,
    so equals keep the registry's order."""
    if not needs_first:
        return list(agents)

    def key(a: Agent) -> tuple[int, int, str]:
        level = needs_level(a, now)
        since = {NEEDS_INPUT: lambda: (ok_data(a.sections.get("attention")) or {}).get("since"),
                 OWNER_JOB: lambda: (owner_job(a) or {}).get("updated"),
                 UNWATCHED: lambda: unwatched_since(a, now)}.get(level, lambda: None)()
        known = parse_utc(since)
        return RANK[level], 0 if known else 1, known.isoformat() if known else ""
    return sorted(agents, key=key)


def needs_count(agents: list[Agent]) -> tuple[int, int]:
    """(how many wait on the person: a session, or a job blocked on the
    owner; how many cannot be told)."""
    levels = [attention_level(a.sections.get("attention")) for a in agents]
    need = sum(1 for a, level in zip(agents, levels) if level == NEEDS_INPUT or owner_job(a) is not None)
    return need, levels.count(None)


def none_needing(agents: list[Agent]) -> str:
    """What n/N says when no row's session waits on the person: an agent
    that cannot be told may, so it is not "no agent needs you"."""
    _, unknown = needs_count(agents)
    if unknown:
        return f"none known to need you; {unknown} cannot be told (? on the board)"
    return "no agent needs you now"


def next_needing(agents: list[Agent], selected: int, step: int) -> int | None:
    """The next row (step 1) or the previous one (step -1) from `selected`
    whose session waits on the person, or that has a job blocked on the
    owner, wrapping; None when no row does."""
    n = len(agents)
    for i in range(1, n + 1):
        j = (selected + step * i) % n
        if (attention_level(agents[j].sections.get("attention")) == NEEDS_INPUT
                or owner_job(agents[j]) is not None):
            return j
    return None


# ── the board ───────────────────────────────────────────────────────

@dataclass(frozen=True)
class Column:
    key: str
    title: str
    width: int          # the minimum; `flex` columns take what is left
    drop: int           # 0 is never dropped; a higher number goes first when narrow
    flex: bool = False
    right: bool = False


BOARD_COLUMNS = (
    Column("login", "agent", 8, 0),
    # The session's word goes before who needs the person when narrow: a
    # blocked session is in the needs-you column too, with why.
    Column("state", "state", 10, 1),
    # "permission 23h" and a stale record's `~`: the age is never the cut.
    Column("attention", "needs you", 15, 0),
    # Another agent's wait is not the owner's: its own column, kept long.
    Column("waiting", "waiting on", 16, 1),
    Column("job", "current job", 12, 0, flex=True),
    Column("jobs", "closed/working", 14, 4, right=True),
    # Waiting on someone else's merge, not the agent's work: the first column
    # a narrow board gives up, leaving the working count.
    Column("delivered", "delivered", 9, 8, right=True),
    Column("rss", "RSS", 6, 3, right=True),
    Column("cpu", "CPU", 5, 5, right=True),
    Column("tokens", "tok 7d", 7, 7, right=True),
    Column("five_hour", "5h", 4, 6, right=True),
    Column("pr", "PR", 7, 2),
)

JOB_MAX = 60

# The compact board: who, whether they need the person, and on what job.
COMPACT_COLUMNS = (
    Column("login", "agent", 8, 0),
    Column("attention", "needs you", 20, 0),
    Column("job", "current job", 12, 0, flex=True),
)

BOARD_SECTIONS = ("states", "attention", "proc", "jobs", "closed_jobs", "prs", "usage", "host", "tokens")


@dataclass
class Agent:
    login: str
    host: str
    kind: str
    sections: dict[str, dict | None] = field(default_factory=dict)


def board_cells(a: Agent, now: datetime.datetime) -> dict[str, tuple[str, str]]:
    s = a.sections
    jobs = s.get("jobs")
    closed = s.get("closed_jobs")
    if jobs is None and closed is None:
        jobs_cell = (UNREAD, DIM)
    else:
        listed = open_jobs(ok_data(jobs)) if ok_data(jobs) is not None else None
        working_n = len(working_jobs(listed)) if listed is not None else None
        closed_n = (ok_data(closed) or {}).get("closed_total") if ok_data(closed) is not None else None
        left = str(closed_n) if closed_n is not None else (UNREAD if closed is None else NOT_READ)
        right = str(working_n) if working_n is not None else (UNREAD if jobs is None else NOT_READ)
        old = stale(jobs) or stale(closed)
        jobs_cell = (f"{left}/{right}", FAILED if NOT_READ in (left, right) else WARN if old else NORMAL)
    return {
        "login": (a.login, BOLD),
        "state": cell(s.get("states"), state_word),
        "attention": needs_you_cell(a, now),
        "waiting": waiting_cell(a, now),
        "job": cell(jobs, lambda d: job_label(current_job(open_jobs(d)))),
        "jobs": jobs_cell,
        "delivered": cell(jobs, lambda d: str(len(delivered_jobs(open_jobs(d))))),
        "rss": cell(s.get("proc"), lambda d: size_kb(d.get("rss_kb"))),
        "cpu": cell(s.get("proc"), lambda d: pct(d.get("cpu_pct"))),
        "tokens": cell(s.get("tokens"), lambda d: count(tokens_total(d))),
        "five_hour": cell(s.get("usage"), lambda d: window(d, "five_hour")),
        "pr": cell(s.get("prs"), pr_label),
    }


def board_columns(agents: list[Agent], width: int, compact: bool = False) -> list[tuple[Column, int]]:
    """The columns that fit `width`, each with its width: drop the least
    needed first, then give the flex column what is left."""
    login_w = max([BOARD_COLUMNS[0].width] + [cells(clean(a.login)) for a in agents])
    cols = list(COMPACT_COLUMNS if compact else BOARD_COLUMNS)

    def need(cs: list[Column]) -> int:
        widths = [login_w if c.key == "login" else c.width for c in cs]
        return 2 + sum(widths) + (len(cs) - 1)   # the marker, and one space between columns

    base = list(cols)
    dropped: list[Column] = []
    while need(cols) > width and any(c.drop for c in cols):
        gone = max((c for c in cols if c.drop), key=lambda c: c.drop)
        cols.remove(gone)
        dropped.append(gone)
    # Columns tied on `drop` go one at a time, so the last one dropped can
    # leave room for another of its tie (state and waiting on): that one
    # comes back if it fits now. Columns of other ties stay dropped.
    tie = dropped[-1].drop if dropped else None
    for c in [d for d in dropped if d.drop == tie]:
        trial = [x for x in base if x in cols or x is c]
        if need(trial) <= width:
            cols = trial
    # The flex column grows to JOB_MAX at most: past that, the numbers drift
    # so far from the agent's name that a row no longer reads as one.
    spare = max(0, min(width - need(cols), JOB_MAX - next(c.width for c in cols if c.flex)))
    return [(c, login_w if c.key == "login" else c.width + (spare if c.flex else 0)) for c in cols]


def pad(text: str, width: int, right: bool) -> str:
    text = fit(text, width)
    room = " " * (width - cells(text))
    return room + text if right else text + room


def board_row(a: Agent, cols: list[tuple[Column, int]], selected: bool, now: datetime.datetime) -> Line:
    cells = board_cells(a, now)
    line: Line = [("> " if selected else "  ", SELECTED if selected else NORMAL)]
    for i, (c, w) in enumerate(cols):
        text, style = cells[c.key]
        # A stale value keeps its `~` whatever the cut: it is the mark that
        # survives the selected row's reverse video and NO_COLOR.
        shown = pad(text, w - 1, c.right) + STALE if style == WARN and w > 1 else pad(text, w, c.right)
        # The whole selected row is reversed; a failed cell keeps its `?`.
        line.append((("" if i == 0 else " ") + shown, SELECTED if selected else style))
    return line


def board_header(cols: list[tuple[Column, int]]) -> Line:
    return [("  " + " ".join(pad(c.title, w, c.right) for c, w in cols), BOLD)]


def host_line(host: str, record: dict | None, see_top=frozenset(), pointer: str | None = None) -> Line:
    pointer = pointer or SEE_TOP
    if record is None:
        return [(f"{host}: memory {UNREAD}", DIM)]
    data = ok_data(record)
    if sees_top(record, see_top):
        return [(f"{host}: memory {pointer}", FAILED)]
    if data is None:
        return [(f"{host}: memory not read: {said_whole(record.get('why') or 'no answer')}", FAILED)]
    machine = data.get("machine") if isinstance(data.get("machine"), dict) else {}
    mem = machine.get("mem_mb") if isinstance(machine.get("mem_mb"), dict) else {}
    parts = [host + ":" + (f" {STALE}" if stale(record) else "")]
    total, avail = mem.get("total"), mem.get("available")
    if isinstance(total, (int, float)) and isinstance(avail, (int, float)):
        parts.append(f"memory {(total - avail) / 1024:.1f} of {total / 1024:.1f} GB used")
    else:
        parts.append("memory unknown")
    if isinstance(mem.get("swap_total"), (int, float)) and isinstance(mem.get("swap_free"), (int, float)) and mem["swap_total"]:
        parts.append(f"swap {(mem['swap_total'] - mem['swap_free']) / 1024:.1f} GB")
    pressure = machine.get("memory_pressure")
    if isinstance(pressure, dict) and pressure.get("status") == "ok":
        last = pressure.get("last") if isinstance(pressure.get("last"), list) else []
        sample = last[-1] if last and isinstance(last[-1], dict) else {}
        some, full = sample.get("some_avg10"), sample.get("full_avg10")
        # PSI avg10: the share of the last 10 s some / all tasks stalled on
        # memory. Shown as read; no threshold is the deck's to judge.
        if isinstance(some, (int, float)):
            full_text = f"{full:.1f}%" if isinstance(full, (int, float)) else NONE
            parts.append(f"pressure some {some:.1f}% full {full_text}")
        else:
            parts.append("pressure not reported by the kernel")
    elif isinstance(pressure, dict):
        parts.append(f"pressure {pressure.get('status') or 'unknown'}")
    return [(" ".join(parts), NORMAL)]


def host_lines(host: str, record: dict | None, see_top, pointer: str, width: int) -> list[Line]:
    """The board's host line, its pointer wrapped whole at its spaces where
    the line is wider than the pane: a cut pointer no longer says where
    the cause is (review ruling R1.3). The host goes first, whole, and a
    board short of room draws all of a host's lines or none (F8)."""
    line = host_line(host, record, see_top, pointer)
    text = line_text(line)
    if line[0][1] == FAILED and text.endswith(pointer) and cells(text) > width:
        return [[(part, FAILED)] for part in wrap_cells(text, width)]
    return [line]


def problem(name: str, record: dict | None) -> str | None:
    """Why a section's cell reads `?`: its failure, or an answer that says
    itself it is not one (pr-gate could not ask GitHub)."""
    if failed(record):
        return record.get("why") or "no answer"
    data = ok_data(record)
    if record is not None and data is None:
        return "the answer had no data"
    if name == "prs" and data is not None and data.get("prs_ok") is False:
        return "pr-gate could not list pull requests (GitHub did not answer); PRs unknown"
    return None


# ── one cause, said once (spec E) ───────────────────────────────────
#
# A refusal reaches a view with a name in front for each layer that passed
# it on (`op:jobs: fabric-ctl jobs: fabric-ctl: <cause>`, `hostexec:
# fabric-jobs on <host> as <login>: <cause>`), and a derived section adds
# its input's (`jobs: op:jobs: …`). Stripped of those, the same cause read
# from many sections is one fact, and is said once, whole, above them;
# each section then points at it. The host hostexec names is no layer: a
# cause read through it is that host's, so the same words from two hosts
# are two causes (spec 10, revised: #73 review). A cause is therefore
# keyed by (host, text) everywhere it is counted or matched, and each
# screen draws the host only where its title lines do not name it.

FLEET_SECTION_NAMES = ("states", "attention", "presence", "proc", "jobs", "closed_jobs", "prs", "prs_unplaced",
                       "usage", "host", "tokens", "plans", "fabric", "accounts", "disk")
CAUSE_PREFIX = re.compile(r"(?:op:[\w-]+|fabric-ctl(?: [\w-]+)?|" + "|".join(FLEET_SECTION_NAMES) + r"): ")
# `hostexec: <program> on <host>[ as <login>]: `: the program and the login
# say how the refusal travelled and as whom, which nobody reading the deck
# can act on, so they go; the host is kept as part of the cause. A why that
# starts `hostexec:` without this shape is not the layer, and stays whole.
HOSTEXEC_PREFIX = re.compile(r"hostexec: \S+ on ([^\s:]+)(?: as [^\s:]+)?: ")
SEE_TOP = "not read (see top)"
# Where a board too short for a banner beside three rows says the cause is.
SEE_AGENT = "not read (Enter on an agent says why)"
# The one cause the deck knows the remedy of: the views read jobs, host,
# tokens and usage through a host operator's control plane (README, Who can
# read what). fabric-ctl ends this refusal with how it travelled (` — no
# agent would answer; not sent`, agent-fabric control/ctl.py), which nobody
# reading the deck can act on: the cause is the sentence this matches, and
# whatever follows it is dropped, so a change in fabric-ctl's wording after
# the sentence cannot bring the transport text back.
NOT_OPERATOR_CAUSE = re.compile(r"\S+ is not a host operator in runtime/hosts/registry\.json")
NOT_OPERATOR_REMEDY = "Open the deck as the operator's login."

# A cause's identity: (the host a hostexec layer named, or None; the text).
Cause = tuple[str | None, str]


def cause_key(why) -> Cause:
    """The cause's identity: the host the first hostexec layer named, and
    the refusal without the names of the layers that passed it on, the
    known cause without fabric-ctl's transport text."""
    why = " ".join(str(why).split())
    host = None
    while (m := CAUSE_PREFIX.match(why) or HOSTEXEC_PREFIX.match(why)) and why[m.end():]:
        if m.re is HOSTEXEC_PREFIX and host is None:
            host = m.group(1)
        why = why[m.end():]
    # Anchored: only fabric-ctl's tail after the sentence is dropped. A why
    # that merely mentions the sentence after words of its own is another
    # cause, and is drawn as sent.
    known = NOT_OPERATOR_CAUSE.match(why)
    return host, known.group(0) if known else why


def cause_of(why) -> str:
    """The cause's text, as every place draws it; its host is drawn, or
    not, by the screen (on_host)."""
    return cause_key(why)[1]


def remedy_of(cause: str) -> str | None:
    return NOT_OPERATOR_REMEDY if NOT_OPERATOR_CAUSE.fullmatch(cause) else None


def said_whole(why) -> str:
    """A why as every place draws it (spec 10, the cause rule): the cause,
    then what to do where the deck knows it, in place as in a banner."""
    cause = cause_of(why)
    remedy = remedy_of(cause)
    return f"{cause.rstrip('.')}. {remedy}" if remedy else cause


def on_host(cause: Cause, named=frozenset()) -> str:
    """` on <host>` for one host's cause, on a screen whose title lines do
    not name that host (`named`); nothing where they do, or where the
    cause is no one host's."""
    host = cause[0]
    return f" on {host}" if host is not None and host not in named else ""


def not_read_why(why, named=frozenset()) -> str:
    """`not read: <cause>`, or `not read on <host>: <cause>` where the
    screen's title does not name the cause's host."""
    return f"not read{on_host(cause_key(why), named)}: {said_whole(why)}"


# A section is named in every why by the word its heading gives the person,
# never by fleet.py's identifier (spec 10, revised: #73 review); a heading
# that is two for one source is said once. `plans` is the Plans screen's
# heading; `fabric`, `accounts` and `disk` are drawn by no screen, so they
# keep their identifier (README, Section words).
SECTION_WORDS = {"states": "session", "presence": "session", "attention": "attention", "proc": "resources",
                 "jobs": "jobs", "closed_jobs": "closed jobs", "prs": "pull requests",
                 "prs_unplaced": "pull requests", "tokens": "tokens", "usage": "usage", "host": "host",
                 "plans": "plans"}
# The board and Hosts label attention only as needs you, so it is that there.
BOARD_WORDS = {**SECTION_WORDS, "attention": NEEDS_YOU}


def section_words(names, words=SECTION_WORDS) -> list[str]:
    return list(dict.fromkeys(words.get(n, n) for n in names))


def shared_causes(pairs, least: int = 2) -> dict[Cause, list[str]]:
    """{cause: the sections it failed}, for each cause that failed at least
    `least` sections (counted by their words: session's two sources are
    one), from (section, why) pairs: the most sections first, in the order
    first met when equal, which is the banners' order."""
    by: dict[Cause, list[str]] = {}
    for section, why in pairs:
        names = by.setdefault(cause_key(why), [])
        if section not in names:
            names.append(section)
    shared = [(c, names) for c, names in by.items() if len(section_words(names)) >= least]
    return dict(sorted(shared, key=lambda item: -len(section_words(item[1]))))


def failed_pairs(agents: list[Agent], sections) -> list[tuple[str, str]]:
    return [(name, rec.get("why") or "no answer") for name in sections for a in agents
            if failed(rec := a.sections.get(name))]


def and_list(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# Causes on many hosts could fill a pane with banners: two are drawn, and
# one line says what the rest block and where each is said whole, in the
# words of the screen it is on (spec 10).
BANNERS_MAX = 2
MORE_IN_SECTIONS = "each is said under its first section"
MORE_ON_BOARD = "Enter on an agent says each whole"
MORE_ON_HOSTS = "each host's block says it whole"


def banner_causes(causes: dict[Cause, list[str]], limit: int = BANNERS_MAX
                  ) -> tuple[dict[Cause, list[str]], dict[Cause, list[str]]]:
    """(the causes drawn as banners, the rest), in shared_causes' order."""
    items = list(causes.items())
    return dict(items[:limit]), dict(items[limit:])


# A banner's usual height. Past it the sections become their count; the
# cause and the remedy are never cut, so a narrow pane takes more lines.
BANNER_LINES = 3
# A body shorter than this under the banners is a pane the banners fill.
BODY_LEAST = 3


def blocked_forms(names: list[str]) -> list[str]:
    """The sections a cause blocks, named, then counted where the count is
    shorter. One section is always named: `It blocks 1 section` says less
    than `It blocks closed jobs` though it is shorter (review ruling 2)."""
    if len(names) == 1:
        return list(names)
    count = f"{len(names)} sections"
    return [and_list(names)] + [count] * (cells(count) < cells(and_list(names)))


def banner_lines(causes: dict[Cause, list[str]], width: int, more_where: str = MORE_IN_SECTIONS,
                 limit: int = BANNERS_MAX, words=SECTION_WORDS, named=frozenset()) -> list[Line]:
    """The first `limit` shared causes, each whole with the sections it
    blocks (in the screen's `words`) and, where the deck knows it, what to
    do; past the banners, one line for the rest. A banner wraps whole in
    three lines; past three its sections become their count, and past that
    it takes the lines it needs: what failed and what to do are never cut
    (spec 10). Drawn in FAILED, and each starts with `not read:`, so it
    reads without colour; `not read on <host>:` for one host's cause the
    title lines do not name (`named`)."""
    shown, more = banner_causes(causes, limit)
    out: list[Line] = []
    for cause, names in shown.items():
        text = cause[1]
        remedy = f" {remedy_of(text)}" if remedy_of(text) else ""
        parts: list[str] = []
        # No indent: three lines then hold the known cause and its remedy
        # whole at 80 columns, and each cause starts its own `not read:`.
        for blocked in blocked_forms(section_words(names, words)):
            parts = wrap_cells(clean(f"not read{on_host(cause, named)}: {text.rstrip('.')}. "
                                     f"It blocks {blocked}.{remedy}"), max(1, width))
            if len(parts) <= BANNER_LINES:
                break
        out += [[(part, FAILED)] for part in parts]
    if more:
        out += [[(part, FAILED)] for part in more_line(more, width, more_where, words)]
    return out


def placed_banners(causes: dict[Cause, list[str]], width: int, height: int | None, around: int,
                   more_where: str, words=SECTION_WORDS, named=frozenset()) -> tuple[list[Line], list[Line], int]:
    """(banner lines under the title, banner lines at the top of the body,
    how many causes are banners). A pane where the title lines, two
    banners and the rest (`around` lines) leave the body fewer than three
    lines draws one banner and counts the other in the line after it;
    where one still leaves fewer, it is drawn whole as the body's first
    lines and scrolls with it, so nothing is cut and every section can
    still be reached (spec 10). The agent view's: the board, which
    scrolls by its selection, never puts a banner in its body
    (board_lines)."""
    if height is None:
        return banner_lines(causes, width, more_where, words=words, named=named), [], BANNERS_MAX
    for limit in (BANNERS_MAX, 1):
        lines = banner_lines(causes, width, more_where, limit, words, named)
        if height - around - len(lines) >= BODY_LEAST:
            return lines, [], limit
    return [], banner_lines(causes, width, more_where, 1, words, named), 1


def more_line(more: dict[Cause, list[str]], width: int, where: str, words=SECTION_WORDS) -> list[str]:
    """`not read: <n> more causes also block <sections>; <where>`, wrapped
    whole. Past two lines the sections become a count; where the rest are
    said is the line's point, so it is never cut, and a pane too narrow
    for two lines gives it the lines it needs. It counts causes and names
    none, so it names no host either."""
    names = section_words((n for ns in more.values() for n in ns), words)
    n = len(more)
    head = f"not read: {n} more cause{'s' if n > 1 else ''} also block{'' if n > 1 else 's'}"
    parts: list[str] = []
    for blocked in blocked_forms(names):
        parts = wrap_cells(clean(f"{head} {blocked}; {where}"), max(1, width))
        if len(parts) <= 2:
            break
    return parts


def sees_top(record: dict | None, see_top) -> bool:
    return failed(record) and cause_key(record.get("why") or "no answer") in see_top


def one_host(agents: list[Agent]) -> str:
    """` on <host>` when every one of `agents` is on one host: a line
    that counts agents names their host where it is one (spec 10)."""
    hosts = {a.host for a in agents}
    return f" on {next(iter(hosts))}" if len(hosts) == 1 else ""


def failure_groups(agents: list[Agent], section: str, see_top=frozenset()
                   ) -> tuple[bool, list[tuple[str, list[Agent]]]]:
    """(whether some agents' cause is one the top says, one (why, agents)
    for each other cause of the section's `?`): the most agents first, in
    the order first met when equal. A line counts only the agents whose
    section failed with the cause it draws (spec 10, revised: #73 review):
    one why read as every agent's said something false of the rest."""
    pointed = False
    by: dict[Cause, tuple[str, list[Agent]]] = {}
    for a in agents:
        why = problem(section, a.sections.get(section))
        if why is None:
            continue
        key = cause_key(why)
        if key in see_top:
            pointed = True
            continue
        by.setdefault(key, (why, []))[1].append(a)
    return pointed, sorted(by.values(), key=lambda group: -len(group[1]))


def failure_text(word: str, who: list[Agent], agents: list[Agent], why: str) -> str:
    """`? <section> not read for <n> agents[ on <host>]: <cause>`: the
    count goes before the cause and the cause starts early, so a narrow
    line cut at its end keeps the start of the cause."""
    n = len(who)
    count_ = "all agents" if n == len(agents) else f"{n} agent{'s' if n > 1 else ''}"
    return f"? {word} not read for {count_}{one_host(who)}: {said_whole(why)}"


ANOTHER_CAUSE = " (another cause)"
# The board footer's `?` and `~` lines, counted line by line.
FOOTER_LIMIT = 3


def pointer_lines(words: list[str], pointer: str, width: int) -> list[str]:
    """`? <sections>: <pointer>`, never cut: where the cause is said is the
    line's point (review ruling R1.3). It gives up, in order, the names
    for their count where that is shorter, then the list, then wraps
    whole at its spaces."""
    heads = [f"? {', '.join(words)}: "]
    count = f"? {len(words)} sections: "
    if len(words) > 1 and cells(count) < cells(heads[0]):
        heads.append(count)
    for head in heads + ["? "]:
        if cells(head + pointer) <= width:
            return [head + pointer]
    return wrap_cells(f"? {pointer}", max(1, width))


def failure_lines(agents: list[Agent], sections: tuple[str, ...], width: int, limit: int,
                  now: datetime.datetime | None = None, see_top=frozenset(), pointer: str = SEE_TOP,
                  words=SECTION_WORDS, pointing_only: bool = False) -> list[Line]:
    """One line per section and cause that reads `?` for some agents, each
    counting only that cause's agents, and one per section drawn stale
    (`~`) for some. A why is often the same for all (a source down), so
    each is said once, not per agent. Agents whose cause the top says
    (`see_top`: every cause of two sections or more, banner or not) join
    one line pointing at it (`pointer`: where it is said), so no such cause
    is cut into the footer; a section can be on that line and have lines
    of its own. Each line counts against `limit`, a wrapped line's lines
    each; past it the rest are named, failures and stales apart, a
    section with a line shown named `<section> (another cause)`, and their
    whys are in each agent's view. Lines of one cause give way first; the
    pointer line and the tails stay whole even past `limit`, since below
    them some section would be named nowhere (review F13), and neither is
    ever cut (tail_lines). A line of one cause may be, marked `…`: the
    agent view says it whole. `pointing_only` gives the line that points
    alone (the pointer line, else the tails), for a board too short for
    more (spec 10, "What gives way on a short board", step 8)."""
    fails: list[tuple[tuple[str, ...], list[Line]]] = []
    pointed: list[str] = []
    for name in sections:
        top, groups = failure_groups(agents, name, see_top)
        if top:
            pointed.append(name)
        word = words.get(name, name)
        fails += [((name,), [[(fit(failure_text(word, who, agents, why), width), FAILED)]]) for why, who in groups]
    if pointed:
        fails.insert(0, (tuple(pointed), [[(part, FAILED)] for part in
                                          pointer_lines(section_words(pointed, words), pointer, width)]))
    stales: list[tuple[tuple[str, ...], list[Line]]] = []
    for name in sections:
        olds = [a for a in agents if stale(a.sections.get(name))]
        if olds:
            stales.append(((name,), [[(fit(stale_text(name, olds, agents, now, words), width), WARN)]]))
    items = [(FAILED, n, ls) for n, ls in fails] + [(WARN, n, ls) for n, ls in stales]

    def whole(room: int) -> list[tuple[str, tuple[str, ...], list[Line]]]:
        """The first items whose lines fit in `room`, each whole."""
        out, used = [], 0
        for item in items:
            if used + len(item[2]) > room:
                break
            out.append(item)
            used += len(item[2])
        return out

    def flat(chosen) -> list[Line]:
        return [line for _, _, ls in chosen for line in ls]

    if not pointing_only and sum(len(ls) for _, _, ls in items) <= limit:
        return flat(items)
    head = items[:1] if pointed else []
    items = items[len(head):]

    def tails(shown) -> list[Line]:
        """The `? also not read` and `~ also stale` lines naming every item
        past `shown`."""
        rest = items[len(shown):]
        out: list[Line] = []
        for kind, word in ((FAILED, "? also not read"), (WARN, f"{STALE} also stale")):
            names = list(dict.fromkeys(n for k, ns, _ in rest if k == kind for n in ns))
            if not names:
                continue
            seen = {n for k, ns, _ in head + shown if k == kind for n in ns}
            labels = list(dict.fromkeys(words.get(n, n) + (ANOTHER_CAUSE if n in seen else "") for n in names))
            out += [[(part, kind)] for part in tail_lines(word, labels, names, width, words)]
        return out

    if pointing_only:
        return flat(head) if head else tails([])
    # Keep as many lines whole as leave room for the tails that name the rest.
    left = limit - len(flat(head))
    for room in range(left, -1, -1):
        shown = whole(room)
        if len(flat(shown)) + len(tails(shown)) <= left:
            return flat(head) + flat(shown) + tails(shown)
    # The pointer line and the tails outrank every line of one cause, and
    # are never dropped for one (review F13): a line of one cause kept in
    # the tail's place would leave the sections the tail names nowhere.
    return flat(head) + tails([])


def tail_lines(word: str, labels: list[str], names: list[str], width: int, words=SECTION_WORDS) -> list[str]:
    """`? also not read: <sections>; why for … in each agent's view
    (Enter)`, never cut, as a pointer line is not (review F9): what is
    left of a parenthesis, or of where the whys are, no longer says it.
    It gives up the names for their count where that is shorter, then
    the list, then wraps whole at its spaces."""
    agent = [n for n in names if n in AGENT_SECTIONS]
    # Shorter forms name no section where the whys are, so a host's, said
    # in its host line, is told apart from the agents' by those words.
    where = ("" if not agent else "; why in each agent's view (Enter)" if len(agent) == len(names)
             else "; why in each agent's view (Enter) and the host line")
    forms = [f"{word}: {', '.join(labels)}" + why_where(names, words)]
    count = f"{word}: {len(labels)} sections{where}"
    if len(labels) > 1 and cells(count) < cells(forms[0]):
        forms.append(count)
    forms.append(word + where)
    for form in forms:
        if cells(form) <= width:
            return [form]
    return wrap_cells(forms[-1], max(1, width))


def why_where(names: list[str], words=SECTION_WORDS) -> str:
    """Where the whys of the sections a footer could only name are: each
    agent's view shows its own sections; the host's is in the host line."""
    where = section_words([n for n in names if n in AGENT_SECTIONS], words)
    return f"; why for {', '.join(where)} in each agent's view (Enter)" if where else ""


def stale_text(name: str, olds: list[Agent], agents: list[Agent], now: datetime.datetime | None,
               words=SECTION_WORDS) -> str:
    """`~ resources stale for a, b, read 5 min ago: why`: whose values are
    the marked ones, by name while that fits a line's worth, and their
    host where they share one, as a `?` line names it."""
    if len(olds) == len(agents):
        who = "all agents"
    elif len(olds) <= 3:
        who = ", ".join(a.login for a in olds)
    else:
        who = f"{len(olds)} agents"
    rec = olds[0].sections[name]
    when = f", read {age(rec.get('at'), now)}" if now is not None else ""
    return (f"{STALE} {words.get(name, name)} stale for {who}{one_host(olds)}{when}: "
            f"{said_whole(rec.get('why') or 'the last read failed')}")


@dataclass
class Status:
    """What the person needs to judge the numbers: is this live, how old is
    it, is something being read now."""
    focused: bool | None         # None: herdr has not said, and no key came yet
    fetching: tuple[str, ...]
    now: datetime.datetime
    oldest: str | None           # the oldest `at` among the records shown
    from_cache: bool             # nothing fetched yet: everything shown is the cache's
    # Read once for `snapshot`, never refreshed: neither live nor paused.
    snapshot: bool = False


def sep(ascii_only: bool) -> str:
    """The joint between facts in drawn text. One place, so a screen that
    forgets ASCII mode is one missing argument, never a stray `·`."""
    return " | " if ascii_only else " · "


def cut_end(text: str, width: int) -> str:
    """`fit` that can leave only the mark: a piece cut to one cell still
    says it was there, where fit's first character would read as whole."""
    if cells(text) <= width:
        return text
    # The mark goes against the last character kept: `j40 …` would read as
    # a whole word followed by something unnamed.
    return "" if width <= 0 else "…" if width == 1 else take(text, width - 1).rstrip() + "…"


def tail_cells(text: str, n: int) -> str:
    """The shortest suffix of `text` holding `n` cells or more."""
    out, used = "", 0
    for c in reversed(text):
        if used >= n:
            break
        out, used = c + out, used + char_cells(c)
    return out


# Logins differ from their siblings at their end (spec finding 19:
# `language-culture-en`, `-ge`; `rust-ui-dev-01`, `-02`), so a cut keeps it.
NAME_KEEPS = 3


def cut_name(text: str, width: int) -> str:
    """A login or a host fitted to `width`: whole while it fits, otherwise
    cut in its middle, marked `…`, keeping its last three cells
    (`accountant-ee-bl…-ou`). A login cut from its end can name two
    agents (spec A2)."""
    if cells(text) <= width:
        return text
    end = tail_cells(text, NAME_KEEPS)
    room = width - 1 - cells(end)
    return take(text, room) + "…" + end if room >= 1 else cut_end(text, width)


def status_words(st: "Status", j: str, short: bool) -> str:
    """The mode and how old what is shown is. The short form drops the
    words around the age and keeps what tells the six states apart (spec
    C2's table): `snapshot · 3 min ago`, `live · cached 3 min ago`."""
    paused = not st.snapshot and st.focused is not True
    mode = "PAUSED" if paused else "snapshot" if st.snapshot else "live"
    if not st.oldest:
        return f"{mode}{j}nothing read yet"
    when = age(st.oldest, st.now)
    if st.from_cache:
        return f"{mode}{j}{'cached ' if short else 'from cache, '}{when}"
    return f"{mode}{j}{when}" if short else f"{mode}{j}oldest value {when}"


@dataclass(frozen=True)
class Step:
    """One step of a title line's order (spec A2, C2): the title left on
    line 1 ("" for the status words alone), what has moved below it in
    its order there, and whether the paused hint, the reading tail and
    the long status words are still drawn. A screen lists its steps; the
    first whose line 1 fits is drawn, so each width has one result."""
    title: str
    moved: tuple[str, ...] = ()
    hint: bool = False
    tail: bool = False
    short: bool = True


def ordered_line_one(steps: list[Step], st: "Status", width: int, j: str) -> tuple[Line, Step]:
    """Line 1 of an ordered title, and the step it was drawn at. A paused
    view leads with PAUSED and the age, then the title, then the hint
    (F13); otherwise the title, then the status words. The age never
    leaves the line: the status words are cut from their end only on a
    pane narrower than they are, at the last step, where nothing else is
    left on it (spec section 2)."""
    paused = not st.snapshot and st.focused is not True
    style = WARN if paused else BOLD
    hint = f"{j}{'not focused' if st.focused is False else 'press a key to go live'}" if paused else ""
    tail = f"{j}reading {', '.join(st.fetching)}" if st.fetching else ""

    def text(s: Step) -> str:
        words = status_words(st, j, s.short)
        h, t = hint if s.hint else "", tail if s.tail else ""
        if not s.title:
            return f"{words}{h}{t}"
        return f"{words}{j}{s.title}{h}{t}" if paused else f"{s.title}{j}{words}{t}"

    for s in steps:
        if cells(text(s)) <= width:
            return [(text(s), style)], s
    last = steps[-1]
    return [(cut_end(text(last), width), style)], last


def leading_steps(title: str, droppable: list[str], short_at: int) -> list[Step]:
    """The steps every ordered title starts with: the paused hint, the
    reading tail, then each of `droppable` (the title with one more piece
    left out, in the order they go), and the status words' short form
    taken once `short_at` of those are gone and kept at every later step
    (spec C2: `once a line takes the short form, the later steps keep
    it`)."""
    steps = [Step(title, hint=True, tail=True, short=False), Step(title, tail=True, short=False),
             Step(title, short=False)]
    for i, t in enumerate([title, *droppable]):
        if i:
            steps.append(Step(t, short=i > short_at))
        if i == short_at:
            steps.append(Step(t))
    return steps


def flow(lines: list[Line], piece: Line, joint: str, width: int) -> None:
    """`piece` after the last of `lines`, joined by `joint`, where it fits
    there; otherwise it starts a new line, whole (spec A2, below line 1)."""
    if lines and line_cells(lines[-1]) + cells(joint) + line_cells(piece) <= width:
        lines[-1] = lines[-1] + [(joint, lines[-1][-1][1])] + piece
    else:
        lines.append(list(piece))


def line_cells(line: Line) -> int:
    return sum(cells(t) for t, _ in line)


def status_line(title: str, st: Status, width: int, ascii_only: bool = False) -> Line:
    """A screen's status line with its title cut from its end. The agent
    view and job detail give up parts in an order instead
    (ordered_line_one)."""
    j = sep(ascii_only)
    words = status_words(st, j, short=False)
    tail = f"{j}reading {', '.join(st.fetching)}" if st.fetching else ""
    if st.snapshot or st.focused is True:
        return [(fit(f"{title}{j}{words}{tail}", width), BOLD)]
    # A paused view leads with it, and with how old what it shows is: after
    # the title, a 13-hour-old board read as the fleet now (2026-10-14). The
    # title comes next and the hint last, so a narrow pane cuts the hint,
    # never whose view this is.
    how = "not focused" if st.focused is False else "press a key to go live"
    return [(fit(f"{words}{j}{title}{j}{how}{tail}", width), WARN)]


def oldest_at(records) -> str | None:
    stamps = [(parse_utc(r.get("at")), r.get("at")) for r in records if isinstance(r, dict)]
    stamps = [(t, s) for t, s in stamps if t is not None]
    return min(stamps)[1] if stamps else None


def board_title(agents: list[Agent], now: datetime.datetime, ascii_only: bool = False) -> str:
    # Short: on a narrow pane the status line's live and its age come after
    # it, and a paused line puts it after PAUSED and the age.
    need, unknown = needs_count(agents)
    title = f"Fleet{sep(ascii_only)}{need} of {len(agents)} need you"
    unwatched = sum(1 for a in agents if unwatched_since(a, now) is not None)
    return (title + (f", {unknown} not known" if unknown else "")
            + (f", {unwatched} {UNWATCHED}" if unwatched else ""))


def board_help(needs_first: bool, compact: bool) -> tuple[tuple[str, str], ...]:
    """Every key the board takes; s and v say what they switch to now."""
    return (("↑ ↓, k j", "select the row above, below"), ("PgUp PgDn", "select a page up, down"),
            ("Home End, g G", "select the first, the last row"), ("Enter", "open the selected agent"),
            ("n N", "the next, the previous agent who needs you"),
            ("s", "registry order" if needs_first else "needs-you order"),
            ("v", "full board" if compact else "compact board"),
            ("c", "compare"), ("p", "plan"), ("P", "pull requests in flight"),
            REFETCH_HELP, QUIT_HELP, SELF_HELP)


def board_lines(agents: list[Agent], hosts: dict[str, dict | None], st: Status,
                selected: int | None, width: int, height: int | None, needs_first: bool = False,
                compact: bool = False, notice: str | None = None, ascii_only: bool = False) -> list[Line]:
    """The whole board for a width × height window: a status line, the
    banners, the header, the rows (scrolled to keep the selection in
    view), and the footer: host memory, what was not read, a notice, the
    keys. `agents` are in the order drawn (board_order). A height of None
    is as tall as every row, and a selection of None marks no row: a
    snapshot."""
    cols = board_columns(agents, width, compact)
    # Every shared cause, banner or not, is pointed at from the footer: a
    # cause of two sections or more is never cut into a footer line.
    causes = shared_causes(failed_pairs(agents, BOARD_SECTIONS))

    def questions(pointer: str, limit: int, pointing_only: bool = False) -> list[Line]:
        return failure_lines(agents, BOARD_SECTIONS, width, limit=limit, now=st.now, see_top=causes,
                             pointer=pointer, words=BOARD_WORDS, pointing_only=pointing_only)

    def footer_lines(pointer: str, qs: list[Line] | None = None, host_count: int | None = None,
                     with_notice: bool = True) -> list[Line]:
        """The footer: the first `host_count` host lines (all with None),
        each whole, the `?` lines `qs` (the limit's with None), the notice,
        the keys."""
        # Each host whole or not at all (review F8): a wrapped host line
        # kept in part is a cut pointer.
        entries = [host_lines(h, r, causes, pointer, width) for h, r in sorted(hosts.items())][:host_count]
        notes = [[(fit(notice, width), BOLD)]] if notice and with_notice else []
        lines = [line for entry in entries for line in entry]
        lines += questions(pointer, FOOTER_LIMIT) if qs is None else qs
        return lines + notes + [[(footer_text(BOARD_KEYS, width), DIM)]]

    def body_left(above: list[Line], footer: list[Line]) -> int:
        return BODY_LEAST if height is None else height - 2 - len(above) - len(footer)

    # The board scrolls by its selection, so a banner goes only under the
    # status line, never in the body, where the window could scroll past
    # it while the footer still said `see top` (review ruling R1.1, a
    # departure from spec 10, which puts it in the body). Two banners
    # where they leave the body three rows, else one, else none; with
    # none, every pointer says where each cause is said whole: the agent
    # view (R1.2). The board's title names no host: a banner of one host's
    # cause names it.
    above: list[Line] = []
    pointer = SEE_AGENT
    for limit in (BANNERS_MAX, 1) if causes else ():
        lines = banner_lines(causes, width, MORE_ON_BOARD, limit, BOARD_WORDS)
        if body_left(lines, footer_lines(SEE_TOP)) >= BODY_LEAST:
            above, pointer = lines, SEE_TOP
            break
    # A pane too short for all of it and one row gives way in spec 10's
    # order ("What gives way on a short board", step numbers below), each
    # part whole, until what stays fits beside one row: every line kept
    # outranks a second row (ux-designer-01's answer to Q1). Steps 4-6
    # (A1's hosts summary and title lines) are not built here: the first
    # host line simply goes. The notice, which the spec does not order,
    # goes first, as it did. Past step 8 no line points, so the spare line
    # holds the header, or stays blank, and is never a second row: a row's
    # `?` cells would have nothing saying where their cause is.
    #   (`?` lines, host lines kept, notice, header)
    pointing = questions(pointer, 0, pointing_only=True)
    steps = [(None, None, True, True), (None, None, False, True)]
    steps += [(questions(pointer, limit), None, False, True) for limit in range(FOOTER_LIMIT - 1, -1, -1)]  # 1
    steps += [(questions(pointer, 0), 1, False, True),  # 2: hosts past the first
              (pointing, 1, False, True),  # 3: the tail
              (pointing, 0, False, True)]  # 4: the first host line
    if pointing:
        steps.append((pointing, 0, False, False))  # 7: the header, for the line that points
    steps += [([], 0, False, True), ([], 0, False, False)]  # 8: the line that points
    for qs, host_count, with_notice, header in steps:
        footer = footer_lines(pointer, qs, host_count, with_notice)
        if body_left(above, footer) + (0 if header else 1) >= 1:
            break
    one_row = bool(pointing) and qs == [] and height is not None
    top = [status_line(board_title(agents, st.now, ascii_only), st, width, ascii_only), *above]
    if header:
        top.append(board_header(cols))
    body = [board_row(a, cols, i == selected, st.now) for i, a in enumerate(agents)]
    if not agents:
        body = [[("  no placed agents in the hosts registry", DIM)]]
    room = max(1, len(body) if height is None else height - len(top) - len(footer))
    shown = 1 if one_row else room
    first = 0
    if agents and selected is not None:
        selected = max(0, min(selected, len(agents) - 1))
        first = 0 if selected + 1 <= shown else min(selected - shown + 1, len(body) - shown)
    rows = body[first: first + shown]
    rows += [[("", NORMAL)]] * (room - len(rows))
    return [clip(line, width) for line in (top + rows + footer)][:height]


def clip(line: Line, width: int) -> Line:
    """The renderers' name for fit_line, kept so every screen cuts alike."""
    return fit_line(line, width)


# ── the agent view ──────────────────────────────────────────────────

AGENT_SECTIONS = ("states", "attention", "presence", "proc", "jobs", "closed_jobs", "prs", "tokens", "usage")
# The agent view's sections in reading order, by their headings. Presence
# has none (its line sits under Session), so a cause is never said there.
AGENT_HEADINGS = (("states", "Session"), ("attention", "Attention"), ("proc", "Resources"),
                  ("jobs", "Working jobs"), ("closed_jobs", "Closed jobs"), ("prs", "Pull requests"),
                  ("tokens", "Tokens, 7 days"), ("usage", "Usage windows"))


def first_places(a: Agent, causes) -> dict[Cause, str]:
    """{cause: the heading it is said whole under}: the first section in
    reading order it fails, for each cause past the banners (spec 10)."""
    places: dict[str, str] = {}
    for name, title in AGENT_HEADINGS:
        rec = a.sections.get(name)
        if failed(rec) and (cause := cause_key(rec.get("why") or "no answer")) in causes:
            places.setdefault(cause, title)
    return places


@dataclass
class Samples:
    """Resource samples taken while this view was open, one per distinct
    `at`: a cache hit repeats a sample, and is not a new one."""
    since: str | None = None
    at: list[str] = field(default_factory=list)
    rss_kb: list[float] = field(default_factory=list)
    cpu_pct: list[float] = field(default_factory=list)

    def add(self, record: dict | None) -> None:
        data = ok_data(record)
        if data is None or record.get("at") in self.at:
            return
        self.since = self.since or record.get("at")
        self.at.append(record.get("at"))
        self.rss_kb.append(data.get("rss_kb") if isinstance(data.get("rss_kb"), (int, float)) else None)
        self.cpu_pct.append(data.get("cpu_pct") if isinstance(data.get("cpu_pct"), (int, float)) else None)


def heading(title: str, record: dict | None, now: datetime.datetime) -> Line:
    if record is None:
        return [(title, BOLD), (f"  {UNREAD}", DIM)]
    src = record.get("src") or "?"
    if stale(record):
        return [(title, BOLD), (f"  {src}, {age(record.get('at'), now)}, stale {STALE}", WARN)]
    return [(title, BOLD), (f"  {src}, {age(record.get('at'), now)}", DIM)]


def wrap_cells(text: str, width: int, indent: str = "") -> list[str]:
    """Words into lines of at most `width` cells, later lines indented; a
    word wider than a line is split. The one exception: a single
    character wider than the whole width goes on a line of its own.
    textwrap counts characters, and a line of wide characters it makes
    is twice as wide as it thinks."""
    width = max(1, width)
    # An indent that leaves no room for a cell is dropped, not overflowed.
    indent = indent if cells(indent) < width else ""
    lines: list[str] = []
    line = ""
    for word in text.split():
        while True:
            lead = indent if lines else ""
            sep = " " if line else lead
            if cells(line + sep + word) <= width:
                line += sep + word
                break
            if line:
                lines.append(line)
                line = ""
                continue
            room = width - cells(lead)
            if char_cells(word[0]) > room:
                # It fits the width but not beside the indent: this line
                # goes without the indent rather than over the width.
                lead, room = "", width
            # At least one character, so the word always shrinks. A path is
            # broken after its last `/` that fits, where it has one, so each
            # line holds whole path parts (spec 10: broken, never cut).
            head = take(word, room) or word[0]
            if head != word and "/" in head:
                head = head[:head.rindex("/") + 1]
            lines.append(lead + head)
            word = word[len(head):]
            if not word:
                break
    if line:
        lines.append(line)
    return lines


def not_read(record: dict | None, width: int, see_top=frozenset(), places=None, title: str | None = None) -> list[Line]:
    """Why a section is missing, whole: its point is often at the end (who
    refused, and why), so it is wrapped, never cut. A cause the banner says
    is pointed at, not said again; so is one past the banners, said whole
    only in `places`' section for it (`title` is this one's). Not read yet
    is said under the heading too: a heading followed by nothing reads as
    a section with nothing. The agent view's title names the host, so no
    why here draws it (spec 10)."""
    if record is None:
        return [[(f"  {UNREAD} not read yet", DIM)]]
    if sees_top(record, see_top):
        return [[(f"  {SEE_TOP}", FAILED)]]
    if failed(record):
        where = (places or {}).get(cause_key(record.get("why") or "no answer"))
        if where is not None and where != title:
            return [[(f"  not read (see {where})", FAILED)]]
        text = clean(f"not read: {said_whole(record.get('why') or 'no answer')}")
        return [[("  " + part, FAILED)] for part in wrap_cells(text, max(10, width - 4), indent="  ")]
    if record is not None and ok_data(record) is None:
        return [[("  not read: the answer had no data", FAILED)]]
    if stale(record):
        text = clean(f"{STALE} stale: the last good value; the fresh read failed: "
                     f"{said_whole(record.get('why') or 'no answer')}")
        return [[("  " + part, WARN)] for part in wrap_cells(text, max(10, width - 4), indent="  ")]
    return []


def job_line(j: dict, now: datetime.datetime, width: int) -> Line:
    head = f"  {str(j.get('id', '?')):<5} {str(j.get('state') or '?'):<9} {clock(j.get('updated'), now):>6}  "
    return [(head, NORMAL), (fit(str(j.get("title") or ""), max(0, width - cells(clean(head)))), NORMAL)]


# ── a job's worktree (spec C1, C2 items 6 and 7) ────────────────────

@dataclass(frozen=True)
class WorktreeRead:
    """One job's ask of its account's `worktree` op, as answered: the op's
    reply (agent-fabric control/worktree.py, CONTRACT), or why none was
    read (the ask ran out its wait, fabric-ctl failed, the control agent
    did not answer). A job asked and not answered yet has no WorktreeRead:
    None in its place is `…`."""
    reply: object = None
    why: str | None = None
    # When the answer came, by the wall clock, as a record's `at`: a reading
    # drawn is a value on screen, and the status line names the oldest's age.
    at: str | None = None


WORKTREE_STATES = ("clean", "dirty", "missing")


def recorded(value) -> str | None:
    """A jobs op `branch` or `worktree` that names one: a non-empty string.
    null, empty and any other type are none on record."""
    return value if isinstance(value, str) and value else None


# A job id as the deck names one: in a snapshot's argv and in each
# `worktree` ask's. Another account's jobs op sends `id` unchecked, so one
# that is not this, a list or `-x` say, is never a dict key nor an argument.
JOB_ID = re.compile(r"j[0-9]+")


def job_id(job: dict) -> str | None:
    """The job's id when it is one the deck may ask about, else None."""
    value = job.get("id")
    return value if isinstance(value, str) and JOB_ID.fullmatch(value) else None


def worktree_asked(job: dict) -> bool:
    """Whether the deck asks the `worktree` op for this job: only one whose
    record names a worktree, since the op refuses any other, and whose id
    is a job id, so a row never asked never reads `…`."""
    return job_id(job) is not None and recorded(job.get("worktree")) is not None


def worktree_answer(read: WorktreeRead) -> tuple[dict | None, str | None]:
    """(the op's `ok` reply, None) or (None, why it was not read). Pessimistic:
    a reply this deck cannot read whole is a failure, never `clean`."""
    if read.why is not None:
        return None, read.why
    reply = read.reply
    if not isinstance(reply, dict):
        return None, "the worktree answer is not an object"
    status = reply.get("status")
    if status == "refused":
        return None, str(reply.get("reason") or "the worktree op refused")
    if status == "failed":
        return None, str(reply.get("error") or "the worktree op failed")
    if status != "ok":
        return None, f"the worktree op answered {str(status)!r}"
    if reply.get("state") not in WORKTREE_STATES:
        return None, f"the worktree op's state {str(reply.get('state'))!r} is not one the deck knows"
    return reply, None


def with_readings(st: Status, reads) -> Status:
    """The status with the worktree readings drawn counted toward its
    oldest value (spec C1, revised j329): only one that shows a state. A
    `?`, `…` or `-` shows no value, so its time says nothing of one."""
    stamps = [r.at for r in reads if r is not None and r.at and worktree_answer(r)[0] is not None]
    oldest = oldest_at([{"at": st.oldest}] + [{"at": at} for at in stamps])
    return st if oldest == st.oldest else replace(st, oldest=oldest)


def changed_count(reply: dict) -> int | None:
    """A dirty reply's count of changed paths, when it is one: the op gives
    `dirty` only with at least one, so 0 or less contradicts the state and
    is no count, as a string or a bool is none (spec C1, revised j329)."""
    n = reply.get("changed")
    return n if isinstance(n, int) and not isinstance(n, bool) and n >= 1 else None


def worktree_term(job: dict, read: WorktreeRead | None) -> str:
    """C1's `worktree` term: `-` with no worktree on record, `…` until the
    answer, `?` for one that failed or was refused, else the state."""
    if recorded(job.get("worktree")) is None:
        return NONE
    if job_id(job) is None:
        # A worktree is on record but the id is no job id, so it is never
        # asked: job detail calls that a failed read, and `-` here would
        # read as "none on record" (ux-designer-01's review of #87, j415).
        return NOT_READ
    if read is None:
        return UNREAD
    reply, _ = worktree_answer(read)
    if reply is None:
        return NOT_READ
    if reply["state"] == "dirty":
        n = changed_count(reply)
        # A count the reply did not carry is not guessed: `dirty` alone.
        return "dirty" if n is None else f"dirty {n} changed"
    return reply["state"]


# A cut branch keeps at least this many cells, its `…` counted, before the
# worktree term goes whole instead (spec C1, revised j329).
BRANCH_LEAST = 16
JOB_MORE_INDENT = " " * 8


def take_end(text: str, width: int) -> str:
    """The longest suffix of `text` that fits `width` cells."""
    out, used = [], 0
    for c in reversed(text):
        w = char_cells(c)
        if used + w > width:
            break
        out.append(c)
        used += w
    return "".join(reversed(out))


def fit_end(text: str, width: int) -> str:
    """Clean, then cut to `width` cells from the front, marking the cut:
    the end is what tells apart names that share a start."""
    text = clean(text)
    if width <= 0:
        return ""
    if cells(text) <= width:
        return text
    return "…" + take_end(text, width - 1)


def job_more_line(j: dict, read: WorktreeRead | None, width: int, ascii_only: bool = False) -> Line:
    """C1's DIM second line of a Working or Delivered job row: branch and
    worktree. It has no PR term until jobs and PRs are joined (spec Q-P4):
    on this line `-` means none on record, which a job with a PR has not.

    On a narrow pane the branch is cut first, down to BRANCH_LEAST cells,
    while the worktree term stays whole; then that term goes and the line
    ends ` · …`. The cut keeps the branch's end: every branch of one agent
    starts with the same `<host>/<login>/`, which the title already names,
    so a kept start would tell no two rows apart. Narrower still, the line
    is the branch's end alone, fitted here so fit_line never cuts it from
    the end."""
    j_ = sep(ascii_only)
    branch = clean(recorded(j.get("branch")) or NONE)
    head = JOB_MORE_INDENT + "branch "
    for tail in (j_ + f"worktree {worktree_term(j, read)}", j_ + UNREAD):
        room = width - cells(head) - cells(tail)
        if cells(branch) <= room:
            return [(head + branch + tail, DIM)]
        if room >= BRANCH_LEAST:
            return [(head + fit_end(branch, room) + tail, DIM)]
    return [(head + fit_end(branch, width - cells(head)), DIM)]


def agent_body(a: Agent, samples: Samples, now: datetime.datetime, width: int, ascii_only: bool = False,
               see_top=frozenset(), places=None, job_rows: list[tuple[int, str]] | None = None,
               worktrees: dict[str, WorktreeRead] | None = None, row_spans: list[int] | None = None) -> list[Line]:
    """`job_rows`, when given, gets (line, job id) of each job row drawn,
    in order: the rows C1 selects among; `row_spans` the lines each takes.
    `worktrees` holds each answered `worktree` ask by job id; a job asked
    and not answered is absent."""
    s = a.sections
    out: list[Line] = []
    worktrees = worktrees or {}

    def job_lines_of(jobs: list[dict], more: bool = True) -> list[Line]:
        lines = []
        for j in jobs:
            # A row without an id cannot be opened, so it is not one to select.
            if job_rows is not None and isinstance(j.get("id"), str) and j["id"]:
                job_rows.append((len(out) + len(lines), j["id"]))
                if row_spans is not None:
                    row_spans.append(2 if more else 1)
            lines.append(job_line(j, now, width))
            # A closed job gets none (C1): history, and 200+ rows.
            if more:
                read = worktrees.get(job_id(j)) if worktree_asked(j) else None
                lines.append(job_more_line(j, read, width, ascii_only))
        return lines

    states = s.get("states")
    out.append(heading("Session", states, now))
    out += not_read(states, width, see_top, places, "Session")
    data = ok_data(states)
    if data is not None:
        since = clock(data.get("since"), now)
        out.append([("  state ", DIM), (state_word(data), BOLD), (f" since {since}", NORMAL)])
        session = data.get("last_session")
        if isinstance(session, str) and session:
            more = f"{sep(ascii_only)}resumable" if data.get("resumable") else ""
            out.append([(f"  session {session[:8]}{more}", NORMAL)])
    presence = ok_data(s.get("presence"))
    if presence is not None and isinstance(presence.get("presence"), dict):
        p = presence["presence"]
        word = "online" if p.get("online") else "offline"
        out.append([(f"  {word}{sep(ascii_only)}{p.get('sessions') or 0} session(s)"
                     + (f"{sep(ascii_only)}planning" if p.get("planning") else ""), NORMAL)])
    jobs = open_jobs(ok_data(s.get("jobs")))
    waits = [j for j in jobs if j.get("state") == "blocked" and j.get("blocked_on")]
    for j in waits:
        out.append([("  waits on ", DIM), (fit(f"{j.get('blocked_on')} ({j.get('id')})", max(0, width - 11)), WARN)])
    out.append([("", NORMAL)])

    out += attention_body(s.get("attention"), now, width, watch_line(a, now), see_top, ascii_only, places)

    proc = s.get("proc")
    out.append(heading("Resources", proc, now))
    out += not_read(proc, width, see_top, places, "Resources")
    data = ok_data(proc)
    if data is not None:
        out.append([(f"  RSS {size_kb(data.get('rss_kb'))}  swap {size_kb(data.get('swap_kb'))}  "
                     f"CPU {pct(data.get('cpu_pct'))}  processes {data.get('procs', NONE)}", NORMAL)])
    if len(samples.at) > 1:
        span = max(8, width - 14)
        out.append([("  RSS ", DIM), (sparkline(samples.rss_kb, span, ascii_only), NORMAL)])
        out.append([("  CPU ", DIM), (sparkline(samples.cpu_pct, span, ascii_only), NORMAL)])
        out.append([(f"  {len(samples.at)} samples since {clock(samples.since, now)}, while focused", DIM)])
    out.append([("", NORMAL)])

    rec = s.get("jobs")
    working = working_jobs(jobs)
    out.append(heading(f"Working jobs ({len(working)})" if ok_data(rec) is not None else "Working jobs", rec, now))
    out += not_read(rec, width, see_top, places, "Working jobs")
    out += job_lines_of(working)
    if ok_data(rec) is not None and not working:
        out.append([("  none", DIM)])
    out.append([("", NORMAL)])
    # Shown with its count, or "none", like the working list: a missing
    # heading would read the same as one not read.
    # The count goes right after a short title, so a narrow pane cuts the
    # explanation, never the count.
    delivered = delivered_jobs(jobs)
    title = "Delivered jobs"
    out.append(heading(f"{title} ({len(delivered)})" if ok_data(rec) is not None else title, rec, now))
    # The same record as the working list: its why is said there, or at
    # the top, and pointed at here, never left blank (a blank read as none).
    if failed(rec) and not sees_top(rec, see_top):
        # Where its cause is said whole: under Working jobs, unless that
        # section itself points at the cause's first section (spec 10).
        where = (places or {}).get(cause_key(rec.get("why") or "no answer"), "Working jobs")
        out.append([(f"  not read (see {where})", FAILED)])
    elif ok_data(rec) is None:
        out += not_read(rec, width, see_top, places, "Working jobs")
    if delivered:
        out.append([(fit("  handed over, waiting on someone else's merge", width), DIM)])
    out += job_lines_of(delivered)
    if ok_data(rec) is not None and not delivered:
        out.append([("  none", DIM)])
    out.append([("", NORMAL)])
    rec = s.get("closed_jobs")
    data = ok_data(rec)
    closed = data.get("closed") if data and isinstance(data.get("closed"), list) else []
    total = data.get("closed_total") if data else None
    title = f"Closed jobs ({total})" if isinstance(total, int) else "Closed jobs"
    out.append(heading(title, rec, now))
    out += not_read(rec, width, see_top, places, "Closed jobs")
    out += job_lines_of([j for j in closed if isinstance(j, dict)], more=False)
    if isinstance(total, int) and total > len(closed):
        out.append([(f"  and {total - len(closed)} older", DIM)])
    if data is not None and not closed and not total:
        out.append([("  none", DIM)])
    out.append([("", NORMAL)])

    rec = s.get("prs")
    out.append(heading("Pull requests", rec, now))
    out += not_read(rec, width, see_top, places, "Pull requests")
    data = ok_data(rec)
    if data is not None:
        if data.get("prs_ok") is False or data.get("fetch_ok") is False:
            out.append([("  as of the last fetch: GitHub or origin did not answer", WARN)])
        for p in data.get("prs") or []:
            label = f"#{pr_number(p.get('pr'))}" if pr_number(p.get("pr")) else "no PR"
            out.append([(fit(f"  {label}  {p.get('branch') or ''}  {p.get('ahead') or 0} ahead", width), NORMAL)])
        if not data.get("prs"):
            out.append([("  none in flight", DIM)])
    out.append([("", NORMAL)])

    rec = s.get("tokens")
    out.append(heading("Tokens, 7 days", rec, now))
    out += not_read(rec, width, see_top, places, "Tokens, 7 days")
    data = ok_data(rec)
    tok = data.get("tokens") if data and isinstance(data.get("tokens"), dict) else None
    if tok is not None:
        if tok.get("status") == "no-records":
            out.append([("  no requests recorded", DIM)])
        else:
            reqs = tok.get("requests") if isinstance(tok.get("requests"), dict) else {}
            out.append([(f"  {count(tokens_total(data))} tokens in {count(sum(v for v in reqs.values() if isinstance(v, (int, float))))} requests", NORMAL)])
            models = tok.get("models") if isinstance(tok.get("models"), dict) else {}
            for model, m in list(models.items())[:3]:
                if isinstance(m, dict):
                    n = sum(m.get(k) or 0 for k in ("input", "cache_write", "cache_read", "output") if isinstance(m.get(k), (int, float)))
                    out.append([(fit(f"  {count(n):>7}  {model}", width), NORMAL)])
    elif data is not None:
        out.append([("  no token count in the answer", DIM)])
    out.append([("", NORMAL)])

    rec = s.get("usage")
    out.append(heading("Usage windows", rec, now))
    out += not_read(rec, width, see_top, places, "Usage windows")
    data = ok_data(rec)
    if data is not None:
        said = len(out)
        if data.get("usage_status") not in (None, "ok"):
            out.append([(f"  {data.get('usage_status')}", DIM)])
        for name, label in (("five_hour", "5 hours"), ("seven_day", "7 days")):
            w = data.get(name)
            if isinstance(w, dict):
                out.append([(f"  {label:<8} {pct(w.get('utilization')):>4}  resets {clock(w.get('resets_at'), now)}", NORMAL)])
        if len(out) == said:
            out.append([("  no window in the answer", DIM)])
    return [clip(line, width) for line in out]


def watch_line(a: Agent, now: datetime.datetime) -> Line:
    """The agent view's word on the inbox watch: running, missing and since
    when, or not known (fleet.py does not report it, or could not read it)."""
    data = ok_data(a.sections.get("watch")) or {}
    running, since = data.get("running"), data.get("missing_since")
    if running is True:
        return [("  inbox watch running", NORMAL)]
    if running is False and parse_utc(since):
        flagged = unwatched_since(a, now) is not None
        return [("  inbox watch not running", WAITING if flagged else NORMAL),
                (f", missing since {clock(since, now)} ({age(since, now)})", NORMAL)]
    return [("  inbox watch unknown", DIM)]


def attention_body(rec: dict | None, now: datetime.datetime, width: int,
                   watch: Line | None = None, see_top=frozenset(), ascii_only: bool = False,
                   places=None) -> list[Line]:
    """The attention panel: whether the person is wanted and since when,
    and the session's context and output, each unknown where fleet.py could
    not tell. A waiting job's words are above, under Session."""
    out = [heading("Attention", rec, now)]
    out += not_read(rec, width, see_top, places, "Attention")
    data = ok_data(rec)
    if data is not None:
        level, since = data.get("level"), data.get("since")
        when = f", since {clock(since, now)} ({age(since, now)})" if parse_utc(since) else ", since unknown"
        if level == NEEDS_INPUT:
            reason = data.get("reason")
            why = {"permission": "a permission prompt", "question": "a question"}.get(reason, "the reason not said")
            out.append([("  needs you", NEEDS), (fit(f": {why}{when}", max(0, width - 11)), NORMAL)])
        elif level == WAITS:
            out.append([("  waiting", WAITING), (fit(f" on something not a person{when}", max(0, width - 9)), NORMAL)])
        elif level == CLEAR:
            out.append([("  nothing waits on you", NORMAL)])
        else:
            out.append([("  unknown", FAILED), (": fleet.py sent a level this view does not know", NORMAL)])
        blocked, pending = data.get("blocked"), data.get("pending")
        out.append([(f"  jobs blocked {blocked if isinstance(blocked, int) else 'unknown'}"
                     f"{sep(ascii_only)}queued {pending if isinstance(pending, int) else 'unknown'}", NORMAL)])
        ctx, ctx_at = data.get("context_pct"), data.get("context_at")
        if isinstance(ctx, int) and not isinstance(ctx, bool) and parse_utc(ctx_at):
            out.append([(f"  context {ctx}% in use, sampled {age(ctx_at, now)}", NORMAL)])
        else:
            out.append([("  context unknown: no sample from the status line", DIM)])
        output = data.get("output")
        if output == "recent":
            out.append([("  output recent: written in the last 30 s", NORMAL)])
        elif output == "quiet":
            # fleet.py: a long single response writes nothing until it ends.
            out.append([("  output quiet: nothing written in 30 s, which is not idle", NORMAL)])
        else:
            out.append([("  output unknown", DIM)])
    if watch is not None:
        out.append(watch)
    out.append([("", NORMAL)])
    return out


def project_and_reason(a: Agent) -> tuple[str, str]:
    """(the project the agent works in now, why it is the session's and
    not a job's, or ""): its one active job's project. The session's
    binding is the project it was launched in, which a job in another
    project does not change (spec finding 14), so it stands only with a
    word saying why, and the deck never picks one of several jobs. Jobs
    not read yet and jobs that failed are apart, as `…` is from `?`."""
    session = (ok_data(a.sections.get("states")) or {}).get("project") or NONE
    rec = a.sections.get("jobs")
    jobs = ok_data(rec)
    if jobs is None:
        return session, "(jobs not read yet)" if rec is None else "(jobs not read)"
    active = [j for j in open_jobs(jobs) if j.get("state") == "active"]
    if len(active) != 1:
        return session, "(no single active job)"
    project = active[0].get("project")
    if not isinstance(project, str) or not project.strip():
        return session, "(job names no project)"
    return project, ""


def where_piece(role: str, project: str, reason: str, room: int, j: str) -> str | None:
    """`<role> · <project> (<reason>)` in `room` cells, or None: the
    project is cut from its end first, only as far as needed and never
    below two cells and `…` (`ag…`), then the role the same way. The
    reason says whether the project is the job's at all, so it is never
    cut, and a role or project is never dropped whole (spec A2)."""
    reason = f" {reason}" if reason else ""

    def text() -> str:
        return role + j + project + reason

    for name in ("project", "role"):
        over = cells(text()) - room
        if over <= 0:
            break
        value = project if name == "project" else role
        cut = cut_end(value, max(cells(value) - over, 3))
        project, role = (cut, role) if name == "project" else (project, cut)
    return text() if cells(text()) <= room else None


def agent_where(a: Agent) -> tuple[str, str, str]:
    """(role, project, reason) of line 2: the reason only where there is one."""
    role = clean(str((ok_data(a.sections.get("states")) or {}).get("role") or NONE))
    project, reason = project_and_reason(a)
    return role, clean(str(project)), reason


def agent_title_lines(a: Agent, st: Status, width: int, ascii_only: bool = False) -> list[Line]:
    """The agent view's title lines (spec A2). Line 1 names whose screen
    it is, so the login is never cut while the line can give up anything
    else: the hint, the reading tail, the long status words, then the
    host moves below it, then the login. Below line 1 the login, `@
    <host>` and the where-piece follow in that order, each on the line
    before it where it fits there and on a new line where not."""
    j = sep(ascii_only)
    login, host = clean(a.login), f"@ {clean(a.host)}"
    steps = [*leading_steps(f"{login} {host}", [], 0), Step(login, (host,)), Step("", (login, host))]
    line1, step = ordered_line_one(steps, st, width, j)
    out: list[Line] = [line1]
    below: list[Line] = []
    style = line1[0][1]
    for piece in step.moved:
        # A login is cut only on a pane narrower than it alone, in its middle.
        flow(below, [(cut_name(piece, width), style)], " ", width)
    role, project, reason = agent_where(a)
    room = width - line_cells(below[-1]) - cells(j) if below else -1
    after = where_piece(role, project, reason, room, j) if room > 0 else None
    if after is not None:
        below[-1] = below[-1] + [(j, DIM), (after, DIM)]
        return out + below
    alone = where_piece(role, project, reason, width, j)
    if alone is not None:
        return out + below + [[(alone, DIM)]]
    # A line too narrow for the floor with its reason: the reason goes to
    # the next line, wrapped whole at its spaces, never cut.
    head = where_piece(role, project, "", width, j) or cut_end(role + j + project, width)
    return out + below + [[(head, DIM)]] + [[(part, DIM)] for part in wrap_cells(reason, width)]


@dataclass
class AgentLayout:
    """The agent view laid out but not yet scrolled: the loop places C1's
    selection among `jobs` before it is drawn, so the row it marks is the
    one it will act on."""
    top: list[Line]
    body: list[Line]
    # (body line, job id) of each job row, in drawn order.
    jobs: list[tuple[int, str]]
    # Body lines in sight at once.
    room: int
    # The lines each job row takes, in `jobs`' order: 2 with C1's second line.
    spans: list[int] = field(default_factory=list)


def agent_layout(a: Agent, samples: Samples, st: Status, width: int, height: int | None,
                 ascii_only: bool = False, worktrees: dict[str, WorktreeRead] | None = None) -> AgentLayout:
    """A height of None is as tall as the body."""
    causes = shared_causes((name, rec.get("why") or "no answer") for name in AGENT_SECTIONS
                           if failed(rec := a.sections.get(name)))
    # The banners go under the last title line: the title lines say whose
    # screen and where, and A2 keeps them together.
    title = agent_title_lines(a, st, width, ascii_only)
    # The title lines name the agent's host, so a cause of that host is
    # drawn without it (spec 10). One line is the footer's.
    above, inside, limit = placed_banners(causes, width, height, len(title) + 1, MORE_IN_SECTIONS,
                                          named=frozenset({a.host}))
    top = title + above
    shown, more = banner_causes(causes, limit)
    rows: list[tuple[int, str]] = []
    spans: list[int] = []
    body = inside + agent_body(a, samples, st.now, width, ascii_only, shown, first_places(a, more), rows, worktrees,
                               spans)
    jobs = [(len(inside) + at, job) for at, job in rows]
    room = max(1, len(body) if height is None else height - len(top) - 1)
    return AgentLayout(top, body, jobs, room, spans)


def selected_job_line(line: Line) -> Line:
    """A job row marked as the board marks its selected row: `>` in place
    of the indent's first cell, so no column moves, and reversed whole."""
    text = "".join(part for part, _ in line)
    return [("> " + text[2:] if text.startswith("  ") else "> " + text, SELECTED)]


def layout_lines(layout: AgentLayout, scroll: int, selected: int | None, keys: Footer, width: int,
                 height: int | None) -> tuple[list[Line], int]:
    """The agent view at a scroll, clamped to the body, with the body line
    `selected` marked."""
    body = layout.body
    if selected is not None and 0 <= selected < len(body):
        body = [*body[:selected], selected_job_line(body[selected]), *body[selected + 1:]]
    room = layout.room
    scroll = max(0, min(scroll, len(body) - room))
    shown = body[scroll: scroll + room]
    shown += [[("", NORMAL)]] * (room - len(shown))
    return (layout.top + shown + [[(footer_text(keys, width), DIM)]])[:height], scroll


def agent_lines(a: Agent, samples: Samples, st: Status, scroll: int, width: int, height: int | None,
                keys: Footer = AGENT_KEYS, ascii_only: bool = False,
                worktrees: dict[str, WorktreeRead] | None = None) -> tuple[list[Line], int]:
    """The agent view and the scroll it was drawn at, clamped to the body,
    with no row selected (a snapshot). A height of None is as tall as the
    body."""
    return layout_lines(agent_layout(a, samples, st, width, height, ascii_only, worktrees), scroll, None, keys,
                        width, height)


# ── hosts (spec B) ──────────────────────────────────────────────────
#
# One block a host, from the `host` op as it answers today (agent-fabric
# control/ops/host.py: cpus, loadavg, mem_mb, disk, leases, top_rss, and
# memory_pressure beside them), and the Agents line from the board's own
# sections. Pure, for `snapshot hosts` now and the Hosts screen later.

HOSTS_SECTIONS = ("host", "states", "jobs", "attention", "proc", "tokens")
HOST_LABEL_W = 9
# A CPU slot is a slot of the `cpu` lease, held as `cpu.<k>` (agent-fabric
# lease.py, ADR-010 section 5 rule 9). Other leases are no slots.
CPU_SLOT = re.compile(r"cpu\.([0-9]+)")
DISK_WARN_PCT = 90
# The host op sends no slot total yet (spec Q-P1): said as none known, never
# as a number guessed from the policy file.
SLOT_TOTAL = NONE
MACHINE_WORDS = "Memory, CPU, disk, largest"


def labelled(label: str, parts: list[str], width: int, dot: str, style: str = NORMAL) -> list[Line]:
    """`label` then the parts joined by ` · `, wrapped at the joins under
    the label's indent: a part never breaks inside, and one wider than a
    line is cut with `…` by fit_line."""
    sep, indent = f" {dot} ", " " * HOST_LABEL_W
    lines: list[str] = []
    line = label + " " * max(1, HOST_LABEL_W - cells(label))
    first = True
    for part in parts:
        part = clean(part)
        if first or cells(line + sep + part) <= width:
            line += ("" if first else sep) + part
        else:
            lines.append(line)
            line = indent + part
        first = False
    lines.append(line)
    return [[(text, style)] for text in lines]


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def memory_parts(machine: dict, now: datetime.datetime) -> list[str]:
    mem = machine.get("mem_mb") if isinstance(machine.get("mem_mb"), dict) else {}
    total, avail = _num(mem.get("total")), _num(mem.get("available"))
    parts = [f"{(total - avail) / 1024:.1f} of {total / 1024:.1f} GB used" if total is not None and avail is not None
             else "memory unknown"]
    swap_total, swap_free = _num(mem.get("swap_total")), _num(mem.get("swap_free"))
    if swap_total and swap_free is not None:
        parts.append(f"swap {(swap_total - swap_free) / 1024:.1f} GB")
    pressure = machine.get("memory_pressure")
    if not isinstance(pressure, dict):
        parts.append("pressure unknown")
    elif pressure.get("status") == "ok":
        last = pressure.get("last") if isinstance(pressure.get("last"), list) else []
        sample = last[-1] if last and isinstance(last[-1], dict) else {}
        some, full = _num(sample.get("some_avg10")), _num(sample.get("full_avg10"))
        # Shown as read: the deck sets no threshold for pressure (host_line).
        text = (f"pressure some {some:.1f}% full {f'{full:.1f}%' if full is not None else NONE}" if some is not None
                else "pressure not reported by the kernel")
        hour = pressure.get("hour") if isinstance(pressure.get("hour"), dict) else {}
        worst_some, worst_full = hour.get("some_avg10"), hour.get("full_avg10")
        if isinstance(worst_some, dict) and _num(worst_some.get("value")) is not None:
            full_text = (f"{worst_full['value']:.1f}%" if isinstance(worst_full, dict) and _num(worst_full.get("value")) is not None
                         else NONE)
            text += (f" (worst this hour {worst_some['value']:.1f}% / {full_text}"
                     f" at {clock(worst_some.get('ts'), now)})")
        parts.append(text)
    elif pressure.get("status") == "none":
        parts.append("pressure not sampled yet")
    else:
        parts.append(f"pressure {pressure.get('status') or 'unknown'}")
    return parts


def held_slots(machine: dict) -> list[tuple[int, dict]]:
    leases = machine.get("leases") if isinstance(machine.get("leases"), list) else []
    slots = [(int(m.group(1)), lease) for lease in leases if isinstance(lease, dict)
             and isinstance(lease.get("name"), str) and (m := CPU_SLOT.fullmatch(lease["name"]))]
    return sorted(slots, key=lambda s: s[0])


def cpu_lines(machine: dict, now: datetime.datetime, width: int, dot: str, mark: str) -> list[Line]:
    load = machine.get("loadavg") if isinstance(machine.get("loadavg"), list) else []
    loads = " ".join(f"{v:.1f}" if (v := _num(x)) is not None else NONE for x in load[:3]) or NONE
    cpus = _num(machine.get("cpus"))
    held = held_slots(machine)
    parts = [f"load {loads} over {f'{cpus:.0f}' if cpus else NONE} CPUs" + mark,
             f"slots {len(held)} of {SLOT_TOTAL} held" + mark]
    out = labelled("CPU", parts, width, dot)
    for k, lease in held:
        since = lease.get("since")
        when = f"since {clock(since, now)} ({age(since, now).removesuffix(' ago')})" if parse_utc(since) else "since unknown"
        out.append([(" " * (HOST_LABEL_W + 2) + f"slot {k}  {lease.get('holder') or NONE}  {lease.get('label') or NONE}  {when}",
                     NORMAL)])
    return out


def disk_lines(machine: dict, dot: str, mark: str) -> list[Line]:
    rows = [d for d in (machine.get("disk") if isinstance(machine.get("disk"), list) else []) if isinstance(d, dict)]
    if not rows:
        return [[("Disk" + " " * (HOST_LABEL_W - 4) + "none reported", DIM)]]
    mount_w = min(20, max(cells(clean(str(d.get("mount") or "?"))) for d in rows))
    out: list[Line] = []
    for i, d in enumerate(rows):
        mount = clean(str(d.get("mount") or "?"))
        avail, size, use = _num(d.get("avail_gb")), _num(d.get("size_gb")), _num(d.get("use_pct"))
        free = f"{avail:.0f} of {size:.0f} GB free" if avail is not None and size is not None else "free unknown"
        text = (("Disk" if i == 0 else "").ljust(HOST_LABEL_W) + mount + " " * max(1, mount_w + 2 - cells(mount))
                + f"{free} {dot} {f'{use:.0f} %' if use is not None else NONE}{mark}")
        line: Line = [(text, NORMAL)]
        if use is not None and use >= DISK_WARN_PCT:
            line.append((" WARN", WARN))
        out.append(line)
    return out


def size_mb(mb) -> str:
    v = _num(mb)
    if v is None:
        return NONE
    return f"{v / 1024:.1f} GB" if v >= 1024 else f"{v:.0f} MB"


def largest_parts(machine: dict) -> list[str]:
    """The host op's largest processes by RSS: who and which program, never
    a command line (the op sends none)."""
    rows = [r for r in (machine.get("top_rss") if isinstance(machine.get("top_rss"), list) else []) if isinstance(r, dict)]
    return [f"{r.get('user') or '?'} {r.get('comm') or '?'} {size_mb(r.get('rss_mb'))}" for r in rows[:6]] or ["none reported"]


def summed(group: list[Agent], section: str, value, label: str, show) -> str:
    """One sum over the host's agents: `…` while none is read, `?` where
    every read failed, and how many are missing from a partial sum."""
    recs = [a.sections.get(section) for a in group]
    vals = [v for r in recs if (d := ok_data(r)) is not None and (v := _num(value(d))) is not None]
    if not vals:
        return f"{label} {UNREAD if all(r is None for r in recs) else NOT_READ}"
    missing = len(group) - len(vals)
    return f"{label} {show(sum(vals))}" + (f" ({missing} not read)" if missing else "")


def agents_parts(group: list[Agent]) -> list[str]:
    if not group:
        return ["none placed"]
    words: dict[str, int] = {}
    unread = failed_n = 0
    for a in group:
        rec = a.sections.get("states")
        data = ok_data(rec)
        if data is not None:
            words[state_word(data)] = words.get(state_word(data), 0) + 1
        elif rec is None:
            unread += 1
        else:
            failed_n += 1
    parts = [f"{n} {word}" for word, n in words.items()]
    parts += [f"{n} state {UNREAD}" for n in [unread] if n] + [f"{n} state {NOT_READ}" for n in [failed_n] if n]
    need, unknown = needs_count(group)
    if unknown == len(group):
        parts.append(f"needs you {UNREAD if all(a.sections.get('attention') is None for a in group) else NOT_READ}")
    else:
        parts.append(f"{need} need{'s' if need == 1 else ''} you" + (f", {unknown} not known" if unknown else ""))
    parts.append(summed(group, "proc", lambda d: d.get("rss_kb"), "RSS", size_kb))
    parts.append(summed(group, "proc", lambda d: d.get("cpu_pct"), "CPU", pct))
    parts.append(summed(group, "tokens", tokens_total, "tok 7d", count))
    return parts


def further_causes(group: list[Agent], banners) -> dict[Cause, list[str]]:
    """{cause: the agent sections it fails on this host}, for each cause no
    banner gives: one past the banners, or one that never was a banner's
    (a cause of one section, or one host's cause of one section here).
    Either way the Agents line shows only `?` for it, so the block says it
    (spec 4, B.6). `host` is the machine line's, not an agent's."""
    by: dict[Cause, list[str]] = {}
    for a in group:
        for name in HOSTS_SECTIONS:
            rec = a.sections.get(name)
            if name != "host" and failed(rec) and (cause := cause_key(rec.get("why") or "no answer")) not in banners:
                names = by.setdefault(cause, [])
                if name not in names:
                    names.append(name)
    return by


def further_lines(by: dict[Cause, list[str]], width: int) -> list[Line]:
    """Each further cause said whole under the Agents line: the line after
    the banners points here, and the Agents line shows only `?` (spec 4,
    10). The block's heading names the host, so the line does not."""
    out: list[Line] = []
    for (_, cause), names in by.items():
        # The banner's order: the cause, what it blocks, then what to do.
        remedy = f" {remedy_of(cause)}" if remedy_of(cause) else ""
        text = clean(f"Agents not read: {cause.rstrip('.')}. "
                     f"It blocks {and_list(section_words(names, BOARD_WORDS))}.{remedy}")
        out += [[(part, FAILED)] for part in wrap_cells(text, width, indent="  ")]
    return out


def host_block(host: str, group: list[Agent], record: dict | None, now: datetime.datetime, width: int,
               see_top, ascii_only: bool = False) -> list[Line]:
    dot, rule = ("|", "-") if ascii_only else ("·", "─")
    head = f"{rule * 2} {host} {dot} {len(group)} agent{'' if len(group) == 1 else 's'} "
    if stale(record):
        head += f"{rule * 2} {STALE} {age(record.get('at'), now)}"
    else:
        head += rule * max(2, width - cells(head))
    out: list[Line] = [[(head, BOLD)]]
    further = further_causes(group, see_top)
    # A further cause the machine line says is said there once, with the
    # agent sections it also blocks, never again under Agents.
    own = cause_key(record.get("why") or "no answer") if failed(record) and not sees_top(record, see_top) else None
    also = further.pop(own, None) if own is not None else None
    agents = labelled("Agents", agents_parts(group), width, dot) + further_lines(further, width)
    data = ok_data(record)
    machine = (data or {}).get("machine") if isinstance((data or {}).get("machine"), dict) else None
    if not group:
        return out + [[(f"{MACHINE_WORDS}: not read: no agent placed on this host reads it", DIM)]] + agents
    if record is None:
        return out + [[(label + " " * (HOST_LABEL_W - len(label)) + UNREAD, DIM)]
                      for label in ("Memory", "CPU", "Disk")] + agents + [[("Largest  " + UNREAD, DIM)]]
    if sees_top(record, see_top):
        return out + [[(f"{MACHINE_WORDS}: {SEE_TOP}", FAILED)]] + agents
    if machine is None:
        why = said_whole(record.get("why") or "no answer") if failed(record) else "the answer had no machine"
        if also:
            # The banner's order: the cause, what it blocks, then what to do.
            remedy = remedy_of(own[1])
            why = (f"{own[1].rstrip('.')}. It also blocks {and_list(section_words(also, BOARD_WORDS))}."
                   + (f" {remedy}" if remedy else ""))
        text = clean(f"{MACHINE_WORDS}: not read: {why}")
        return out + [[(part, FAILED)] for part in wrap_cells(text, width, indent="  ")] + agents
    mark = STALE if stale(record) else ""
    out += labelled("Memory", [p + mark for p in memory_parts(machine, now)], width, dot)
    out += cpu_lines(machine, now, width, dot, mark)
    out += disk_lines(machine, dot, mark)
    out += agents
    out += labelled("Largest", [p + mark for p in largest_parts(machine)], width, dot)
    return out


def hosts_lines(agents: list[Agent], order: list[str], hosts: dict[str, dict | None], st: Status, width: int,
                ascii_only: bool = False) -> list[Line]:
    """Every host's block in `order` (the registry's), then any host an agent
    is placed on that the order does not name. `hosts` is one host record a
    machine (fabric_view.host_records)."""
    names = list(order) + [a.host for a in agents if a.host not in order]
    names = list(dict.fromkeys(names))
    causes = shared_causes(failed_pairs(agents, HOSTS_SECTIONS))
    out = [status_line(f"Hosts{sep(ascii_only)}{len(names)} host{'' if len(names) == 1 else 's'}", st, width, ascii_only),
           *banner_lines(causes, width, MORE_ON_HOSTS, words=BOARD_WORDS)]
    # Only the banners' causes are pointed at: any other is said whole in
    # each host block it fails, as the line after the banners says.
    shown, _ = banner_causes(causes)
    for i, host in enumerate(names):
        if i:
            out.append([("", NORMAL)])
        out += host_block(host, [a for a in agents if a.host == host], hosts.get(host), st.now, width,
                          shown, ascii_only)
    return [fit_line(line, width) for line in out]


def help_lines(title: str, keys, width: int, height: int | None, ascii_only: bool = False) -> list[Line]:
    """`?`: every key the screen takes, one a line with what it does. Any
    key closes it, and does nothing else (F16)."""
    key_w = max([0] + [cells(k) for k, _ in keys]) + 2
    body = [[(fit(f"  {k}" + " " * (key_w - cells(k)) + does, width), NORMAL)] for k, does in keys]
    lines = [[(fit(f"Keys{sep(ascii_only)}{title}", width), BOLD)], [("", NORMAL)]] + body
    foot = [[(fit("any key closes this list", width), DIM)]]
    if height is not None:
        room = max(0, height - 1)
        if len(lines) > room:
            # Any key closes the list, so a row cut here could never be
            # reached: the last visible row says how many are hidden.
            shown = max(0, room - 1)
            hidden = len(body) - max(0, shown - 2)
            lines = lines[:shown] + [[(fit(f"… {hidden} more keys: the pane is too short to list them", width), WARN)]][:room]
        lines += [[("", NORMAL)]] * max(0, height - len(lines) - 1)
    return [fit_line(line, width) for line in lines + foot][:height]


def message_lines(title: str, text: str, keys: Footer, width: int, height: int) -> list[Line]:
    """A view that cannot show its data says why, in its own place."""
    body = [[(fit(part, width), NORMAL)] for part in text.splitlines()]
    lines = [[(fit(title, width), BOLD)], [("", NORMAL)]] + body
    lines += [[("", NORMAL)]] * max(0, height - len(lines) - 1)
    return (lines + [[(footer_text(keys, width), DIM)]])[:height]
