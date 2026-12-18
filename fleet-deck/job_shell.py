"""Item D: the account's shell for a job, opened by a person's key.

Three parts, each run by a different process (spec section 6, agent-fabric
ADR-046 section 5 rule 4):

- the hand-over, kept by a view while it shows a job's detail: one file per
  herdr pane, `$XDG_RUNTIME_DIR/fabric-fleet/selection/<HERDR_PANE_ID>.json`,
  naming the login, the job, the time written, and the view's own process id
  with that process's start time. It is the only thing a view writes besides
  fleet.py's cache. Writing it is not an action: the view calls no socket.
  (To name the key in its footer, a view runs herdr's `config check` on the
  operator's config file, which reads it and writes nothing.)
- the action (`fabric-view shell`), a herdr `[[actions]]` entry fired by
  `prefix+t`. herdr runs it outside the panes, with the focused pane's id in
  HERDR_PLUGIN_CONTEXT_JSON. It reads that pane's file, checks it in the
  spec's order, reads the account's open jobs again, and either opens a NEW
  split pane or raises one herdr notice saying why nothing opened and what
  to do. It never types into a pane.
- the pane (`fabric-view shell-pane`), the split's own command: it prints the
  job and its worktree path, runs `moveto <account>`, and holds the pane
  with one line when that ends non-zero.

The action trusts only the login and the job from the file: the worktree
path comes from the jobs data, read again at the press.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable

import view_render as vr

SELECTION_DIR = "selection"
# A herdr public pane id ("w1-3", "w_1-1", "w1:p1"): checked before it names
# a file, so a context naming `../x` can never reach outside the directory.
PANE_ID = re.compile(r"\A[A-Za-z0-9_:.-]{1,64}\Z")
JOB_ID = re.compile(r"\Aj[0-9]{1,9}\Z")
LOGIN = re.compile(r"\A[a-z_][a-z0-9_-]{0,31}\Z")
# A view's file is a few hundred bytes; anything larger is not one.
MAX_FILE = 4096
# Done and dropped are closed whatever list holds them (view_render's count
# rule): such a job is not an open job here either.
CLOSED_STATES = frozenset({"done", "dropped"})

# The pane's environment: the only per-call channel `plugin pane open` has.
# Each value is one environment entry, never part of a shell string.
ENV_ACCOUNT = "FABRIC_SHELL_ACCOUNT"
ENV_JOB = "FABRIC_SHELL_JOB"
ENV_WORKTREE = "FABRIC_SHELL_WORKTREE"
# Why there is no path: "absent" (the account does not send the field) or
# "none" (sent, null or empty: no worktree on record).
ENV_NO_WORKTREE = "FABRIC_SHELL_NO_WORKTREE"
SHELL_ENTRYPOINT = "shell"
OPEN_TIMEOUT_S = 30
NOTICE_TIMEOUT_S = 10
MOVETO = "moveto"


# ── the hand-over: the view's side ─────────────────────────────────

def selection_dir(env: dict[str, str], create: bool) -> tuple[str | None, str]:
    """(directory, why-not): fabric-fleet's cache directory's `selection/`,
    0700 and this user's, as rule 4 names it. A link, another user's
    directory, or one open to others is refused: a file there could be
    forged by whoever can write it."""
    base = env.get("XDG_RUNTIME_DIR")
    if not base:
        return None, "XDG_RUNTIME_DIR is not set"
    parent = os.path.join(base, "fabric-fleet")
    path = os.path.join(parent, SELECTION_DIR)
    # Each level made 0700 on its own: makedirs gives `mode` to the leaf
    # only, and a parent made under the umask is one fleet.py's cache_dir
    # then refuses as not private (#83 r1 F5). The parent is checked as the
    # leaf is: whoever can write it can swap `selection/`.
    for d in (parent, path):
        try:
            if create:
                try:
                    os.mkdir(d, 0o700)
                except FileExistsError:
                    pass
            st = os.lstat(d)
        except FileNotFoundError:
            return None, f"{path} does not exist"
        except OSError as e:
            return None, f"{d}: {e.strerror or e}"
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o077:
            return None, f"{d} is not a private directory of this user"
    return path, ""


def process_start(pid: int) -> str | None:
    """The process's start time, in clock ticks since boot (proc(5) field
    22), or None when it is not running. Read after the last `)`: the
    command name in field 2 may hold spaces and parentheses."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as f:
            raw = f.read().decode("ascii", "replace")
    except OSError:
        return None
    rest = raw.rpartition(")")[2].split()
    # rest[0] is field 3 (state), so field 22 is rest[19].
    return rest[19] if len(rest) > 19 else None


def selection_path(env: dict[str, str], pane: str | None, create: bool = False) -> str | None:
    if not pane or not PANE_ID.match(pane):
        return None
    directory, _ = selection_dir(env, create)
    return os.path.join(directory, f"{pane}.json") if directory else None


def write_selection(env: dict[str, str], login: str, job: str, now: datetime.datetime | None = None,
                    pid: int | None = None) -> bool:
    """Keep this pane's hand-over: written whole to a new file and renamed
    over the old, so the action never reads a half-written one from a live
    view. False when there is nowhere to write it (no pane id, no private
    directory): the view goes on, and the action will say no job is open."""
    path = selection_path(env, env.get("HERDR_PANE_ID"), create=True)
    pid = os.getpid() if pid is None else pid
    start = process_start(pid)
    if path is None or start is None:
        return False
    now = now or datetime.datetime.now(datetime.timezone.utc)
    doc = {"login": login, "job": job, "written_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
           "pid": pid, "start": start}
    tmp = f"{path}.{pid}.tmp"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, json.dumps(doc).encode())
        finally:
            os.close(fd)
        os.replace(tmp, path)
        return True
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return False


def remove_selection(env: dict[str, str], pid: int | None = None) -> None:
    """Leave the pane with no hand-over: on leaving job detail and at exit.
    Only this process's own file is removed, so a view never takes away
    another's (a pane id reused while this one was still shutting down)."""
    path = selection_path(env, env.get("HERDR_PANE_ID"))
    if path is None:
        return
    pid = os.getpid() if pid is None else pid
    try:
        sel = _parse(_read_private(path))
    except _NotAsWritten:
        return
    except FileNotFoundError:
        return
    if sel is not None and sel.pid == pid:
        try:
            os.unlink(path)
        except OSError:
            pass


# ── the hand-over: the action's side ──────────────────────────────

@dataclass(frozen=True)
class Selection:
    login: str
    job: str
    written_at: str
    pid: int
    start: str


class _NotAsWritten(Exception):
    """The file is there, but not as a view writes it."""


def _read_private(path: str) -> bytes:
    """The file's bytes if it is a regular file of this user's, mode 0600.
    Checked on the opened descriptor, so a file swapped in after a check
    is never the one read."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        raise
    except OSError as e:
        raise _NotAsWritten(f"{e.strerror or e}") from e
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise _NotAsWritten("not a regular file")
        if st.st_uid != os.geteuid():
            raise _NotAsWritten("owned by another user")
        if stat.S_IMODE(st.st_mode) != 0o600:
            raise _NotAsWritten(f"mode {stat.S_IMODE(st.st_mode):04o}, not 0600")
        return os.read(fd, MAX_FILE + 1)
    finally:
        os.close(fd)


def _parse(raw: bytes) -> Selection:
    if len(raw) > MAX_FILE:
        raise _NotAsWritten("larger than a view writes")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise _NotAsWritten("not JSON") from e
    if not isinstance(doc, dict):
        raise _NotAsWritten("not an object")
    login, job, written, pid, start = (doc.get(k) for k in ("login", "job", "written_at", "pid", "start"))
    if not (isinstance(login, str) and LOGIN.match(login)):
        raise _NotAsWritten("no login")
    if not (isinstance(job, str) and JOB_ID.match(job)):
        raise _NotAsWritten("no job id")
    if not isinstance(written, str):
        raise _NotAsWritten("no written time")
    # bool is an int in Python, and True is no process id.
    if not (isinstance(pid, int) and not isinstance(pid, bool) and pid > 0):
        raise _NotAsWritten("no process id")
    if not (isinstance(start, str) and start.isdigit()):
        raise _NotAsWritten("no process start time")
    return Selection(login, job, written, pid, start)


# The cases, in the order the action checks them (spec section 6): the first
# that holds is the one the person is told.
NO_FILE = "no-file"
UNREADABLE = "unreadable"
NO_VIEW = "no-view"
# The login is no longer placed, checked before any jobs read: told apart
# from NOT_LISTED (a job gone from the open list) because the remedy differs
# (the board, not the agent view).
NOT_PLACED = "not-placed"
NOT_READ = "not-read"
NOT_LISTED = "not-listed"
SPLIT_FAILED = "split-failed"
OPENED = "opened"


@dataclass(frozen=True)
class Outcome:
    case: str
    login: str | None = None
    job: str | None = None
    # OPENED: the path, or None with `no_path` saying why.
    worktree: str | None = None
    no_path: str | None = None
    # NOT_READ: the jobs read's why; SPLIT_FAILED: herdr's error;
    # UNREADABLE: what was wrong with the file (for the log, not the notice).
    detail: str | None = None


def read_selection(env: dict[str, str], pane: str | None,
                   start_of: Callable[[int], str | None] = process_start) -> Outcome | Selection:
    """The focused pane's hand-over, or the case that stops it: no file,
    not as a view writes it, or its view not running now."""
    if not pane or not PANE_ID.match(pane):
        return Outcome(NO_FILE)
    directory, why = selection_dir(env, create=False)
    if directory is None:
        # No directory at all is no view ever having written one; one that
        # is there but not private is a file not as a view keeps it.
        return Outcome(NO_FILE) if why.endswith("does not exist") or "not set" in why \
            else Outcome(UNREADABLE, detail=why)
    try:
        sel = _parse(_read_private(os.path.join(directory, f"{pane}.json")))
    except FileNotFoundError:
        return Outcome(NO_FILE)
    except _NotAsWritten as e:
        return Outcome(UNREADABLE, detail=str(e))
    # The process check, not the file's age: a killed view cannot remove its
    # file, and a pane id can be reused (rule 4). No age is ever refused.
    if start_of(sel.pid) != sel.start:
        return Outcome(NO_VIEW, sel.login, sel.job)
    return sel


def decide(sel: Selection, placed: Callable[[str], bool],
           read_jobs: Callable[[str], dict | None]) -> Outcome:
    """After the file: the account's open jobs, read now. A login no longer
    placed has no jobs read: no read is attempted for it (NOT_PLACED; a job
    gone from the open list is NOT_LISTED)."""
    if not placed(sel.login):
        return Outcome(NOT_PLACED, sel.login, sel.job)
    rec = read_jobs(sel.login)
    # Only a fresh answer lists jobs "now" (rule 4): fleet.py's last good
    # value, kept while a fresh read fails, is not one.
    if not (isinstance(rec, dict) and rec.get("status") == "ok" and isinstance(rec.get("data"), dict)):
        why = rec.get("why") if isinstance(rec, dict) else None
        return Outcome(NOT_READ, sel.login, sel.job, detail=str(why or "no answer"))
    job = next((j for j in vr.open_jobs(rec["data"]) if j.get("id") == sel.job), None)
    if job is None or str(job.get("state") or "").lower() in CLOSED_STATES:
        return Outcome(NOT_LISTED, sel.login, sel.job)
    if "worktree" not in job:
        return Outcome(OPENED, sel.login, sel.job, no_path="absent")
    path = job.get("worktree")
    if not isinstance(path, str) or not path.strip():
        return Outcome(OPENED, sel.login, sel.job, no_path="none")
    return Outcome(OPENED, sel.login, sel.job, worktree=path)


# ── what the person is told ───────────────────────────────────────
# The words are final: spec section 6 "The words" (j324, language-culture-en).
# A title says why and holds at most the login and the id, so herdr's cut at 80
# never reaches it; a body starts with the remedy, and anything of unbounded
# length (a cause, herdr's error) comes after it, inside herdr's 240.

TITLE_MAX = 80
BODY_MAX = 240
TITLE_PREFIX = "shell not opened: "


def notice(o: Outcome) -> tuple[str, str]:
    """(title, body) of the notice for a case that opens nothing."""
    title, body = _notice(o)
    return TITLE_PREFIX + title, body


def _notice(o: Outcome) -> tuple[str, str]:
    if o.case == NO_FILE:
        return "no job detail is shown in this pane", "open a job's detail in a fleet view, then try again"
    if o.case == UNREADABLE:
        return "this pane's job could not be read", "open the job's detail again in a fleet view, then try again"
    if o.case == NO_VIEW:
        return ("no running fleet view shows a job in this pane",
                "open a job's detail in a running fleet view, then try again")
    if o.case == NOT_READ:
        return (f"the jobs of {o.login} could not be read",
                "try again later. Or copy the worktree path from the job's detail, if it shows one. Cause: "
                + vr.clean(vr.said_whole(o.detail or "no answer")))
    if o.case in (NOT_LISTED, NOT_PLACED):
        title = f"{o.login} has no open job {o.job}"
        if o.case == NOT_PLACED:
            return title, f"go back to the board: {o.login} is no longer placed"
        return title, "go back to the agent view, then press r to read its jobs again"
    if o.case == SPLIT_FAILED:
        return ("herdr could not split this pane",
                "close a pane or make this one larger, then try again. Reason: "
                + vr.clean(" ".join((o.detail or "no answer").split())))
    raise ValueError(f"{o.case} opens a pane: no notice")


def pane_env(o: Outcome) -> dict[str, str]:
    env = {ENV_ACCOUNT: o.login or "", ENV_JOB: o.job or ""}
    if o.worktree is not None:
        # Neutralised here as the pane would print it (rule 8): a NUL from
        # another account's jobs data cannot travel in argv or environ at
        # all, and the pane shows the same text either way.
        env[ENV_WORKTREE] = vr.clean(o.worktree)
    else:
        env[ENV_NO_WORKTREE] = o.no_path or "absent"
    return env


def split_argv(herdr: str, plugin: str, pane: str, env: dict[str, str]) -> list[str]:
    """A new split beside the focused pane, focused, running the plugin's
    `shell` entrypoint. Each value is its own argv element."""
    argv = [herdr, "plugin", "pane", "open", "--plugin", plugin, "--entrypoint", SHELL_ENTRYPOINT,
            "--placement", "split", "--target-pane", pane, "--focus"]
    for k, v in env.items():
        argv += ["--env", f"{k}={v}"]
    return argv


def notice_argv(herdr: str, title: str, body: str) -> list[str]:
    # herdr's parser takes the title only first, before any option (checked
    # live: after --body it is refused). Every title and body here starts
    # with fixed text or a login, never with `-`.
    return [herdr, "notification", "show", title, "--body", body]


# ── the action ───────────────────────────────────────────────────

def action(env: dict[str, str], placed: Callable[[str], bool], read_jobs: Callable[[str], dict | None],
           run: Callable[[list[str]], subprocess.CompletedProcess],
           start_of: Callable[[int], str | None] = process_start) -> Outcome:
    """One press of `prefix+t`: what it did, after doing it."""
    herdr = env.get("HERDR_BIN_PATH") or ""
    try:
        ctx = json.loads(env.get("HERDR_PLUGIN_CONTEXT_JSON") or "{}")
    except ValueError:
        ctx = {}
    pane = ctx.get("focused_pane_id") if isinstance(ctx, dict) else None
    got = read_selection(env, pane if isinstance(pane, str) else None, start_of)
    o = got if isinstance(got, Outcome) else decide(got, placed, read_jobs)
    if o.case == OPENED:
        r = run(split_argv(herdr, env.get("HERDR_PLUGIN_ID") or "fabric.fleet", pane, pane_env(o)))
        if r.returncode == 0:
            return o
        err = (r.stderr or r.stdout or "").strip() or f"exit status {r.returncode}"
        o = Outcome(SPLIT_FAILED, o.login, o.job, detail=err)
    title, body = notice(o)
    run(notice_argv(herdr, title, body))
    return o


def action_main(env: dict[str, str], fleet, why_no_fleet: str | None = None,
                load_placed: Callable[[], dict] | None = None) -> int:
    """`fabric-view shell`: the action as herdr runs it. Without fleet.py
    the file is still checked first; past it, the jobs are not read, with
    why_no_fleet as the cause."""
    placements = None
    if fleet is not None:
        try:
            placements = (load_placed or fleet.load_placements)()
        except Exception as e:  # noqa: BLE001 — said as the not-read case's cause
            why_no_fleet = f"the hosts registry could not be read: {e}"

    def placed(login: str) -> bool:
        # A registry that cannot be read places nobody and unplaces nobody:
        # the read below fails with its why, so the person is told jobs were
        # not read, never that the job is gone.
        return placements is None or login in placements

    def read_jobs(login: str) -> dict | None:
        # The open jobs only, through the account's control agent, read now
        # (max age 0): never the closed-jobs bridge (rule 5).
        if placements is None:
            return {"status": "failed", "why": why_no_fleet or "agent-fabric's fleet.py not found"}
        try:
            doc = fleet.fetch(["jobs"], login, 0)
            return next((a["sections"]["jobs"] for a in doc.get("agents", []) if a.get("login") == login), None)
        except Exception as e:  # noqa: BLE001 — a refusal is the not-read case, with its why
            return {"status": "failed", "why": f"{type(e).__name__}: {e}"}

    def run(argv: list[str]) -> subprocess.CompletedProcess:
        # A notice is quick or lost; a split may wait on a busy server.
        timeout = NOTICE_TIMEOUT_S if argv[1:3] == ["notification", "show"] else OPEN_TIMEOUT_S
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            # ValueError: an argument the OS cannot carry. Said as a failed
            # call, so the press still ends in a notice, never a traceback.
            r = subprocess.CompletedProcess(argv, 1, "", str(e))
        # herdr's answer, in the plugin's log: a notice herdr did not show
        # (toast delivery off, another toast up) is found there.
        print(f"fabric-view shell: {' '.join(argv[1:3])}: {r.returncode} "
              f"{' '.join((r.stdout or r.stderr or '').split())[:300]}", file=sys.stderr)
        return r

    o = action(env, placed, read_jobs, run)
    if o.case not in (OPENED,):
        # herdr logs a plugin command's output: the file's fault is said
        # there, and never in the notice, which is the person's.
        print(f"fabric-view shell: {o.case}" + (f": {o.detail}" if o.detail else ""), file=sys.stderr)
    return 0


# ── the pane ─────────────────────────────────────────────────────

def heading_lines(env: dict[str, str]) -> list[str]:
    """What the pane prints above the prompt: the job, then the worktree
    path alone on its line (escapes neutralised, rule 8), or why there is
    none."""
    job = vr.clean(env.get(ENV_JOB) or "?")
    path = env.get(ENV_WORKTREE)
    if path is not None and path.strip():
        return [f"worktree of job {job}:", vr.clean(path)]
    if env.get(ENV_NO_WORKTREE) == "none":
        return [f"no worktree is recorded for job {job}"]
    return [f"job {job}: this account does not send the worktree path; run `fabric-jobs show {job}` to see it"]


HELD_BARE = "press Enter to close this pane"


def held_line(account: str, status: int | None) -> str:
    """H1 where moveto ran and ended non-zero; the bare line where it never
    started (status None): the case is the failed call, never a status, since
    a shell moveto entered can also end with 127."""
    if status is None:
        return HELD_BARE
    return f"{MOVETO} {vr.clean(account)} ended with status {status}; {HELD_BARE}"


def pane_main(env: dict[str, str], out=None, inp=None,
              call: Callable[[list[str]], int] | None = None) -> int:
    """`fabric-view shell-pane`: the split's command."""
    out = out or sys.stdout
    inp = inp or sys.stdin
    account = env.get(ENV_ACCOUNT) or ""
    for line in heading_lines(env):
        out.write(line + "\n")
    out.flush()
    status: int | None
    rc = 0
    if not LOGIN.match(account):
        status = None
        rc = 2
        out.write("no account given\n" if not account else f"not a valid account name: {vr.clean(account)}\n")
    else:
        moveto = shutil.which(MOVETO) or MOVETO
        if call is None:
            # ctrl+c belongs to the shell inside: this process only waits.
            # A handler, not SIG_IGN, which moveto would inherit across exec.
            signal.signal(signal.SIGINT, lambda *_: None)
            call = subprocess.call
        try:
            status = call([moveto, account])
        except OSError as e:
            out.write(f"{MOVETO}: {e.strerror or e}\n")
            status = None
            rc = 127
        # Killed by a signal: said as a shell says it, 128 + the signal.
        if status is not None and status < 0:
            status = 128 - status
        if status:
            rc = status
    if status == 0:
        return 0
    out.write(held_line(account, status) + "\n")
    out.flush()
    try:
        inp.readline()
    except (KeyboardInterrupt, OSError):
        pass
    return rc


# ── the key: bound only where its notices can be seen ─────────────
# herdr's toast delivery is off by default, and with it off every notice
# above is dropped without a trace: a press would end in silence. So the key
# is bound only where `ui.toast.delivery` is already "herdr". That setting is
# the operator's, for every agent's notices, and is never changed here.

SHELL_ACTION = "fabric.fleet.shell"
SHELL_KEY = "prefix+t"
KEY_BLOCK = f'''
[[keys.command]]
key = "{SHELL_KEY}"
type = "plugin_action"
command = "{SHELL_ACTION}"
description = "open the account's shell for the selected job"
'''
BOUND, FREE, TAKEN, HELD, NO_TOAST, UNREADABLE_CONFIG, UNCHECKED = (
    "bound", "free", "taken", "held", "no-toast", "unreadable", "unchecked")
# Bound, but which of the entry's keys herdr kept cannot be told: the footer
# names none of them.
PARTIAL = "partial"
# The action's entry lists no key. Decided before herdr is asked (herdr has
# disabled nothing, so it has nothing to say), unlike HELD.
NO_KEY = "no-key"
TAKEN_APPENDED = "a [[keys.command]] table added at the end of the file would not be valid TOML"
CHECK_TIMEOUT_S = 10


def config_path(env: dict[str, str]) -> str:
    """FleetDeck's config.toml, found as herdr finds it (src/config/io.rs)."""
    if env.get("HERDR_CONFIG_PATH"):
        return env["HERDR_CONFIG_PATH"]
    base = env.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "agent-fabric-fleetdeck", "config.toml")


def herdr_check(env: dict[str, str], path: str | None = None) -> Callable[[str], list[str] | None]:
    """Ask herdr itself which bindings of a config it disables: `config
    check` prints one line per binding it disables, naming it as
    `keys.command[<n>]` (src/config/keybinds.rs reject_binding). herdr's
    rules (the prefix and its reserved keys, aliases, keys that take typing,
    who keeps a contested key) are herdr's to apply; a copy of them here
    drifted from them review after review on #83.

    With `path`, herdr reads that file and nothing is written: the view's
    way, as a view writes only fleet.py's cache and its hand-over (ADR-046
    rule 4). Without it, the text is written to a private temporary file:
    the setup's way, to ask about prefix+t appended. Either way no server
    is called. The answer counts only when herdr says it checked the file
    it was given (`config: ok` or `config: issues found`, and not "using
    defaults", which is herdr ignoring the file whole); else None, and
    nothing is bound or named."""
    herdr = env.get("HERDR_BIN_PATH") or shutil.which("agent-fabric-fleetdeck", path=env.get("PATH"))
    # HERDR_ENV without FleetDeck's pane marker makes the CLI drop every
    # HERDR_* (src/identity.rs drop_foreign_pane_context), the config path
    # given here included: herdr would then answer for another file.
    child = {k: v for k, v in env.items() if k != "HERDR_ENV"}

    def ask(file: str) -> list[str] | None:
        r = subprocess.run([herdr, "config", "check"], capture_output=True, text=True,
                           timeout=CHECK_TIMEOUT_S, env={**child, "HERDR_CONFIG_PATH": file})
        lines = (r.stdout + r.stderr).splitlines()
        checked = lines[:1] in (["config: ok"], ["config: issues found"])
        return lines if checked and not any("using defaults" in line for line in lines) else None

    def check(text: str) -> list[str] | None:
        if not herdr:
            return None
        import tempfile  # noqa: PLC0415 — only the key's setup asks about a text
        try:
            if path is not None:
                return ask(path)
            with tempfile.TemporaryDirectory(prefix="fabric-shell-key-") as d:
                file = os.path.join(d, "config.toml")
                with open(file, "w", encoding="utf-8") as f:
                    f.write(text)
                return ask(file)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None
    return check


def disables(line: str, index: int) -> bool:
    """Whether one of herdr's lines disables the custom command at that
    index. A conflict line names the binding it kept as well as the one it
    disabled ("kept keys.command[0].key, disabled keys.command[1].key"), and
    a warning may name an entry it does not disable (popup width on a
    non-popup command); neither disables that index. The closing bracket
    keeps [1] from matching [10]."""
    field = f"keys.command[{index}]"
    if field not in line:
        return False
    if f"kept {field}" in line and f"disabled {field}" in line:
        return False    # the entry repeats a key: it still holds it
    if f"disabled {field}" in line:
        return True
    if f"kept {field}" in line:
        return False
    return "disabl" in line


def key_state(text: str, check: Callable[[str], list[str] | None], unbound: bool = True) -> tuple[str, str]:
    """(state, detail) of the shell key in a config's text: BOUND with the
    key as spelled, PARTIAL (bound, but which key herdr kept is not known),
    HELD (herdr disables every key of the action, with its words), FREE or
    TAKEN for prefix+t when the action is unbound, NO_KEY (an entry of the
    action lists no key: decided before herdr is asked), UNCHECKED or
    UNREADABLE_CONFIG or NO_TOAST where it cannot be said. With `unbound`
    False an unbound action is FREE without asking herdr: the footer needs
    only whether a key is bound."""
    import tomllib  # noqa: PLC0415 — only the key's setup and footer read the config
    try:
        cfg = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        return UNREADABLE_CONFIG, str(e)
    toast = ((cfg.get("ui") or {}).get("toast") or {}) if isinstance(cfg.get("ui"), dict) else {}
    delivery = toast.get("delivery") if isinstance(toast, dict) else None
    if delivery != "herdr":
        return NO_TOAST, str(delivery or "off (the default)")
    keys = cfg.get("keys") if isinstance(cfg.get("keys"), dict) else {}
    commands = keys.get("command") if isinstance(keys.get("command"), list) else []
    # Only a plugin_action entry fires the action: with another type (or
    # none, herdr's default `shell`) herdr runs a shell command of that name.
    mine = [i for i, e in enumerate(commands) if isinstance(e, dict) and e.get("command") == SHELL_ACTION
            and e.get("type") == "plugin_action"]
    def listed(entry: dict) -> list[str]:
        key = entry.get("key")
        return [k.strip() for k in (key if isinstance(key, list) else [key]) if isinstance(k, str) and k.strip()]

    if mine and not any(listed(commands[i]) for i in mine):
        return NO_KEY, ""
    if mine:
        lines = check(text)
        if lines is None:
            return UNCHECKED, "herdr could not be asked, or ignored the config whole"
        for i in mine:
            keys = listed(commands[i])
            if not keys:
                continue
            said = [line for line in lines if disables(line, i)]
            if not said:
                return BOUND, keys[0]
            # herdr checks each key of a list on its own and says one line
            # per key it disables. Which key a line is about cannot be read
            # back to the operator's spelling: herdr says its own normalised
            # label (`prefix+T` is `prefix+shift+t`), and its unsafe-key
            # line also quotes a key it did not disable (the `prefix+`
            # form it suggests). So only the count is used: fewer lines than
            # keys leaves at least one key bound, which is not named.
            if len(said) < len(keys):
                return PARTIAL, "; ".join(said)
        return HELD, "; ".join(line for i in mine for line in lines if disables(line, i))
    if not unbound:
        return FREE, ""
    # Unbound: would prefix+t, appended, be kept? Only herdr can say.
    try:
        tomllib.loads(text + KEY_BLOCK)
    except tomllib.TOMLDecodeError:
        return TAKEN, TAKEN_APPENDED
    lines = check(text + KEY_BLOCK)
    if lines is None:
        return UNCHECKED, "herdr could not be asked, or ignored the config whole"
    said = [line for line in lines if disables(line, len(commands))]
    return (TAKEN, "; ".join(said)) if said else (FREE, "")


def bound_key(env: dict[str, str]) -> str | None:
    """The key a footer may name: only one the operator's config binds to
    the action, with notices that can be seen."""
    path = config_path(env)
    try:
        with open(path, encoding="utf-8") as f:
            state, detail = key_state(f.read(), herdr_check(env, path=path), unbound=False)
    except OSError:
        return None
    return detail if state == BOUND else None


def setup_main(args: list[str], env: dict[str, str], out=None) -> int:
    """`fabric-view bind-shell-key [--write]`: say whether prefix+t can be
    bound here, and with --write bind it. It binds only where toast
    delivery is already "herdr", and never touches that setting."""
    out = out or sys.stdout
    path = config_path(env)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    except OSError as e:
        out.write(f"{SHELL_KEY} not bound: {path} could not be read ({e.strerror or e})\n")
        return 1
    state, detail = key_state(text, herdr_check(env))
    refuse = f"{SHELL_KEY} not bound: "
    if state == NO_TOAST:
        out.write(f"{refuse}the key's notices need ui.toast.delivery = \"herdr\" in {path}, and the value is "
                  f"now {detail}. Change that setting yourself, then run this command again\n")
        return 1
    if state == UNREADABLE_CONFIG:
        out.write(f"{refuse}{path} is not valid TOML ({detail})\n")
        return 1
    if state == UNCHECKED:
        out.write(f"{refuse}herdr could not check {path}, or ignored the whole file. "
                  "Run `agent-fabric-fleetdeck config check` to see why\n")
        return 1
    if state == BOUND:
        out.write(f"{SHELL_ACTION} is already bound to {detail}; nothing written\n")
        return 0
    if state == PARTIAL:
        out.write(f"the action {SHELL_ACTION} is bound in {path}, but herdr disables some of the keys it "
                  "lists, so the footer and the help screen show none of them. Nothing written. "
                  f"To have the key shown, list one key only. herdr said: {detail}\n")
        return 0
    if state == NO_KEY:
        out.write(f"{refuse}the action {SHELL_ACTION} is in {path}, but its entry lists no key. "
                  f"Add key = \"{SHELL_KEY}\" to that entry, or remove the entry, then run this command again\n")
        return 1
    if state == HELD:
        out.write(f"{refuse}the action {SHELL_ACTION} is in {path}, but herdr disables every key it lists. "
                  f"Bind it to a key herdr accepts, then run this command again. herdr said: {detail}\n")
        return 1
    if state == TAKEN:
        out.write(f"{refuse}it cannot be added to {path}. Reason: {detail}\n")
        return 1
    if args != ["--write"]:
        out.write(f"{SHELL_KEY} can be bound: add the lines below to {path}, "
                  f"or run this command again with --write:\n{KEY_BLOCK}")
        return 0
    with open(path, "a", encoding="utf-8") as f:
        f.write(KEY_BLOCK)
    out.write(f"{SHELL_KEY} bound in {path}. Run `agent-fabric-fleetdeck server reload-config`; "
              "fleet views opened after that show the key in their footer\n")
    return 0
