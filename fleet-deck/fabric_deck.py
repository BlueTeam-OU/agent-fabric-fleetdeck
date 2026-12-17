"""Fleet Deck: the operator's console over the fleet, on herdr.

One herdr tab per agent account, labelled with its login, holding four
panes: the harness (moveto <account> --wait, activated by one Enter), the
account's shell, its status, and the agent's screen (fabric-view, the
operator's own view of the account). The deck restores the tabs after a herdr or
host restart and then follows them, showing each harness pane's state in
herdr's agent panel.

The deck owns no session ids. The control plane owns which session belongs to
which account; herdr keeps only the layout; moveto and fabric-resume start
sessions. The deck observes the panes and the state stream and acts on the
tabs only by starting a fixed moveto in the operator's own bare shell
(agent-fabric docs/fleet-deck/tab-states.md, #115).

The states and decisions are pure (deck_tabs.py); the `Deck` runs them with
herdr, the stream and /proc injected, so its rules are tested without a
server. The adapters at the bottom run the real commands.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime
import fcntl
import ipaddress
import json
import os
import pwd
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Iterable

from deck_tabs import (
    AGENT,
    ATTACH,
    HARNESS,
    HARNESS_MODES,
    HARNESS_RATIO,
    MODES,
    PANE_ROLES,
    PLAIN,
    RESTORE_WAIT_S,
    RESUME,
    SHELL,
    SSH,
    STATUS,
    WAIT,
    WATCH,
    Arm,
    Before,
    Endpoint,
    Live,
    Seen,
    Shown,
    State,
    ENTRY_GRACE_S,
    QUICK_ENDS_TO_HALT,
    QUICK_EXIT_S,
    Track,
    attached,
    at_start,
    before_live,
    classify,
    display,
    endpoint,
    is_harness,
    known_reason,
    live_from_record,
    lost,
    moveto_in,
    note_live,
    restore,
    settle,
    step,
)

# The executable the deck drives: FleetDeck, never a Herdr found on PATH.
BIN = "agent-fabric-fleetdeck"
# Set beside HERDR_ENV=1 in every process a FleetDeck server starts.
PANE_MARKER = "AGENT_FABRIC_FLEETDECK"


def fleetdeck_env(env: dict[str, str] | None = None) -> dict[str, str]:
    """The environment with a Herdr pane's context removed, by the rule the
    binary applies at start (src/identity.rs drop_foreign_pane_context):
    inside a pane that a Herdr server, not FleetDeck, started, every HERDR_*
    variable names that server's socket, session and config, so none is read."""
    env = dict(os.environ if env is None else env)
    if env.get("HERDR_ENV") == "1" and env.get(PANE_MARKER) != "1":
        return {key: value for key, value in env.items() if not key.startswith("HERDR_")}
    return env


def herdr_config_path() -> str:
    """FleetDeck's config file, as it resolves it (src/config/io.rs config_path)."""
    env = fleetdeck_env()
    if env.get("HERDR_CONFIG_PATH"):
        return env["HERDR_CONFIG_PATH"]
    base = env.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, BIN, "config.toml")


# `[fleet_deck] tabs` in FleetDeck's config.toml (docs/fleetdeck/CONFIGURATION.md):
# whether an account tab's panes connect only while it is focused (j167, the
# default) or every tab's stay connected (the owner, 2026-11-01).
TABS_FOCUS = "focus"
TABS_ALL = "all"


def deck_tabs(path: str) -> tuple[str, str | None]:
    """`[fleet_deck] tabs` as the config sets it, and what is wrong with it.
    Unset, or no file, is "focus" with nothing wrong; a file that does not
    parse, or a value that is neither word, is "focus" too, with the reason:
    the deck keeps the default rather than guess."""
    import tomllib

    try:
        with open(path, "rb") as handle:
            config = tomllib.load(handle)
    except FileNotFoundError:
        return TABS_FOCUS, None
    except (OSError, ValueError) as error:
        return TABS_FOCUS, f"{path} cannot be read ({printable(str(error))})"
    section = config.get("fleet_deck", {})
    value = section.get("tabs", TABS_FOCUS) if isinstance(section, dict) else None
    if value in (TABS_FOCUS, TABS_ALL):
        return value, None
    return TABS_FOCUS, f"{path}: [fleet_deck] tabs is {printable(repr(value))}, neither \"focus\" nor \"all\""

# The workspace an account goes to when the catalogue names no group for it,
# or when its group's workspace no longer exists (the operator removed it).
NEW_WORKSPACE = "New"
# moveto --list's role for an account whose role is not bound yet (or not
# readable). A new account is listed so before its role is bound.
UNBOUND = "-"
# The fleet board's own tab: the views' plugin (herdr-plugin.toml), its
# board entrypoint, under this label. No login is this word: a login with
# a hyphenated suffix or a digit is what the registry places.
FLEET_TAB = "fleet"
FLEET_PLUGIN = "fabric.fleet"
FLEET_ENTRYPOINT = "board"
# The plugin's root, where herdr starts and restores the board's pane: this
# file's directory, as README's `agent-fabric-fleetdeck plugin link <checkout>/fleet-deck`.
BOARD_DIR = os.path.dirname(os.path.realpath(__file__))

# A login is typed into the operator's shell as part of a moveto command, so
# only a plain Linux login is ever used; anything else is skipped, said.
# \Z, never $: `$` also matches before a trailing newline, and a login
# typed into a shell with one would end the line there.
SAFE_LOGIN = re.compile(r"\A[a-z_][a-z0-9_-]{0,31}\Z")


@dataclass(frozen=True)
class Account:
    login: str
    role: str
    # The host the registry places the account on when that is not the
    # deck's own; None for an account of this host.
    host: str | None = None
    # Whether moveto enters it (`moveto <login> --print` says `via: ssh`):
    # always so for an account of this host. One on another host it cannot
    # enter yet gets a tab with its agent screen only.
    enterable: bool = True


def parse_moveto_list(text: str, exclude: Iterable[str]) -> list[Account]:
    """Accounts from `moveto --list` ("account role clones..." per line)."""
    excluded = set(exclude)
    accounts = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0] not in excluded:
            accounts.append(Account(login=fields[0], role=fields[1]))
    return accounts


# agent-fabric ADR-044: a placed login `kinds` names "human" is a person's
# account, not an agent, and has no tab. Read as agent-fabric's
# tools/fabric/fleet.py load_placements reads it, which the board uses.
HUMAN = "human"


def operator_root() -> str:
    """The operator repository, which holds the role catalogue and the hosts
    registry (agent-fabric ADR-045: the engine checkout keeps neither).
    Same rule as agent-fabric's tools/fabric/roots.py operator_root():
    AGENT_FABRIC_OPERATOR when set and non-empty, else projects/blueteam-fabric
    under the login's home from the password database, never $HOME, which a
    session may override. AGENT_FABRIC_ROOT names the engine and plays no part."""
    named = os.environ.get("AGENT_FABRIC_OPERATOR")
    if named:
        return named
    return os.path.join(pwd.getpwuid(os.getuid()).pw_dir, "projects", "blueteam-fabric")


def registry_path(catalog: str | None) -> str:
    """The hosts registry of the checkout the role catalogue is read from
    (<root>/identities/roles/catalog.json), else of the operator repository."""
    if catalog:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(catalog))))
    else:
        root = operator_root()
    return os.path.join(root, "runtime", "hosts", "registry.json")


@dataclass(frozen=True)
class Placement:
    """The registry's placement as the deck reads it: the agents by host,
    the logins kinds marks human, and the entries that are no login and
    host (each said once by the account source, never dropped unsaid)."""

    agents: dict[str, str]
    humans: frozenset[str] = frozenset()
    malformed: tuple[str, ...] = ()
    # The registry's host names (its `hosts`): a host with no agent placed
    # on it is still one of them.
    hosts: frozenset[str] = frozenset()


def parse_placement(registry) -> Placement:
    """ValueError for a registry that has no placement to read, or places
    no agent: the fleet is never read as empty."""
    placement = registry.get("placement") if isinstance(registry, dict) else None
    if not isinstance(placement, dict):
        raise ValueError("it has no placement")
    kinds = registry.get("kinds")
    kinds = kinds if isinstance(kinds, dict) else {}
    agents, humans, malformed = {}, set(), []
    for login, host in placement.items():
        if not isinstance(host, str) or not host:
            malformed.append(printable(repr(login)))
        elif kinds.get(login) == HUMAN:
            humans.add(login)
        else:
            agents[login] = host
    if not agents:
        raise ValueError("it places no agent")
    hosts = registry.get("hosts")
    return Placement(agents, frozenset(humans), tuple(malformed),
                     frozenset(hosts) if isinstance(hosts, dict) else frozenset())


def read_placement(path: str) -> Placement:
    try:
        with open(path, encoding="utf-8") as handle:
            return parse_placement(json.load(handle))
    except (OSError, ValueError) as error:  # JSONDecodeError is a ValueError
        raise AccountsUnreadable(f"the hosts registry {path}: {error}") from None


class AccountsUnreadable(RuntimeError):
    """The account list could not be read; the deck keeps the last one."""


@dataclass
class AccountSource:
    """The fleet's agents as the deck's accounts: every login the hosts
    registry places, on any host, but the excluded ones (the deck's own
    login, --exclude, a human). moveto --list supplies an account's role
    and is the way into one of this host; a login it lists that the
    registry places nowhere gets no tab, said once. Either read failing
    fails the whole list: the deck keeps the one read before."""

    placement: Callable[[], Placement]
    moveto_list: Callable[[], str]
    # Whether moveto enters a login of another host (moveto_enters).
    enters: Callable[[str], bool]
    # The deck's own host; None when it cannot be told: then an account
    # moveto lists is this host's, any other one another host's.
    host: str | None
    exclude: frozenset[str]
    log: Callable[[str], None]
    said: set[str] = field(default_factory=set)
    # login -> host of each account of another host at the last read.
    hosts: dict[str, str] = field(default_factory=dict)
    # Logins moveto has said it enters: not asked again, since a whole tab
    # is never taken back to the screen alone.
    entered: set[str] = field(default_factory=set)

    def __call__(self) -> list[Account]:
        read = self.placement()    # AccountsUnreadable when it cannot be read
        try:
            listed = parse_moveto_list(self.moveto_list(), exclude=self.exclude)
        except Exception as error:
            raise AccountsUnreadable(f"moveto --list: {error}") from None
        placed = {login: host for login, host in read.agents.items() if login not in self.exclude}
        roles = {a.login: a.role for a in listed}
        host = self.local_name(read)
        reasons = {login: "the hosts registry places it on no host" for login in roles.keys() - placed.keys()}
        reasons.update({login: "the hosts registry's kinds marks it human"
                        for login in roles.keys() & read.humans})
        reasons = {login: why for login, why in reasons.items() if login not in self.exclude}
        # Said again should the reason change, or end and come back.
        said = {f"{login}:{why}" for login, why in reasons.items()}
        for login, why in sorted(reasons.items()):
            if f"{login}:{why}" not in self.said:
                self.log(f"{login}: moveto lists it, {why}; no tab for it")
        for entry in read.malformed:
            self._once(f"malformed:{entry}", f"the hosts registry places {entry} on no host name; no tab for it")
        self.said = {key for key in self.said if key.startswith(("host:", "malformed:"))} | said

        def here(login: str) -> bool:
            return placed[login] == host if host is not None else login in roles

        # Accounts of this host in moveto's order, as before the registry,
        # then the other hosts', by host and login. A login placed here that
        # moveto does not list (its account not made yet, or no clone in it)
        # has no tab, as before the registry.
        accounts = [a for a in listed if a.login in placed and here(a.login)]
        self.entered &= placed.keys()
        for login in sorted(placed, key=lambda login: (placed[login], login)):
            if here(login):
                continue
            if login not in self.entered and self.enters(login):
                self.entered.add(login)
            accounts.append(Account(login, roles.get(login, UNBOUND), host=placed[login],
                                    enterable=login in self.entered))
        self.hosts = {a.login: a.host for a in accounts if a.host is not None}
        return accounts

    def local_name(self, read: Placement) -> str | None:
        """This host's name as the registry knows it, or None. A host the
        registry names, with or without an agent placed on it, keeps its
        name: a login placed elsewhere is another host's account even when
        moveto lists one of that name here. A name the registry does not
        know is said once, and the accounts moveto lists are this host's:
        taken by name, every one would read as another host's."""
        # A host an agent is placed on is one too, whether `hosts` lists it or not.
        known = read.hosts | frozenset(read.agents.values())
        if self.host is None or self.host in known:
            self.said = {key for key in self.said if not key.startswith("host:")}
            return self.host
        self._once(f"host:{self.host}", f"this host ({self.host}) is no host the hosts registry names; "
                   "the accounts moveto lists are taken as this host's")
        return None

    def prime(self, read: Placement) -> None:
        """Which accounts are another host's, before the first whole read
        (which also needs moveto): by placement alone, when this host's
        name is known to the registry."""
        host = self.local_name(read)
        if host is not None:
            self.hosts = {login: placed for login, placed in read.agents.items()
                          if placed != host and login not in self.exclude}

    def _once(self, key: str, line: str) -> None:
        if key not in self.said:
            self.said.add(key)
            self.log(line)

    def placed_on(self, login: str) -> str | None:
        """The host of an account of another host; None for one of this
        host, or one not placed."""
        return self.hosts.get(login)


def seed_workspace(role: str, catalog: dict | None) -> str:
    """The workspace the role catalogue seeds for a role, or NEW_WORKSPACE."""
    if not catalog:
        return NEW_WORKSPACE
    groups = set(catalog.get("groups") or [])
    for entry in catalog.get("roles") or []:
        if entry.get("id") == role and entry.get("group") in groups:
            return entry["group"]
    return NEW_WORKSPACE


# ------------------------------------------------------------------ layout


@dataclass(frozen=True)
class PaneInfo:
    pane_id: str
    tab_id: str
    label: str | None


@dataclass(frozen=True)
class AccountTab:
    """A herdr tab whose label is an account login, and its panes by role.
    `adopt` is a single unlabelled pane (a milestone-1 tab) to label as the
    harness; `undetermined` is a tab the operator split by hand, whose panes
    the deck cannot tell apart and so never touches."""

    login: str
    tab_id: str
    workspace_id: str
    panes: dict[str, str]
    adopt: str | None = None
    undetermined: bool = False
    # Further tabs carrying the same login, which the deck leaves to the
    # operator: each may hold a harness pane of its own.
    others: int = 0
    # Panes of the tab that hold no role of their own (unlabelled, another
    # label, a role's label repeated): a tab with any is not shown one pane
    # at a time, since its second row (ui.pane_tabs) does not appear.
    extra: int = 0
    # Its one pane is the agent pane: the tab of an account of another host
    # that moveto cannot enter yet. Undetermined too, so an account of this
    # host never takes such a tab for its own.
    view_only: bool = False


def read_tab(login: str, tab_id: str, workspace_id: str, panes: list[PaneInfo]) -> AccountTab:
    by_role = {p.label: p.pane_id for p in panes if p.label in PANE_ROLES}
    if HARNESS in by_role:
        return AccountTab(login, tab_id, workspace_id, by_role, extra=len(panes) - len(by_role))
    if len(panes) == 1 and not panes[0].label:
        return AccountTab(login, tab_id, workspace_id, by_role, adopt=panes[0].pane_id)
    return AccountTab(login, tab_id, workspace_id, by_role, undetermined=True,
                      view_only=len(panes) == 1 and AGENT in by_role)


# ------------------------------------------------------------- the stream


@dataclass(frozen=True)
class Session:
    session: str
    state: str
    since: str
    # Why a blocked session waits on a person (deck_tabs.REASONS), when the
    # stream says; any other value is read as not said.
    reason: str | None = None
    # sshd's client endpoint, for a session entered over ssh (enter-ssh);
    # None for any other, and for a value that is not an address and port.
    ssh_client: Endpoint | None = None


@dataclass(frozen=True)
class StateRecord:
    """One account's row of `fabric-ctl all states --json`."""

    login: str
    state: str
    sessions: tuple[Session, ...]
    ts: str
    # The host part of the stream's address: fabric-ctl all states reports
    # every host, and the same login may exist on more than one.
    host: str = ""
    last_session: str | None = None
    resumable: bool | None = None


def parse_state_line(line: str) -> StateRecord | None:
    """A record, or None when the line is not one. The stream's row for an
    account with no state on the channel has no `ts`: that is no record.
    Rows come from other accounts: a field of the wrong type is read as
    absent, never trusted to have the shape the deck expects."""
    try:
        row = json.loads(line)
    except (ValueError, RecursionError):  # deeply nested input is not a record
        return None
    if not isinstance(row, dict):
        return None
    address, ts = row.get("address"), row.get("ts")
    if not isinstance(address, str) or not isinstance(ts, str) or parse_utc(ts) is None:
        return None
    rows = row.get("sessions")
    sessions = tuple(
        Session(s["session"], text_or(s.get("state"), "unknown"), text_or(s.get("since"), ""),
                known_reason(s.get("reason")), ssh_client_of(s.get("ssh_client")))
        for s in (rows if isinstance(rows, list) else [])
        if isinstance(s, dict) and isinstance(s.get("session"), str) and s["session"]
    )
    host, _, login = address.rpartition("/")
    resumable = row.get("resumable")
    return StateRecord(
        login=login,
        host=host,
        # Only a record that says "unknown" withholds its sessions (live_of):
        # a row without a state keeps them.
        state=text_or(row.get("state"), ""),
        sessions=sessions,
        ts=ts,
        last_session=text_or(row.get("last_session"), None),
        resumable=resumable if isinstance(resumable, bool) else None,
    )


def ssh_client_of(value) -> Endpoint | None:
    return endpoint(value.get("addr"), value.get("port")) if isinstance(value, dict) else None


def text_or(value, default):
    return value if isinstance(value, str) else default


def parse_utc(stamp):
    if not isinstance(stamp, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def for_this_host(record: StateRecord | None, host: str | None) -> bool:
    """Whether a stream record describes an account on the deck's own host.
    With the host unknown every record is taken, as before hosts mattered."""
    return record is not None and (host is None or record.host == host)


def placed_there(record: StateRecord | None, host: str | None,
                 placed_on: Callable[[str], str | None]) -> bool:
    """Whether a stream record describes an account of another host, from
    the host the registry places it on: such an account reports from
    there, and the same login on any other host is another account."""
    return (record is not None and host is not None and record.host != host
            and placed_on(record.login) == record.host)


def takes_record(record: StateRecord | None, host: str | None,
                 placed_on: Callable[[str], str | None]) -> bool:
    """Whether the deck takes a stream record: one of this host's account,
    or of another host's account from the host it is placed on. A record
    of this host for a login placed on another is of another account of
    the same name, never mixed into that one's."""
    if record is None:
        return False
    if host is None:
        # This host's name unknown: every record is taken, as before hosts
        # mattered, but an account of another host's only from there.
        return placed_on(record.login) in (None, record.host)
    return ((for_this_host(record, host) and placed_on(record.login) is None)
            or placed_there(record, host, placed_on))


def live_of(record: StateRecord | None, now_utc: datetime.datetime) -> Live | None:
    # A record whose state is "unknown" says nothing about sessions, whatever
    # its ts and sessions[] show. ctl writes it for an account that cannot
    # read its session state (sessions [] and a fresh ts, agent-fabric #179),
    # and for a row older than two heartbeats (ts and sessions kept). Read as
    # live = 0, the first would note a fall, and a session that died with
    # herdr would not be resumed. Read as live, the second would show a
    # session that may be gone as running elsewhere. It is no record instead.
    if record is None or record.state == "unknown":
        return None
    posted = parse_utc(record.ts)
    if posted is None:
        return None
    age = (now_utc - posted).total_seconds()
    return live_from_record([(s.session, s.state, s.reason, s.ssh_client) for s in record.sessions], age)


def blocked_since(record: StateRecord | None, since: datetime.datetime | None) -> bool:
    """Whether the record lists a blocked session and was posted after
    `since`, the cutoff the caller keeps while a record that arrived before
    the pane's harness last stopped may still be the newest (Deck.follow
    ends it once a newer one arrives). Read from the sessions themselves:
    ctl keeps them on a row it marks unknown for its age, which `live_of`
    reads as no record."""
    if record is None or not any(s.state == "blocked" for s in record.sessions):
        return False
    posted = parse_utc(record.ts)
    return posted is not None and (since is None or posted > since)


class StreamRecords(dict):
    """login -> its newest record, and `listed`: login -> its newest record
    that says what its sessions are (not ctl's row for an account that
    cannot read its state: unknown, none listed). `listed` is kept as each
    record arrives, not when the deck looks: a record superseded between
    two looks still counts."""

    def __init__(self) -> None:
        super().__init__()
        self.listed: dict[str, StateRecord] = {}

    def __setitem__(self, login: str, record: StateRecord) -> None:
        super().__setitem__(login, record)
        if record.sessions or record.state != "unknown":
            self.listed[login] = record

    # dict's own update and setdefault write past __setitem__, and would
    # leave `listed` behind the records they store.
    def update(self, other=(), /, **kwargs) -> None:
        # Entry by entry, in dict.update's order: a temporary dict would
        # keep only the last of two records for one login.
        pairs = ((key, other[key]) for key in other.keys()) if hasattr(other, "keys") else other
        for login, record in pairs:
            self[login] = record
        for login, record in kwargs.items():
            self[login] = record

    def setdefault(self, login: str, record: StateRecord) -> StateRecord:
        if login not in self:
            self[login] = record
        return self[login]

    def __ior__(self, other):
        self.update(other)
        return self


def posted_after(record: StateRecord | None, earlier: StateRecord | None) -> bool:
    """Whether `record` was posted after `earlier` (None: any record is)."""
    posted = parse_utc(record.ts) if record is not None else None
    if posted is None:
        return False
    before = parse_utc(earlier.ts) if earlier is not None else None
    return before is None or posted > before


def printable(text: str) -> str:
    """Another account's pane text, safe to print on the operator's terminal."""
    return "".join(ch for ch in text if ch == "\t" or (ch.isprintable() and ord(ch) >= 0x20))


# ------------------------------------------------------- the process walk


# Shells a restored pane starts: herdr's default program for a pane.
SHELLS = frozenset({"bash", "zsh", "sh", "fish", "dash", "ksh", "tcsh"})


def is_board(argv: list[str]) -> bool:
    """fabric-view's board: the launcher execs a Python whose `-c` code
    imports fabric_view, with the mode as the last argument."""
    return bool(argv) and argv[-1] == FLEET_ENTRYPOINT and any(
        "from fabric_view import main" in arg for arg in argv[1:])


# The agent overlay's title in herdr-plugin.toml, which FleetDeck makes its
# pane's label: never "agent", the deck's own pane (deck_tabs.AGENT).
OVERLAY_TITLE = "this agent"
# The mode of a `waiting` entry for the agent pane: not a moveto, but the
# agent's screen started in the operator's own shell there.
VIEW = "view"
# Tells an overlay it opens focused (fabric_view.run): a herdr server older
# than its answer to a focus-reporting set reports focus changes only, and a
# pane focused before the view turns reporting on never sends it one. An
# agent pane's view the toggle starts, on a person's key, is told its focus
# by its start instead; one the deck starts waits for a report or a key
# (Deck._start_view).
OPENED_FOCUSED = "FABRIC_VIEW_OPENED_FOCUSED"
# The terminal's focus reports (DECSET 1004), as a view reads them.
FOCUS_IN_REPORT, FOCUS_OUT_REPORT = "\x1b[I", "\x1b[O"
# This start's own mark, which the view puts in its title (view_title): a
# title an earlier view left in the pane must not read as this one ready.
# A view started with one holds its focus unknown until a report arrives.
VIEW_START = "FABRIC_VIEW_START"


def agent_view_command(login: str, start: str | None = None) -> str:
    """What the deck, or the toggle, types into an agent pane at the
    operator's prompt: the agent's screen, kept in the tab (`--in-tab`: it
    fetches at its first focus, and q and Esc do not end it). Not `exec`: a
    view that cannot start leaves its reason on the screen and the pane in
    place, and the toggle starts it again at the next press. Its start's
    mark goes through env(1): a csh-family shell (tcsh is among SHELLS)
    has no NAME=value prefix, and env execs the view, so its argv is still
    is_agent_view's."""
    command = (f"{shlex.quote(os.path.join(BOARD_DIR, 'fabric-view'))} agent "
               f"--agent {shlex.quote(login)} --in-tab")
    return f"env {VIEW_START}={start} {command}" if start else command


def view_title(login: str, start: str | None = None) -> str:
    """The terminal title an in-tab view sets once it hears focus changes
    (fabric_view.run writes it after turning focus reporting on): from
    outside the pane, the one sign that a focus change now reaches it. With
    the start's mark, so it is this start's sign; the view clears the
    title as it ends."""
    return f"fabric-view agent {login} {start}" if start else f"fabric-view agent {login}"


@contextlib.contextmanager
def view_lock(directory: str | None = None):
    """One start of an agent screen, or one toggle, at a time for this OS
    user: the deck's restore and FleetDeck's concurrent plugin actions
    would otherwise each find the same pane bare and type into it twice.
    The directory is fixed by the uid, never by the caller's environment,
    which the deck and a plugin action do not share: /tmp where the uid
    has no /run/user directory, never tempfile's TMPDIR."""
    with open(uid_lock_path("views", directory), "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def uid_lock_path(name: str, directory: str | None = None) -> str:
    uid = os.getuid()
    run_dir = f"/run/user/{uid}"
    base = directory or (run_dir if os.path.isdir(run_dir) else "/tmp")
    return os.path.join(base, f"fabric-deck-{name}.{uid}.lock")


@contextlib.contextmanager
def harness_lock(directory: str | None = None):
    """One typist at a time into an attach-mode harness pane, for this OS
    user: the controller and `start --auto` are two processes, each finding
    the pane bare by its own look, and a line typed after an attach that has
    not started yet is read by that attach and reaches the agent. Taken
    as view_lock is, by the uid's own directory."""
    with open(uid_lock_path("harness", directory), "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


# How long a typist holds harness_lock for the attach it typed to start:
# the shell's ENTRY_GRACE_S, polled.
HARNESS_START_POLLS = 40
HARNESS_POLL_S = ENTRY_GRACE_S / HARNESS_START_POLLS


def typed_at_bare_shell(info_of: Callable[[], dict], act: Callable[[], None],
                        sleep: Callable[[float], None], wait: bool,
                        directory: str | None = None) -> bool:
    """Run `act` (what is typed) only if the pane is at a bare shell when
    looked at again under harness_lock; whether it ran. With `wait` (an
    attach was typed), the lock is held until the pane is no longer bare
    or ENTRY_GRACE_S has passed, so the other typist's look finds the
    attach running, not the shell it has not left yet."""
    with harness_lock(directory):
        if not at_bare_shell(info_of()):
            return False
        act()
        if wait:
            for _ in range(HARNESS_START_POLLS):
                if not at_bare_shell(info_of()):
                    break
                sleep(HARNESS_POLL_S)
        return True


# How long a start waits for the view it typed, polled: Python's start and
# fleet.py's import, with a margin. Past it the lock is let go regardless.
VIEW_START_POLLS = 40
VIEW_POLL_S = 0.125


def view_ready(panes: list[dict], pane: str, login: str, start: str | None = None) -> bool:
    """Whether the view in `pane` has turned focus reporting on, by its
    title: this start's own, or, for a view whose mark could not be read
    (view_mark), any agent screen's for this login."""
    title = next((p.get("terminal_title") for p in panes if p.get("pane_id") == pane), None)
    if not isinstance(title, str):
        return False
    if start:
        return title == view_title(login, start)
    return title == view_title(login) or title.startswith(view_title(login) + " ")


def wait_ready(herdr, pane: str, login: str, sleep: Callable[[float], None], start: str | None = None) -> bool:
    for _ in range(VIEW_START_POLLS):
        if view_ready(herdr.call("pane", "list").get("panes", []), pane, login, start):
            return True
        sleep(VIEW_POLL_S)
    return False


def new_mark() -> str:
    return uuid.uuid4().hex[:12]


# How many times the focus is read and told before it settles. A change after
# a read that agrees with what was told reaches the view as herdr's own
# report, after this one. Past the bound (the person moving again within
# every round trip), the view is left unfocused (tell_focus).
FOCUS_READS = 3


def tell_focus(herdr, pane: str, login: str) -> None:
    """Send the view its pane's focus as it is, and again while a read after
    the send disagrees with what was sent: the person may move between the
    read and the send, and herdr's report of that move would arrive before
    this one. Sent only while the view holds the pane's foreground: three
    bytes for it, never for a shell."""
    def tell(report: str) -> bool:
        if not any(is_agent_view(p.get("argv") or [], login)
                   for p in herdr.process_info(pane).get("foreground_processes") or []):
            return False
        herdr.call("pane", "send-text", pane, report)
        return True

    told = None
    for _ in range(FOCUS_READS):
        now = any(p.get("pane_id") == pane and p.get("focused") is True
                  for p in herdr.call("pane", "list").get("panes", []))
        if now == told:
            return
        if not tell(FOCUS_IN_REPORT if now else FOCUS_OUT_REPORT):
            return
        told = now
    if told:
        # No read agreed with the last report, and it said focused: left
        # unverified, it could keep a hidden view fetching. Unfocused
        # instead: a person who is there gets it live at a key.
        tell(FOCUS_OUT_REPORT)


def start_view(herdr, pane: str, login: str, focused: bool, sleep: Callable[[float], None]) -> str:
    """Type the agent's screen into a bare pane, under view_lock, and hold
    on until the next one to look cannot misread the pane: until the shell
    has handed its foreground on; and, for a pane focused at the start,
    until the view sets its title (it hears focus changes from then on) and
    is told its focus as it is then.

    A marked view holds its focus unknown, fetching nothing, until a focus
    report or a key: the focus at the start is a snapshot, and herdr drops
    every change made before the view turns reporting on. So the report is
    the real one, read once the view can hear, and a view that never gets
    it (it took longer than the bound) waits for a key, never fetches while
    hidden. herdr itself answers the view's turning reporting on with its
    viewers' real focus; the report told here is for an older server, which
    does not."""
    # Every start is marked: the toggle reads a running view's mark
    # (view_mark) to know its title from one a killed view left behind.
    start = new_mark()
    herdr.call("pane", "run", pane, agent_view_command(login, start))
    if focused:
        sleep(VIEW_POLL_S)
        if wait_ready(herdr, pane, login, sleep, start):
            tell_focus(herdr, pane, login)
        return start
    # Unfocused (every start by the deck: a restore, a restart of an ended
    # screen): the shell's foreground handed on is
    # enough here, so a restore of every tab does not wait for each view's
    # Python to start. A focus moved there before the view can hear it (the
    # second row's pick, a click) is answered by herdr as the view turns
    # reporting on (an older server drops it, and the view fetches at its
    # first key): the deck never tells it a focus inferred from the
    # pane list, which is the server's default target and no client's own,
    # so a view nobody watches is never set fetching. The toggle waits for
    # the view to hear before it moves the focus there (fabric_view._turn).
    for _ in range(VIEW_START_POLLS):
        sleep(VIEW_POLL_S)
        if not at_bare_shell(herdr.process_info(pane)):
            return start
    return start


def view_mark(pid: int, proc_root: str = "/proc") -> str | None:
    """The start mark in a running view's environment (the deck and the
    toggle run as the operator, as the view does), or None: unreadable, or
    a view started without one."""
    try:
        with open(os.path.join(proc_root, str(pid), "environ"), "rb") as handle:
            entries = handle.read().split(b"\0")
    except OSError:
        return None
    prefix = f"{VIEW_START}=".encode()
    return next((e[len(prefix):].decode("ascii", "replace") for e in entries if e.startswith(prefix)), None)


# The programs fabric-view runs as on its way to the view: env(1), the
# launcher's bash, then the Python it execs (fabric-python or a python3).
_VIEW_STARTERS = frozenset({"env", "bash", "fabric-python"})


def _is_fabric_view(argv: list[str]) -> bool:
    """fabric-view at any step of its start: env(1) or the bash launcher,
    each naming the `fabric-view` script, then the Python the launcher
    execs, whose code imports fabric_view. The arguments stay last
    throughout, and the pid is the same one from env to Python. Another
    program given the script (an editor, a pager) is not it."""
    if not argv:
        return False
    # The launcher's code is no argument an editor or pager is given: it
    # names the view whatever the interpreter is called (AGENT_FABRIC_PYTHON).
    if any("from fabric_view import main" in arg for arg in argv[1:]):
        return True
    program = os.path.basename(argv[0])
    return (program in _VIEW_STARTERS or program.startswith("python")) and any(
        os.path.basename(arg) == "fabric-view" for arg in argv[1:])


def is_overlay_view(argv: list[str]) -> bool:
    """fabric-view's agent overlay (the plugin's `agent` pane): the mode
    alone, last."""
    return bool(argv) and argv[-1] == "agent" and _is_fabric_view(argv)


def is_agent_view(argv: list[str], login: str) -> bool:
    """fabric-view's agent screen for this login, kept in its tab: the mode
    and its arguments last."""
    return argv[-4:] == ["agent", "--agent", login, "--in-tab"] and _is_fabric_view(argv)


def same_dir(a: str | None, b: str) -> bool:
    return isinstance(a, str) and os.path.realpath(a) == os.path.realpath(b)


def at_bare_shell(info: dict) -> bool:
    """A shell at its prompt: its own foreground group, and a shell's argv
    with no command: options only (`-l`, `-i`), never `-c` or a script. A
    plugin pane's program also leads its own group, and a shell running a
    script (`bash -c …`, `bash x.sh`) is a program reading its own input:
    whatever is typed there goes to it, not to a prompt."""
    shell, group = info.get("shell_pid"), info.get("foreground_process_group_id")
    if shell is None or shell != group:
        return False
    fg = info.get("foreground_processes") or []
    return bool(fg) and all(_interactive_shell(p.get("argv") or []) for p in fg)


# The options a shell may have and still be at its prompt, by allowlist: any
# other (-c, fish's --command=, a script, --rcfile's value) may run a command
# that reads what is typed. Short ones may cluster (-il).
_PROMPT_SHORT_OPTIONS = frozenset("ilsp")
_PROMPT_LONG_OPTIONS = frozenset({"--login", "--interactive", "--norc", "--noprofile", "--noediting",
                                  "--no-config", "--no-rcs", "--posix", "--private"})


def _interactive_shell(argv: list[str]) -> bool:
    if not argv or os.path.basename(argv[0]).lstrip("-") not in SHELLS:
        return False
    return all(arg in _PROMPT_LONG_OPTIONS or (
        arg.startswith("-") and not arg.startswith("--") and len(arg) > 1
        and set(arg[1:]) <= _PROMPT_SHORT_OPTIONS) for arg in argv[1:])


def ssh_harness(live: Live | None, endpoints: frozenset[Endpoint] | None,
                sole_pane: bool = False) -> bool | None:
    """Whether a harness runs in a pane entered over ssh, from the stream.
    sshd starts the account's session, so its harness is no descendant of
    the pane's `ssh` and the /proc walk cannot see it. What links the two is
    the connection: `endpoints` are the client ends of the pane's own ssh
    (proc_ssh_endpoints), and a session enter-ssh started carries sshd's
    view of the same end (`ssh_client`). A live session with one of them is
    this pane's; none is a session started elsewhere.

    With no endpoint read (a ProxyJump or ProxyCommand ssh talks through a
    pipe, a ControlMaster client through a unix socket, and a pane read
    while ssh connects has no established socket yet), nothing links the
    pane to a session, and the account's live session is taken as the
    pane's, as before ssh_client existed: a session started elsewhere then
    reads as running here, and an Enter there is still refused by
    fabric-resume. A stale or missing record says nothing (None).

    A session whose ssh connected before enter-ssh recorded ssh_client has
    no link either, and the deck that kept it in memory may have restarted
    since. When no session of the record carries an ssh_client, exactly one
    is live, and this is the login's `sole_pane` in the deck, that session
    is taken as this pane's, as before ssh_client existed. Any ssh_client
    in the record, a second live session or a second tab of the login is
    left to the link: two candidates are never guessed between."""
    if live is None or not live.fresh:
        return None
    if not endpoints:
        return live.count >= 1
    if sole_pane and not live.linked and live.count == 1:
        return True
    return not live.ssh_clients.isdisjoint(endpoints)


# /proc/net/tcp's state column for an established connection (include/net/tcp_states.h).
TCP_ESTABLISHED = "01"


def proc_ssh_endpoints(pid: int, proc_root: str = "/proc") -> frozenset[Endpoint] | None:
    """The local ends of the established TCP connections of `pid`, the
    pane's ssh: the operator's own process, so its fds are readable. The
    inode behind each `socket:[<inode>]` fd is looked up in the process's
    own net/tcp and net/tcp6. None when none is found."""
    fd_dir = os.path.join(proc_root, str(pid), "fd")
    inodes = set()
    try:
        names = os.listdir(fd_dir)
    except OSError:
        return None
    for name in names:
        try:
            target = os.readlink(os.path.join(fd_dir, name))
        except OSError:
            continue
        if target.startswith("socket:[") and target.endswith("]"):
            inodes.add(target[len("socket:["):-1])
    found = set()
    for table in ("tcp", "tcp6"):
        try:
            with open(os.path.join(proc_root, str(pid), "net", table), encoding="ascii", errors="replace") as f:
                rows = f.read().splitlines()[1:]
        except OSError:
            continue
        for row in rows:
            fields = row.split()
            # sl local rem st tx:rx tr:when retrnsmt uid timeout inode ...
            if len(fields) < 10 or fields[3] != TCP_ESTABLISHED or fields[9] not in inodes:
                continue
            end = proc_net_endpoint(fields[1])
            if end is not None:
                found.add(end)
    return frozenset(found) or None


def proc_net_endpoint(field: str) -> Endpoint | None:
    """`0100007F:A2B4` as /proc/net/tcp{,6} writes it: the address as 32-bit
    words, each in the host's byte order, and the port in hex."""
    addr, _, port = field.partition(":")
    try:
        raw = bytes.fromhex(addr)
        number = int(port, 16)
    except ValueError:
        return None
    if len(raw) not in (4, 16):
        return None
    if sys.byteorder == "little":
        raw = b"".join(raw[i:i + 4][::-1] for i in range(0, len(raw), 4))
    return endpoint(str(ipaddress.ip_address(raw)), number)


def proc_parents(proc_root: str = "/proc") -> dict[int, int]:
    """pid -> parent pid, from each process's `stat`. Only `stat` is read here:
    another account's processes are walked, never inspected."""
    parents: dict[int, int] = {}
    try:
        names = os.listdir(proc_root)
    except OSError:
        return parents
    for name in names:
        if not name.isdigit():
            continue
        try:
            with open(os.path.join(proc_root, name, "stat"), encoding="utf-8", errors="replace") as f:
                stat = f.read()
        except OSError:
            continue  # gone since the listing
        # "pid (comm) state ppid ...": comm may hold spaces and parentheses.
        fields = stat[stat.rfind(")") + 2:].split()
        if len(fields) > 1 and fields[1].isdigit():
            parents[int(name)] = int(fields[1])
    return parents


def proc_argv(pid: int, proc_root: str = "/proc") -> list[str]:
    """A descendant's `cmdline`, the one other file of another account's
    process the deck reads (fabric-coordinator, 01a11ab6-46f3)."""
    try:
        with open(os.path.join(proc_root, str(pid), "cmdline"), "rb") as f:
            raw = f.read()
    except OSError:
        return []
    return [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part]


def harness_under(root: int, parents: dict[int, int], argv: Callable[[int], list[str]]) -> bool:
    """Whether a harness runs among the descendants of `root` (a pane's
    moveto sudo). sudo runs the account in a pty of its own (use_pty), so
    the harness is never in the pane's foreground and is found here instead
    (measured live, GZCoord seq 22145)."""
    children: dict[int, list[int]] = {}
    for pid, parent in parents.items():
        children.setdefault(parent, []).append(pid)
    queue, seen = list(children.get(root, [])), set()
    while queue:
        pid = queue.pop()
        if pid in seen:
            continue
        seen.add(pid)
        if is_harness(argv(pid)):
            return True
        queue.extend(children.get(pid, []))
    return False


# ------------------------------------------------------------ the record


def load_befores(path: str) -> dict[str, Before] | None:
    """The deck's record of whether each account's session was running, read
    only at a restore. None when there is none yet (a first run); an entry
    of the wrong shape is read as absent."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError:
        return None
    except ValueError:
        return {}
    accounts = data.get("accounts") if isinstance(data, dict) else None
    if not isinstance(accounts, dict):
        return {}
    befores = {}
    for login, entry in accounts.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("running"), bool):
            continue
        fall_at, server = entry.get("fall_at"), entry.get("fall_server")
        pending = (isinstance(fall_at, (int, float)) and isinstance(server, list) and len(server) == 2
                   and all(isinstance(x, int) for x in server))
        befores[login] = Before(entry["running"], fall_at if pending else None,
                                tuple(server) if pending else None)
    return befores


def save_befores(path: str, befores: dict[str, Before]) -> None:
    """Written whole and renamed into place, readable only by the operator: it
    holds a login, whether its session was running, and a pending fall's time
    and herdr server, nothing else."""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    data = {"accounts": {
        login: {"running": b.running, "fall_at": b.fall_at,
                "fall_server": list(b.fall_server) if b.fall_server else None}
        for login, b in befores.items()
    }}
    tmp = f"{path}.{os.getpid()}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, sort_keys=True)
    os.replace(tmp, path)


def state_dir() -> str:
    state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(state, "fabric-deck")


def befores_path() -> str:
    return os.path.join(state_dir(), "before.json")


def boot_lock_path() -> str:
    """Held by `fleet-deck start --auto` for as long as it boots the fleet."""
    return os.path.join(state_dir(), "boot.lock")


def lock_path() -> str:
    return os.path.join(state_dir(), "deck.lock")


def hold_lock(path: str) -> int | None:
    """The one-deck-per-login lock: a POSIX record lock on `path`, held for
    the life of the process. None when another deck holds it. A lock, not a
    pid file, so a deck that died leaves nothing to clean: the kernel drops
    it with the process. A record lock, not flock, because `lock_holder`
    can ask the kernel who holds it without taking it: a probe that locked,
    even shared, would make a deck starting in that instant refuse to run."""
    import fcntl

    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    # For a person reading the file; lock_holder asks the kernel instead.
    os.ftruncate(fd, 0)
    os.write(fd, f"{os.getpid()}\n".encode())
    return fd


# struct flock on Linux: l_type, l_whence, l_start, l_len, l_pid.
_FLOCK = "hhqqi"


def lock_holder(path: str) -> int | None:
    """The pid of the deck holding the lock, as the kernel reports it
    (F_GETLK), or None when no deck runs. Takes no lock."""
    import fcntl
    import struct

    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    try:
        query = struct.pack(_FLOCK, fcntl.F_WRLCK, os.SEEK_SET, 0, 0, 0)
        kind, _, _, _, pid = struct.unpack(_FLOCK, fcntl.fcntl(fd, fcntl.F_GETLK, query))
    finally:
        # Closing any descriptor of the file drops the record locks this
        # process holds on it, so the deck itself never calls this.
        os.close(fd)
    return None if kind == fcntl.F_UNLCK else pid


def herdr_socket_path() -> str | None:
    """The socket the deck's herdr commands reach, as herdr itself resolves
    it when no --session is passed (src/session.rs configure_from_args and
    active_api_socket_path): HERDR_SOCKET_PATH, else the session
    HERDR_SESSION names, else the default session; each session's socket as
    herdr lists it, never re-derived here."""
    env = fleetdeck_env()
    if env.get("HERDR_SOCKET_PATH"):
        return env["HERDR_SOCKET_PATH"]
    named = env.get("HERDR_SESSION")
    if named == "default":
        named = None
    try:
        result = subprocess.run([BIN, "session", "list", "--json"],
                                capture_output=True, text=True, timeout=30)
        sessions = json.loads(result.stdout).get("result", json.loads(result.stdout)).get("sessions", [])
    except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError):
        return None
    wanted = (lambda s: s.get("name") == named) if named else (lambda s: s.get("default"))
    return next((s.get("socket_path") for s in sessions if isinstance(s, dict) and wanted(s)), None)


def server_instance(path: str | None, proc_root: str = "/proc") -> tuple[int, int] | None:
    """herdr's server instance: the pid at the socket's other end
    (SO_PEERCRED) and that process's raw start time in clock ticks (field 22
    of its stat), so a server restarted under a reused pid is still another
    instance. None when the socket does not answer or the process cannot be
    read, which the deck treats as a loss."""
    import socket
    import struct

    if not path:
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(5)
            sock.connect(path)
            cred = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    except OSError:
        return None
    pid = struct.unpack("3i", cred)[0]
    ticks = start_ticks(pid, proc_root)
    return (pid, ticks) if ticks is not None else None


def start_ticks(pid: int, proc_root: str = "/proc") -> int | None:
    try:
        with open(os.path.join(proc_root, str(pid), "stat"), encoding="utf-8", errors="replace") as f:
            stat = f.read()
    except OSError:
        return None
    fields = stat[stat.rfind(")") + 2:].split()
    # starttime is the 22nd field of stat, the 20th after "pid (comm)".
    return int(fields[19]) if len(fields) > 19 and fields[19].isdigit() else None


# ---------------------------------------------------------------- the deck

AGENT_SOURCE = "fabric"
AGENT_LABEL = "claude"
# herdr's pane metadata token naming the account (src/transition_sound.rs).
ACCOUNT_TOKEN = "account"
# How often the deck looks at every harness pane.
POLL_S = 2
# What an account tab's shell and status panes show while their tab is not
# focused: their ssh closed, typed at the operator's bare shell.
PAUSED_LINE = "paused: tab not focused"
PAUSED_COMMAND = f"clear; echo '{PAUSED_LINE}'"
# The panes that connect only while their tab is focused (unless every tab is
# kept, `[fleet_deck] tabs = "all"`), and how each runs.
ON_FOCUS = ((SHELL, PLAIN), (STATUS, WATCH))
# With moveto's --attach the harness pane is one of them: its agent runs on
# in the account's own terminal server, so its line says that, not "paused",
# which would read as the agent stopped.
ATTACHED_FOCUS = ON_FOCUS + ((HARNESS, ATTACH),)
DETACHED_LINE = "detached: tab not focused; the agent keeps running"
DETACHED_COMMAND = f"clear; echo '{DETACHED_LINE}'"
# herdr names no focused tab: nobody is looking, and nothing is changed.
UNKNOWN = "<no focused tab>"
# How long a restore waits for the changes the restart caused to reach the
# stream (one STATE_POLL_MS plus a margin) before it trusts a fresh record.
RESTORE_SETTLE_S = 5
# The tab map is read again this often.
PANE_MAP_REFRESH_S = 10
# The account list is read again this often. It changes only when an account
# is placed, removed or bound, and each read (`moveto --list`) runs a sudo per
# account: read at the map's pace it was most of the controller's CPU.
ACCOUNT_LIST_REFRESH_S = 60
# Every pane's report is sent again after this long even when nothing
# changed, so a herdr server restarted with the same pane ids (which
# forgets every report) is put right.
RESEND_AFTER_S = 600
# Claude Code's own error when a model's safeguards refuse a turn: the
# session then waits for a person while its state record says idle, so
# nothing else in the fleet sees it (the owner, 2026-10-18; j27). Both
# words, in the screen's last turn, so a turn that only mentions one, or a
# conversation further up that quotes them, is not taken for it.
SAFEGUARD_MARKS = ("API Error", "safeguards flagged")
# How long the error stays the last turn of an idle session before the deck
# says it: a person may be answering it already.
SAFEGUARD_SETTLE_S = 60
# The screen is read at most this often per idle pane: a subprocess per pane
# every POLL_S would cost more than a minute's settle needs.
SAFEGUARD_LOOK_S = 15
# The word in the agent row, beside herdr's blocked (red, and its sound).
SAFEGUARD_LABEL = "safeguard stop"
# Who is told of each stop (j27's REQUEST): an INFO naming the agent and
# the time, never the refused text, which stays on the agent's screen. The
# role, not a login: whoever holds it hears, and the deck's own login (the
# operator's, which may hold the role too) is never the addressee.
SAFEGUARD_TELL_ROLE = "fabric-coordinator"


def hang_up_group(group: int) -> bool:
    """SIGHUP to a pane's foreground group, as closing the pane would."""
    # killpg(0) is the caller's own group, the deck itself, and 1 is init's;
    # neither is ever a pane's foreground group.
    if group <= 1:
        return False
    try:
        os.killpg(group, signal.SIGHUP)
    except (ProcessLookupError, PermissionError):
        return False
    return True


@dataclass
class Deck:
    """Restores the account tabs and follows their harness panes. herdr, the
    account list, the stream's records, /proc, the record of what was shown,
    the clock and the log are injected."""

    herdr: "Herdr"
    accounts: Callable[[], list[Account]]
    # Written by the stream's thread, one whole record per assignment.
    records: "StreamRecords"
    modes: frozenset[str]
    cwd: str
    catalog: dict | None
    parents: Callable[[], dict[int, int]]
    argv: Callable[[int], list[str]]
    ssh_endpoints: Callable[[int], frozenset[Endpoint] | None]
    load: Callable[[], dict[str, Before] | None]
    save: Callable[[dict[str, Before]], None]
    server: Callable[[], tuple[int, int] | None]
    log: Callable[[str], None]
    utc: Callable[[], datetime.datetime] = field(
        default=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    tracks: dict[str, Track] = field(default_factory=dict)
    harness_pane: dict[str, str] = field(default_factory=dict)
    # login -> its tab as the deck took it (restore) or found it at the last
    # map read of any kind (_tabs), its panes and duplicates as they were then:
    # a move is told from it (_follow_moved).
    followed_tab: dict[str, AccountTab] = field(default_factory=dict)
    # Logins carried by more than one tab at the last map read.
    shared: set[str] = field(default_factory=set)
    # login -> when its harness pane began waiting for the restore decision
    pending: dict[str, float] = field(default_factory=dict)
    # Accounts whose live = 0 dates from before their restore decision: no fall
    # is noted for them until a session has been seen up again.
    unsettled: set[str] = field(default_factory=set)
    # Accounts whose restore failed part-way, or that wait for a role to be
    # bound, restored again at the next map read.
    retry: set[str] = field(default_factory=set)
    # Accounts that waited for a role through the host's first setup: seeded
    # as on first setup once bound, whatever tabs the others have since.
    seed_on_bind: set[str] = field(default_factory=set)
    # (login, pane, mode) -> since when a shell, status or agent pane waits to
    # be bare; the agent pane's mode is VIEW
    waiting: dict[tuple[str, str, str], float] = field(default_factory=dict)
    # login -> (what the panel shows, when it was sent)
    sent: dict[str, tuple[Shown, float]] = field(default_factory=dict)
    # login -> when its harness pane was last seen without a running harness
    # (wall clock); while it is set, a record posted before it counts as an
    # earlier session's. A fresh record newer than record_at_cutoff ends it.
    # None for a pane running since the deck started, where any record counts
    not_running_at: dict[str, datetime.datetime] = field(default_factory=dict)
    # login -> the record current when not_running_at was last stamped; a
    # record is newer than it by its ts, since ctl re-sends a row unchanged
    # but for its state when it marks it unknown
    record_at_cutoff: dict[str, StateRecord | None] = field(default_factory=dict)
    # login -> its tab's agent pane, looked at for an ended view at each map read
    agent_pane: dict[str, str] = field(default_factory=dict)
    # Agent panes whose screen was seen running at a map read: only such a
    # screen, once gone, is started again, so a view that fails at its start
    # is not typed again every map read.
    view_seen: set[str] = field(default_factory=set)
    # Tabs whose harness this run of restores has shown alone: a restore
    # retried for an account does not take the person back to its harness.
    harness_shown: set[str] = field(default_factory=set)
    befores: dict[str, Before] = field(default_factory=dict)
    loaded: bool = False
    instance: tuple[int, int] | None = None
    placed: set[str] = field(default_factory=set)
    # Accounts of another host whose tab shows their agent screen only:
    # moveto could not enter them when it was made.
    view_only: set[str] = field(default_factory=set)
    unarmed: set[str] = field(default_factory=set)
    said: set[str] = field(default_factory=set)
    mapped_at: float | None = None
    # The account list last read, and when: a map read between two list reads
    # uses it.
    account_list: list[Account] | None = None
    listed_at: float | None = None
    # The look whose list read failed: it is not read again in that look.
    list_failed_at: float | None = None
    lost: bool = False
    fleet_tab: bool = True
    # Whether `fleet-deck start --auto` is running (it holds boot.lock for its
    # life). While it is, a restore never resumes: a session that ran before is
    # left at --wait for the boot to activate in its tier and pace
    # (fleet-deck/boot.py), whatever restarts meanwhile. Without a boot,
    # restores resume as ever.
    booting: Callable[[], bool] = lambda: False
    # The fleet tab whose pane had not started its program when last looked
    # at: looked at again at a map read while it is still there as `fleet`.
    fleet_unsettled: str | None = None
    # view_lock's directory (None: the uid's own) and the pause between looks
    # while a started agent screen comes up: a test's, not the host's.
    lock_dir: str | None = None
    sleep: Callable[[float], None] = time.sleep
    # login -> when its idle session was first seen on the safeguard error
    # (monotonic, wall clock); dropped once the screen or the state moves on,
    # so the next stop is a new one, said and reported again.
    safeguard_since: dict[str, tuple[float, datetime.datetime]] = field(default_factory=dict)
    # login -> (when its screen was last read, whether it held the error)
    safeguard_look: dict[str, tuple[float, bool]] = field(default_factory=dict)
    # Logins whose current stop has been said and reported.
    safeguard_said: set[str] = field(default_factory=set)
    # Reports a stop: the login and since when (wall clock). main() wires
    # tell_safeguard_stop; a test records the calls.
    tell_safeguard: Callable[[str, datetime.datetime], None] = lambda login, since: None
    # The account whose tab herdr last said is focused; None for any other
    # tab (the fleet tab, an operator's own), and before the first read.
    focused_login: str | None = None
    # Whether focus has been read once: the first read pauses every other tab.
    focus_read: bool = False
    # The account tabs as the last map read found them.
    tabs: dict[str, AccountTab] | None = None
    # pane -> login: shell and status panes hung up for a lost focus, waiting
    # for the operator's shell to come back to type the paused line there.
    pausing: dict[str, str] = field(default_factory=dict)
    # Panes hung up for a lost focus whose tab was focused again before
    # their moveto ended: queued, and that moveto is no person's start.
    ending: set[str] = field(default_factory=set)
    # Panes a lost focus queued again: re-armed after a line kill, since a
    # person back on the tab may already be typing at that prompt.
    resumed: set[str] = field(default_factory=set)
    # Accounts whose pause did not complete (herdr did not answer, or the
    # hang-up was refused): tried again at every look while unfocused.
    to_pause: set[str] = field(default_factory=set)
    # The focused tab last found to be none of the accounts' (the fleet
    # tab, an operator's own): the map is not read again for it.
    foreign_tab: str | None = None
    # Ends a pane's moveto as closing the pane would; a test's records it.
    hang_up: Callable[[int], bool] = lambda group: hang_up_group(group)
    # login -> when the deck last started its harness pane's --attach
    attached_at: dict[str, float] = field(default_factory=dict)
    # pane -> when the deck last typed a moveto at its shell: a pane still
    # bare this soon after may yet start it, so a lost focus waits to see.
    typed_at: dict[str, float] = field(default_factory=dict)
    # login -> the deck's attaches in a row that ended within QUICK_EXIT_S
    attach_quick: dict[str, int] = field(default_factory=dict)
    # Accounts whose attach the deck stopped starting after those, until
    # their tab is focused again.
    attach_halted: set[str] = field(default_factory=set)
    # `[fleet_deck] tabs` (deck_tabs): read again at every map read, so a
    # person switches it on a running deck. main() wires the config file.
    tabs_setting: Callable[[], tuple[str, str | None]] = lambda: (TABS_FOCUS, None)
    # Whether every account tab is kept connected ("all"), as the last read
    # found the setting; False is j167's focus rule.
    every_tab: bool = False

    @property
    def attach(self) -> bool:
        """Whether the harness runs in each account's own terminal server
        and the harness pane only attaches to it: moveto has --attach once
        agent-fabric's unit and enter-ssh word are there (j167 part 2).
        Before that the deck runs as it did, the harness in the pane."""
        return ATTACH in self.modes

    def _boot_holds(self, login: str) -> bool:
        """Whether a running boot may type into this account's harness pane:
        it attaches every account it activates, the focused tab's too, each
        after its own look at the shell, so the controller types nothing
        there meanwhile. The boot never activates an account whose fresh
        record shows a session up (fleet_deck.DeckFleet.waiting), so that
        one stays the controller's: its focused tab attaches as ever. The
        two read the stream at different times, so this divides the work
        and harness_lock, not this, keeps them from typing into one pane."""
        if not self.booting():
            return False
        live = self.live(login)
        return not (live is not None and live.fresh and live.count >= 1)

    def _on_focus(self) -> tuple[tuple[str, str], ...]:
        return ATTACHED_FOCUS if self.attach else ON_FOCUS

    # ------------------------------------------------------------ restore

    def restore(self, now: float, only: set[str] | None = None) -> None:
        """Every placed account gets its tab and panes. A harness pane with
        moveto running is classified and never re-armed; one at the
        operator's bare shell, or just created, waits for the restore
        decision."""
        try:
            self._restore(now, only)
        except Exception as error:  # herdr failing while it comes back must not end the deck
            self._say("restore-failed", f"cannot restore yet: {printable(str(error))}; trying again")
            self.lost = True
            return
        if not self.lost:
            # Said once per loss: a later loss and restore are said again.
            self.said -= {"restoring", "restore-failed"}

    def _restore(self, now: float, only: set[str] | None = None) -> None:
        if not self.loaded:
            self._load()
        # A whole restore reads the list afresh; a retry of some accounts runs
        # at map reads (an unbound account is retried at every one) and takes
        # the list as a map read does.
        accounts = self._listed(now, whole=only is None)
        if accounts is None and only is not None:
            # The account list failed, not herdr: the accounts stay in retry.
            return
        tabs = self._tabs({a.login for a in accounts}) if accounts is not None else None
        if tabs is None:
            self.lost = True
            return
        self.placed = {a.login for a in accounts}
        workspace_labels = {w.get("label") for w in self.herdr.workspaces()}
        first_setup = not tabs
        spare: list[str] = []
        try:
            for account in accounts:
                if only is not None and account.login not in only:
                    continue
                try:
                    if self._restore_account(account, tabs.get(account.login), workspace_labels,
                                             first_setup, spare, now):
                        self.retry.discard(account.login)
                    else:
                        self.retry.add(account.login)
                except Exception as error:  # one account's failure must not stop the others
                    self.log(f"{account.login}: cannot restore its tab yet: {printable(str(error))}")
                    # Nothing of a half-done restore is followed: the account
                    # is restored whole at the retry, its decision taken then.
                    self._forget(account.login)
                    self.retry.add(account.login)
        finally:
            for tab_id in spare:
                try:
                    self.herdr.call("tab", "close", tab_id)
                except Exception as error:
                    self.log(f"cannot close the spare tab {tab_id}: {printable(str(error))}")
        if only is None and self.fleet_tab:
            self._restore_fleet_tab()
        # A restore stands for a map read: the setting is read with it, so
        # a deck started on "all" pauses no tab at its first look.
        self._read_tabs()
        self.mapped_at = now

    def _restore_fleet_tab(self, recheck: str | None = None) -> None:
        """The fleet board as a tab of its own, labelled `fleet`, in the first
        workspace, made only when no tab has that label: like an account's
        pane, one a person closes stays closed until the next restore. The
        board is opened unfocused, so it reads once and waits for a look.
        `recheck` is the tab left unsettled at the last look: at a map read
        only that tab is looked at again, and only while it is still there
        as `fleet`. Every herdr call is in here, under the handler, so a
        herdr failure is said and never ends the deck."""
        try:
            workspaces = self.herdr.workspaces()
            listings = [(w, self.herdr.call("tab", "list", "--workspace", w["workspace_id"])) for w in workspaces]
            if recheck is not None and not any(
                    tab.get("tab_id") == recheck and tab.get("label") == FLEET_TAB
                    for _, listing in listings for tab in listing.get("tabs", [])):
                # The unsettled tab was closed or renamed by a person since:
                # theirs until the next restore, and nothing is opened.
                self.fleet_unsettled = None
                return
            for workspace, listing in listings:
                for tab in listing.get("tabs", []):
                    if tab.get("label") != FLEET_TAB:
                        continue
                    if recheck is not None and tab.get("tab_id") != recheck:
                        continue
                    held = self._fleet_tab_holds(tab["tab_id"])
                    self.fleet_unsettled = tab["tab_id"] if held == "unsettled" else None
                    if held == "remnant":
                        # herdr restores a tab by its label but not a plugin
                        # pane's program: the board's tab comes back as the
                        # operator's bare shell. That tab is the deck's own.
                        self.herdr.call("tab", "close", tab["tab_id"])
                        self.log(f"the {FLEET_TAB} tab held only a shell after herdr came back; reopening the board")
                        break
                    if held == "other":
                        self._say("fleet-tab-other", f"the {FLEET_TAB} tab runs something else; left alone")
                    # unsettled: looked at again at the next map read.
                    return
                else:
                    continue
                break
            if not workspaces:
                return
            made = self.herdr.call("plugin", "pane", "open", "--plugin", FLEET_PLUGIN,
                                   "--entrypoint", FLEET_ENTRYPOINT,
                                   "--workspace", workspaces[0]["workspace_id"], "--no-focus")
            self.herdr.call("tab", "rename", made["plugin_pane"]["pane"]["tab_id"], FLEET_TAB)
            self.log(f"opened the {FLEET_TAB} tab")
        except Exception as error:  # the board is a view: no account's tab waits on it
            self._say("fleet-tab", f"no {FLEET_TAB} tab: {printable(str(error))} "
                      f"(is {FLEET_PLUGIN} linked? {BIN} plugin link <checkout>/fleet-deck)")

    def _restore_account(self, account, tab, workspace_labels, first_setup, spare, now) -> bool:
        """False when the account is to be restored at a later map read."""
        login = account.login
        if not SAFE_LOGIN.match(login):
            self._say(login, f"{login!r}: not a plain login; its tab is left alone")
            return True
        if account.host is not None:
            if tab is not None and tab.view_only and account.enterable:
                # moveto enters it now: its agent-screen-only tab makes way
                # for a whole one, made below.
                self._drop_agent_pane(login)
                self.view_only.discard(login)
                self.herdr.call("tab", "close", tab.tab_id)
                self.log(f"{login} on {account.host}: moveto enters it now; its tab is made whole")
                tab = None
            elif not account.enterable and (tab is None or tab.view_only or tab.adopt is not None):
                return self._restore_view_only(account, tab, spare, now)
        elif tab is not None and not tab.undetermined:
            tab = self._to_role_workspace(account, tab, workspace_labels)
        if tab is None and account.role == UNBOUND and account.host is None:
            if first_setup:
                self.seed_on_bind.add(login)
            # Its role's group is known as soon as the role is bound, so the
            # tab waits and is made there once, rather than in New and moved
            # later: a FleetDeck from before tab move cannot move it at all.
            self._say(f"unbound:{login}", f"{login}: no role bound yet; its tab is made in its "
                      f"role's workspace once one is (fabric-role bind, as {login})")
            return False
        if tab is None:
            if account.host is not None:
                # Another host's account: its workspace is its host's, which
                # names where it runs; its role may not be known here.
                label = account.host
            else:
                seeded = seed_workspace(account.role, self.catalog)
                first = first_setup or login in self.seed_on_bind
                label = seeded if first or seeded in workspace_labels else NEW_WORKSPACE
            tab = self._new_tab(login, ensure_workspace(self.herdr, label, self.cwd, spare))
            self.seed_on_bind.discard(login)
        if tab.undetermined:
            self._say(login, f"{login}: its tab was split by hand and has no harness pane; left alone")
            return True
        panes = dict(tab.panes)
        if tab.adopt is not None:
            self.herdr.call("pane", "rename", tab.adopt, HARNESS)
            panes[HARNESS] = tab.adopt
        harness = panes[HARNESS]
        if SHELL not in panes:
            panes[SHELL] = self._split(harness, "right", HARNESS_RATIO, SHELL)
        if STATUS not in panes:
            panes[STATUS] = self._split(panes[SHELL], "down", 0.5, STATUS)
        extra = tab.extra
        if AGENT in panes and any(is_overlay_view(p.get("argv") or []) for p in
                                  self.herdr.process_info(panes[AGENT]).get("foreground_processes") or []):
            # The overlay of a FleetDeck from before the agent pane, which its
            # manifest titled "agent": given the overlay's title, and the tab
            # its own agent pane.
            self.herdr.call("pane", "rename", panes.pop(AGENT), OVERLAY_TITLE)
            extra += 1
        if AGENT not in panes:
            # A tab from before the agent pane gets one too.
            panes[AGENT] = self._split(panes[STATUS], "down", 0.5, AGENT)
        self.agent_pane[login] = panes[AGENT]
        if extra == 0:
            self._show_harness(login, tab.tab_id, harness)
        # Everything the restore owes this account is recorded before the
        # first observation, so a herdr call failing below leaves it waiting
        # for its decision, never followed half-restored. The harness waits
        # for the decision at its prompt, the shell, status and agent panes to
        # be started at theirs; decide_pending drops whichever turns out to run
        # this account's moveto already.
        self.harness_pane[login] = harness
        self.followed_tab[login] = dataclasses.replace(tab, panes=dict(panes), adopt=None)
        self.tracks[login] = Track(State.IDLE)
        roles = ((SHELL, PLAIN), (STATUS, WATCH), (AGENT, VIEW))
        if self.attach:
            # No restore decision: whether the agent resumes is its unit's
            # (agent-fabric), and the pane attaches once its tab is focused.
            roles += ((HARNESS, ATTACH),)
        else:
            self.pending[login] = now
            self.unsettled.add(login)
        for role, mode in roles:
            self.waiting[(login, panes[role], mode)] = now
        seen = self.observe(login, harness)
        if seen.moveto is True:
            # The account's moveto holds the pane: classified, never re-armed.
            self.pending.pop(login, None)
            self.unsettled.discard(login)
            if self.attach and seen.mode == ATTACH:
                self.tracks[login] = attached(self.live(login))
            else:
                self.tracks[login] = classify(seen, self.live(login)) or Track(State.IDLE)
        return True

    def _new_tab(self, login: str, workspace: str) -> AccountTab:
        made = self.herdr.call("tab", "create", "--workspace", workspace, "--cwd", self.cwd,
                               "--label", login, "--no-focus")
        return AccountTab(login, made["tab"]["tab_id"], workspace, {}, adopt=made["root_pane"]["pane_id"])

    def _restore_view_only(self, account, tab, spare, now) -> bool:
        """An account of another host that moveto cannot enter yet: a tab in
        its host's workspace with one pane, its agent screen, and no shell
        to type into. Made whole once moveto enters it (_refresh)."""
        login = account.login
        if tab is None:
            tab = self._new_tab(login, ensure_workspace(self.herdr, account.host, self.cwd, spare))
        if tab.adopt is not None:
            self.herdr.call("pane", "rename", tab.adopt, AGENT)
            pane = tab.adopt
        else:
            pane = tab.panes[AGENT]
        self.agent_pane[login] = pane
        self.view_only.add(login)
        self.waiting.setdefault((login, pane, VIEW), now)
        self._say(f"{login}:view-only", f"{login} on {account.host}: moveto cannot enter it yet; "
                  "its tab shows its agent screen only")
        return True

    def _to_role_workspace(self, account, tab: AccountTab, workspace_labels) -> AccountTab:
        """A tab in New whose role's workspace exists is moved there, its
        panes running (FleetDeck's tab move): the account appeared before
        its role was bound, or before this deck waited for one. Only at a
        restore, before its panes are followed: a moved tab's panes get new
        public ids. A tab a person put anywhere else is theirs."""
        seeded = seed_workspace(account.role, self.catalog)
        if seeded == NEW_WORKSPACE or seeded not in workspace_labels:
            return tab
        ids: dict[str, str] = {}
        for workspace in self.herdr.workspaces():
            # The first of a label, as ensure_workspace and account_tabs take it.
            ids.setdefault(workspace.get("label"), workspace["workspace_id"])
        if ids.get(NEW_WORKSPACE) != tab.workspace_id or seeded not in ids:
            return tab
        login = account.login
        try:
            self.herdr.call("tab", "move", tab.tab_id, "--workspace", ids[seeded])
        except Exception as error:  # a FleetDeck without tab move: the tab stays, said once
            self._say(f"move:{login}", f"{login}: its tab stays in {NEW_WORKSPACE}: "
                      f"{printable(str(error))}")
            return tab
        self.log(f"{login}: moved its tab from {NEW_WORKSPACE} to {seeded}")
        moved = self.herdr.account_tabs({login}).get(login)
        if moved is None:
            raise DeckError(f"{login}: its tab was not found after the move")
        return moved

    def _fleet_tab_holds(self, tab_id: str) -> str:
        """`board` when the board's view runs in the tab; `remnant` when its
        one pane is a bare shell in the board's own directory (where herdr
        restores the pane, the plugin's root); `unsettled` while a pane's
        program has not started; else `other`: a person's, never closed."""
        panes = [p for p in self.herdr.call("pane", "list").get("panes", []) if p.get("tab_id") == tab_id]
        infos = [self.herdr.process_info(p["pane_id"]) for p in panes]
        if any(is_board(p.get("argv") or []) for info in infos for p in info.get("foreground_processes", [])):
            return "board"
        if any(info.get("shell_pid") is None or not info.get("foreground_processes") for info in infos):
            return "unsettled"
        if len(infos) == 1 and at_bare_shell(infos[0]) and same_dir(panes[0].get("cwd"), BOARD_DIR):
            return "remnant"
        return "other"

    def _show_harness(self, login: str, tab_id: str, harness: str) -> None:
        """The harness as the tab's one shown pane: zoomed, the pane the tab's
        second row (ui.pane_tabs) marks. --in-tab: a restore runs over every
        tab, and a plain zoom would take the person to each in turn. Once a
        tab per run of restores: a retried restore leaves the person on the
        pane they picked."""
        if tab_id in self.harness_shown:
            return
        try:
            self.herdr.call("pane", "zoom", harness, "--on", "--in-tab")
        except Exception as error:  # e.g. a FleetDeck without pane.zoom_in_tab: every pane shows
            reason = printable(str(error))
            self._say(f"zoom:{login}:{reason}", f"{login}: its harness could not be shown alone "
                      f"(the tab shows every pane): {reason}")
            return
        self.harness_shown.add(tab_id)

    def _split(self, pane: str, direction: str, ratio: float, label: str) -> str:
        made = self.herdr.call("pane", "split", pane, "--direction", direction,
                               "--ratio", str(ratio), "--cwd", self.cwd, "--no-focus")
        new = made["pane"]["pane_id"]
        self.herdr.call("pane", "rename", new, label)
        return new

    def decide_pending(self, now: float) -> None:
        for key, since in list(self.waiting.items()):
            login, pane, mode = key
            if mode != VIEW and not self.every_tab and login != self.focused_login:
                continue    # connects once its tab is focused (_follow_focus)
            if mode == ATTACH and self._boot_holds(login):
                continue
            try:
                if mode == VIEW:
                    self._start_view(key, since, now)
                    continue
                seen = self.observe(login, pane)
                if seen.moveto is False:
                    # Dropped once typed: a run that fails stays waiting, and
                    # its retry looks at the pane again first.
                    self.ending.discard(pane)

                    def arm(pane=pane, login=login, mode=mode):
                        if pane in self.resumed:
                            # Whatever a person typed there since is dropped, not run.
                            self.herdr.call("pane", "send-keys", pane, "ctrl+u")
                            self.resumed.discard(pane)
                        self._arm(login, pane, mode)
                    if mode != ATTACH:
                        arm()
                    elif not typed_at_bare_shell(lambda: self.herdr.process_info(pane), arm,
                                                 self.sleep, wait=True, directory=self.lock_dir):
                        continue   # the boot typed there first: seen at the next look
                    del self.waiting[key]
                    self.typed_at[pane] = now
                    if mode == ATTACH:
                        self.attached_at[login] = now
                elif seen.moveto is True:
                    if pane in self.ending:
                        continue   # the one a lost focus hung up, still ending
                    del self.waiting[key]  # a person started it meanwhile
                elif now - since >= RESTORE_WAIT_S:
                    self._say(f"{pane}:busy", f"{login}: pane {pane} is still busy; "
                              "its moveto is started when it reaches its prompt")
            except Exception as error:  # kept waiting; the map is read again first
                self.log(f"{login}: {printable(str(error))}")
                self.mapped_at = None
                return
        for login, since in list(self.pending.items()):
            waited = now - since
            live = self.live(login)
            fresh = live is not None and live.fresh
            if waited < RESTORE_SETTLE_S or (not fresh and waited < RESTORE_WAIT_S):
                continue
            pane = self.harness_pane.get(login)
            try:
                seen = self.observe(login, pane) if pane is not None else Seen(present=False)
                if seen.moveto is True:
                    # A person started this account's moveto meanwhile: followed, not armed.
                    del self.pending[login]
                    self.tracks[login] = classify(seen, live) or Track(State.IDLE)
                    continue
                if seen.moveto is not False:
                    if waited >= RESTORE_WAIT_S:
                        self._say(f"{pane}:busy", f"{login}: its harness pane is still busy; "
                                  "the restore decision is taken when it reaches its prompt")
                    continue
                track, arm = restore(before_live(self.befores.get(login), live), live, now)
                if arm.mode == RESUME and self.booting():
                    track, arm = Track(State.IDLE, armed_at=now, armed_mode=WAIT), Arm(WAIT)
                self._arm(login, pane, arm.mode)
            except Exception as error:  # kept pending; the map is read again first
                self.log(f"{login}: {printable(str(error))}")
                self.mapped_at = None
                return
            del self.pending[login]
            if login not in self.unarmed:
                self.tracks[login] = track

    # ------------------------------------------------------------- follow

    def follow(self, now: float) -> None:
        """One look at every followed harness pane."""
        server = self.server()
        if server is None:
            self._lose("herdr's server does not answer; waiting for it")
            return
        if self.instance is not None and server != self.instance:
            # Another server answers: the panes the deck knew are gone with the
            # old one, even though no request failed.
            self._lose("herdr's server was restarted")
        self.instance = server
        # While herdr's server is lost, only the map is read, until it answers.
        if self.lost or self.mapped_at is None or now - self.mapped_at >= PANE_MAP_REFRESH_S:
            self._read_tabs()
            if not self._refresh(now):
                return
            if self.retry:
                self.restore(now, only=set(self.retry))
            self._restart_ended_views(now)
            if self.every_tab:
                self._requeue_ended(now)
        self._follow_focus(now)
        self.decide_pending(now)
        self._note_befores(server)
        parents = self.parents()
        for login, pane in list(self.harness_pane.items()):
            if login in self.pending:
                continue
            try:
                seen = self.observe(login, pane, parents)
                live = self.live(login)
                if self.attach and (seen.moveto is not True or seen.mode == ATTACH):
                    # A pane still holding a harness of its own (entered
                    # before the unit) is followed as ever until it ends.
                    self._follow_attached(login, pane, seen, live, now)
                    continue
                track, arm = step(self.tracks.get(login, Track(State.IDLE)), seen, live, now)
                self.tracks[login] = track
                if track.state is not State.RUNNING:
                    self.not_running_at[login] = self.utc()
                    self.record_at_cutoff[login] = self.records.get(login)
                elif live is not None and live.fresh and posted_after(self.records.get(login),
                                                                     self.record_at_cutoff.get(login)):
                    # A fresh record that arrived since the look that missed
                    # the harness is the running harness's, and every later
                    # one too: the cutoff, stamped after that look, could
                    # otherwise reject its first record once it goes stale.
                    # The record already current then may be the earlier
                    # session's, and keeps the cutoff. That costs the red of
                    # a harness whose first, blocked record a look read while
                    # missing the harness, should no newer record follow
                    # before it goes stale: chosen over painting a session
                    # red with another's block (PR 40, judged P3).
                    self.not_running_at.pop(login, None)
                if arm is not None:
                    self._arm(login, pane, arm.mode)
                elif track.halted:
                    self._say(f"{login}:halted", f"{login}: moveto ended at once twice in a row and is "
                              "not started again; start it in the pane, or restart the deck, to try again. "
                              "The pane's last lines say why")
                else:
                    # Lifted: a later halt is said again.
                    self.said.discard(f"{login}:halted")
                # An unarmed harness pane holds no agent, and one whose foreground
                # is something other than this account's moveto (an editor, a
                # command the operator ran) is not the deck's to name: herdr's
                # own word for both, never "dormant" with Enter going elsewhere.
                unknown = login in self.unarmed or (seen.present and seen.moveto is None)
                shown = Shown("unknown", "unknown") if unknown else display(self.tracks[login], live,
                                  blocked_since(self.records.listed.get(login), self.not_running_at.get(login)))
                self._show(login, pane, self._safeguard(login, pane, shown, now), now)
            except Exception as error:  # one account's failure must not stop the others
                self.log(f"{login}: {printable(str(error))}")
                self.mapped_at = None

    def _follow_attached(self, login: str, pane: str, seen: Seen, live: Live | None,
                         now: float) -> None:
        """A harness pane that attaches to the account's own terminal
        server: what it shows is the stream's, focused or not, and an
        attach that ended in the focused tab (a dropped ssh, a person's
        detach) is started again."""
        self.tracks[login] = track = attached(live)
        # Every session on the account is the unit's harness: none is an
        # earlier one's to keep out (not_running_at), as in a pane of its own.
        self.not_running_at.pop(login, None)
        if seen.moveto is False:
            self._attach_ended(login, pane, now)
        shown = display(track, live, blocked_since(self.records.listed.get(login), None))
        self._show(login, pane, self._safeguard(login, pane, shown, now), now)

    def _attach_ended(self, login: str, pane: str, now: float) -> None:
        key = (login, pane, ATTACH)
        # Queued (a lost focus's detach queues it too), it is started once
        # its tab is focused, or at once with every tab kept (decide_pending).
        if key in self.waiting:
            return
        at = self.attached_at.get(login)
        if login in self.attach_halted or (at is not None and now - at < ENTRY_GRACE_S):
            return
        quick = at is not None and now - at < QUICK_EXIT_S
        ends = self.attach_quick.get(login, 0) + 1 if quick else 0
        self.attach_quick[login] = ends
        if ends >= QUICK_ENDS_TO_HALT:
            # Typing the same failing attach every few seconds helps nobody:
            # the pane's last lines say why (no unit, sshd refused).
            self.attach_halted.add(login)
            self._say(f"{login}:attach-halted", f"{login}: its attach ended at once twice in a row "
                      "and is not started again until its tab is focused again; the pane's last "
                      "lines say why")
            return
        self.attached_at.pop(login, None)
        self.waiting[key] = now

    def _follow_focus(self, now: float) -> None:
        """An account tab's shell and status panes hold their ssh only while
        the tab is focused: decide_pending starts the focused tab's at their
        prompt and leaves every other tab's queued; a tab that loses focus
        has them hung up, queued again, and showing PAUSED_LINE. Acts on a change of focus only, and on the
        first read, which pauses every tab but the focused one. With every
        tab kept (`[fleet_deck] tabs = "all"`) a lost focus pauses nothing,
        and focus only lifts a halted attach."""
        try:
            focused = self._focused_tab()
        except Exception as error:  # nothing changes until herdr answers
            self.log(f"cannot read which tab is focused: {printable(str(error))}")
            return
        if focused is UNKNOWN:
            return    # no workspace focused (no client attached): as it was
        tabs = self.tabs or {}
        if (focused is not None and focused != self.foreign_tab
                and all(t.tab_id != focused for t in tabs.values())):
            # A tab made since the last map read (a restore's), or none of
            # the deck's: read the map again to tell which, once per tab.
            tabs = self._tabs(set(self.harness_pane) | self.placed, quiet=True) or tabs
        login = next((t.login for t in tabs.values() if t.tab_id == focused), None)
        self.foreign_tab = focused if login is None else None
        # Focus acts only on tabs the deck follows: a tab it forgot (its
        # harness closed, its restore failed) or split by hand is the
        # operator's until the next restore.
        tabs = {other: tab for other, tab in tabs.items()
                if other in self.harness_pane and not tab.undetermined}
        if not self.focus_read or login != self.focused_login:
            before, self.focused_login = self.focused_login, login
            for other, tab in tabs.items():
                if other == login:
                    self.to_pause.discard(other)
                    # Its panes are queued already (by its restore, or by
                    # the pause that closed them); a paused line not yet
                    # typed is not wanted any more, though the moveto it
                    # waits on is ending.
                    # A halted attach is tried again: the person is back.
                    self.attach_halted.discard(other)
                    self.attach_quick.pop(other, None)
                    self.said.discard(f"{other}:attach-halted")
                    for role, _ in self._on_focus():
                        pane = tab.panes.get(role)
                        if pane is not None and self.pausing.pop(pane, None) is not None:
                            self.ending.add(pane)
                elif not self.every_tab and (not self.focus_read or other == before):
                    self.to_pause.add(other)
            self.focus_read = True
        for other in sorted(self.to_pause):
            tab = tabs.get(other)
            if tab is None or other == self.focused_login:
                self.to_pause.discard(other)
            elif self._pause(other, tab, now):
                self.to_pause.discard(other)
        self._type_paused()

    def _read_tabs(self) -> None:
        """Take `[fleet_deck] tabs` as it is now. To "all": every paused
        pane is as a tab focused again, queued to connect at this look's
        decide_pending, its paused line not typed. Back to "focus": the
        next look is a first read, pausing every tab but the focused one."""
        value, wrong = self.tabs_setting()
        if wrong is not None:
            self._say("tabs-setting", f"{wrong}; only the focused tab is kept connected")
        else:
            self.said.discard("tabs-setting")
        every = value == TABS_ALL
        if every == self.every_tab:
            return
        self.every_tab = every
        if every:
            self.to_pause.clear()
            # A pane in pausing was hung up, or found bare: queued already.
            # One whose moveto is still ending is waited for, as a tab
            # focused again waits for it.
            self.ending.update(self.pausing)
            self.pausing.clear()
            self.log("tabs: every account tab kept connected ([fleet_deck] tabs = \"all\")")
        else:
            self.focus_read = False
            self.log("tabs: only the focused tab kept connected ([fleet_deck] tabs = \"focus\")")

    def _focused_tab(self) -> str:
        """The tab herdr's focused workspace shows: the one a person sees."""
        for workspace in self.herdr.workspaces():
            if workspace.get("focused") is True:
                return workspace.get("active_tab_id") or UNKNOWN
        return UNKNOWN

    def _pause(self, login: str, tab: AccountTab, now: float) -> bool:
        """Hang up the tab's shell and status panes' moveto; whether every
        pane is settled (False: tried again at the next look)."""
        done = True
        for role, mode in self._on_focus():
            pane = tab.panes.get(role)
            if pane is None or pane in self.pausing:
                continue
            try:
                info = self.herdr.process_info(pane)
            except Exception as error:  # tried again at the next look
                self.log(f"{login}: {printable(str(error))}")
                done = False
                continue
            shell, group = info.get("shell_pid"), info.get("foreground_process_group_id")
            if shell is None or group is None:
                done = False
                continue
            if shell == group:
                if now - self.typed_at.get(pane, -ENTRY_GRACE_S) < ENTRY_GRACE_S:
                    # The moveto typed there may not have started yet: a line
                    # typed now would be read by it, and it would stay
                    # connected. Looked at again, and hung up once it runs.
                    done = False
                    continue
                self._paused(login, pane, mode, now)
                continue
            foreground = [(p["pid"], p.get("argv") or []) for p in info.get("foreground_processes", [])
                          if isinstance(p.get("pid"), int)]
            found = moveto_in(foreground, login)
            if found is None or found.mode in HARNESS_MODES:
                # The operator's own program: not the deck's to end, nor to
                # start a moveto in once it ends. A moveto with a harness of
                # its own (one entered before the account's unit) is the
                # agent itself, which a hang-up would end.
                continue
            if self.hang_up(group):
                self.ending.discard(pane)
                self._paused(login, pane, mode, now)
                self.log(f"{login}: closed {role} in {pane}: its tab is not focused")
            else:
                self._say(f"{pane}:hang-up", f"{login}: could not hang up {role} in {pane} "
                          f"(group {group}); tried again at the next look")
                done = False
        return done

    def _paused(self, login: str, pane: str, mode: str, now: float) -> None:
        """A pane the deck holds (a bare shell, or its moveto hung up): the
        paused line is typed once the shell is back, and the moveto started
        again when the tab is focused again."""
        self.pausing[pane] = login
        self.waiting.setdefault((login, pane, mode), now)
        self.resumed.add(pane)

    def _type_paused(self) -> None:
        """The paused line, in each hung-up pane once its shell is back."""
        for pane, login in list(self.pausing.items()):
            harness = pane == self.harness_pane.get(login)
            if harness and self._boot_holds(login):
                continue
            try:
                seen = self.observe(login, pane)
                if seen.moveto is False:
                    def line(pane=pane, harness=harness):
                        # A half-typed line at the prompt is dropped, never run
                        # with the paused line appended.
                        self.herdr.call("pane", "send-keys", pane, "ctrl+u")
                        self.herdr.call("pane", "run", pane, DETACHED_COMMAND if harness else PAUSED_COMMAND)
                    if not (harness and self.attach):
                        line()
                    elif not typed_at_bare_shell(lambda: self.herdr.process_info(pane), line,
                                                 self.sleep, wait=False, directory=self.lock_dir):
                        continue   # an attach is starting there: looked at again
                    del self.pausing[pane]
                elif seen.moveto is None and seen.present:
                    del self.pausing[pane]   # something else holds it now
            except Exception as error:  # tried again at the next look
                self.log(f"{login}: {printable(str(error))}")

    def _refresh(self, now: float) -> bool:
        """Read the tab map again. A harness pane that is gone (closed, or its
        shell ended) is followed again only after the next restore; one whose
        tab moved is followed on (_follow_moved). A herdr
        server that could not be reached and now answers again was
        restarted: that is a restore."""
        self.mapped_at = now
        accounts = self._listed(now)
        if accounts is None:
            # The account list failed, not herdr: the map read last stays.
            return not self.lost
        tabs = self._tabs({a.login for a in accounts}, quiet=self.lost)
        if tabs is None:
            self._lose("herdr's server does not answer; waiting for it")
            return False
        if self.lost:
            self.lost = False
            self._say("restoring", "herdr's server answers: restoring")
            for kept in (self.tracks, self.harness_pane, self.followed_tab, self.pending, self.waiting, self.sent,
                         self.agent_pane, self.view_seen, self.harness_shown, self.pausing, self.ending,
                         self.resumed, self.to_pause, self.typed_at):
                kept.clear()
            # The new server's panes: every tab but the focused one is paused
            # again at the first read.
            self.focus_read, self.focused_login, self.foreign_tab = False, None, None
            self.restore(now)
            return not self.lost
        newly = {a.login for a in accounts} - self.placed
        self.placed = {a.login for a in accounts}
        self.retry &= self.placed
        self.seed_on_bind &= self.placed
        self.view_only &= self.placed
        # One moveto enters now is restored whole at this read.
        self.retry |= self.view_only & {a.login for a in accounts if a.enterable}
        # An account placed while the deck runs gets its tab now; one whose
        # harness a person closed stays closed until the next restore.
        self.retry |= newly
        listed = {pane for tab in tabs.values() for pane in tab.panes.values()}
        for key in [k for k in self.waiting if k[1] not in listed]:
            del self.waiting[key]  # closed by a person: re-created only at a restore
        for pane in [p for p in self.pausing if p not in listed]:
            del self.pausing[pane]
        self.ending &= listed
        self.resumed &= listed
        self.typed_at = {pane: at for pane, at in self.typed_at.items() if pane in listed}
        for login in list(self.harness_pane):
            tab = tabs.get(login)
            if tab is None or tab.panes.get(HARNESS) != self.harness_pane[login]:
                self._forget(login)
        # The agent pane is checked as the harness is: one a person closed or
        # relabelled is the deck's no more, its screen never started there again.
        for login, pane in list(self.agent_pane.items()):
            tab = tabs.get(login)
            if tab is None or tab.panes.get(AGENT) != pane:
                self._drop_agent_pane(login)
        if self.fleet_tab and self.fleet_unsettled is not None:
            self._restore_fleet_tab(recheck=self.fleet_unsettled)
        return True

    def _follow_moved(self, login: str, new: AccountTab | None, shared: set[str]) -> None:
        """A followed tab moved to another workspace, by the deck or anyone
        else, is the same tab: its panes keep their labels and processes but
        get new ids (_to_role_workspace). Everything the deck holds on the old
        ids is carried to the new ones by role, so the harness is followed
        there as it was, with nothing restored, typed or shown again. It is
        the same tab only when the login was one tab's at the last read and at
        this one (`shared`): with a duplicate, which tab carries it is the
        operator's to sort out (account_tabs), and the deck forgets the account
        as before. A tab still where it was is taken as this read found it, so
        a pane a person closed since is not missed at its next move."""
        old = self.followed_tab.get(login)
        if old is None or old.panes.get(HARNESS) != self.harness_pane.get(login):
            return
        if new is not None and new.tab_id == old.tab_id:
            if new.panes.get(HARNESS) == old.panes[HARNESS]:
                self.followed_tab[login] = new
            return
        if (new is None or login in shared or new.undetermined
                or set(new.panes) != set(old.panes)):
            # Its tab is gone, not moved: no later read takes another tab for
            # it, and the next map read forgets the account (_refresh).
            del self.followed_tab[login]
            return
        ids = {old.panes[role]: new.panes[role] for role in old.panes}
        self.harness_pane[login] = ids[old.panes[HARNESS]]
        self.followed_tab[login] = new
        if login in self.agent_pane:
            self.agent_pane[login] = ids.get(self.agent_pane[login], self.agent_pane[login])
        self.waiting = {(who, ids.get(pane, pane), mode): at
                        for (who, pane, mode), at in self.waiting.items()}
        self.pausing = {ids.get(pane, pane): who for pane, who in self.pausing.items()}
        self.typed_at = {ids.get(pane, pane): at for pane, at in self.typed_at.items()}
        for marks in (self.view_seen, self.ending, self.resumed):
            moved = marks & ids.keys()
            marks -= moved
            marks |= {ids[pane] for pane in moved}
        if old.tab_id in self.harness_shown:
            self.harness_shown.add(new.tab_id)
        # The state is reported on the new pane at once, not after
        # RESEND_AFTER_S, whatever herdr kept on the pane across the move.
        self.sent.pop(login, None)
        self.log(f"{login}: its tab moved; following its harness in {self.harness_pane[login]}")

    def _forget(self, login: str) -> None:
        """The account's panes are followed no more, until a restore. A pane
        the deck reported into gives back the agent row, name and labels the
        deck set, so a pane that is still there (relabelled, or its account
        gone from the account list) does not keep them. Whether its session was
        running (`befores`, `unsettled`) is kept."""
        pane = self.harness_pane.get(login)
        if pane is not None and login in self.sent:
            for command in release_commands(pane):
                try:
                    self.herdr.call(*command)
                except Exception:  # a pane that is gone has nothing to give back
                    break
        # Focus's marks on its panes go too: a later restore starts them afresh.
        tab = (self.tabs or {}).get(login)
        for pane in (tab.panes.values() if tab is not None else ()):
            self.ending.discard(pane)
            self.resumed.discard(pane)
        self.harness_pane.pop(login, None)
        self.followed_tab.pop(login, None)
        self.attached_at.pop(login, None)
        self.attach_quick.pop(login, None)
        self.attach_halted.discard(login)
        self.pending.pop(login, None)
        self.tracks.pop(login, None)
        self.sent.pop(login, None)
        self._safeguard_clear(login)
        for key in [k for k in self.waiting if k[0] == login]:
            del self.waiting[key]
        for pane in [p for p, owner in self.pausing.items() if owner == login]:
            del self.pausing[pane]
        self.to_pause.discard(login)
        # Its agent screen is the deck's no more either: never started again
        # in a pane the deck no longer follows.
        self._drop_agent_pane(login)

    def _drop_agent_pane(self, login: str) -> None:
        """The agent pane is the deck's no more. A start of its screen still
        queued (a restart that failed, a busy restore) is refused when it
        comes up (_start_view), whatever role the pane has by then."""
        agent = self.agent_pane.pop(login, None)
        if agent is not None:
            self.view_seen.discard(agent)

    # ---------------------------------------------------------- observing

    def observe(self, login: str, pane: str, parents: dict[int, int] | None = None) -> Seen:
        info = self.herdr.process_info(pane)
        shell, group = info.get("shell_pid"), info.get("foreground_process_group_id")
        if shell is None or group is None:
            return Seen(present=True)
        if shell == group:
            return Seen(present=True, moveto=False)
        foreground = [
            (p["pid"], p.get("argv") or []) for p in info.get("foreground_processes", [])
            if isinstance(p.get("pid"), int)
        ]
        found = moveto_in(foreground, login)
        if found is None:
            # Something else holds the operator's shell in this pane: not this
            # account's moveto, and not the deck's to judge.
            return Seen(present=True)
        if found.via == SSH:
            return Seen(present=True, moveto=True, mode=found.mode,
                        harness=ssh_harness(self.live(login), self.ssh_endpoints(found.pid),
                                            sole_pane=login not in self.shared))
        tree = parents if parents is not None else self.parents()
        return Seen(present=True, moveto=True, harness=harness_under(found.pid, tree, self.argv),
                    mode=found.mode)

    def live(self, login: str) -> Live | None:
        return live_of(self.records.get(login), self.utc())

    # ------------------------------------------------------------- acting

    def _arm(self, login: str, pane: str, mode: str) -> None:
        """Start `moveto <login> <mode>` in a pane at the operator's bare
        shell. A mode moveto does not have yet is not armed, said once: the
        deck builds against stand-ins until agent-fabric's activation PR is on
        main, and arms no pane with what is not there."""
        if mode in MODES and mode not in self.modes:
            self._say(f"{login}:{mode}", f"{login}: moveto has no {mode} yet; that pane is left as it is")
            if pane == self.harness_pane.get(login):
                self.unarmed.add(login)
                self.tracks[login] = Track(State.IDLE)
            return
        if pane == self.harness_pane.get(login):
            self.unarmed.discard(login)
        command = " ".join(filter(None, ("moveto", login, mode)))
        self.herdr.call("pane", "run", pane, command)
        self.log(f"{login}: started `{command}` in {pane}")

    def _start_view(self, key: tuple[str, str, str], since: float, now: float) -> None:
        """The agent's screen in its pane, typed only at the operator's bare
        prompt: herdr restores a pane as a shell, never its program."""
        login, pane, _ = key
        if self.agent_pane.get(login) != pane:
            # No longer this account's agent pane at the last map read
            # (relabelled to another role, closed, the account forgotten): not
            # the deck's to type the screen into. A relabel to harness is
            # dropped before here, by _forget or the unlisted sweep.
            del self.waiting[key]
            self.log(f"{login}: {pane} is no longer its agent pane; its screen is not started there")
            return
        info = self.herdr.process_info(pane)
        if any(is_agent_view(p.get("argv") or [], login) for p in info.get("foreground_processes") or []):
            self.view_seen.add(pane)
            del self.waiting[key]
        elif at_bare_shell(info):
            with view_lock(self.lock_dir):
                # Looked at again under the lock: a toggle may have started it.
                if not at_bare_shell(self.herdr.process_info(pane)):
                    return
                # And its label read again: a person may have given the pane
                # another role since the last map read.
                label = next((p.get("label") for p in self.herdr.call("pane", "list").get("panes", [])
                              if p.get("pane_id") == pane), None)
                if label != AGENT:
                    self._drop_agent_pane(login)
                    del self.waiting[key]
                    self.log(f"{login}: {pane} is no longer its agent pane; its screen is not started there")
                    return
                # Always started unfocused, even in a pane the list reads
                # focused (a session restore, a restart of an ended screen):
                # that focus is the server's default target, which may be no
                # one's after the last client detached, and a view told it
                # would fetch unseen. herdr tells the screen its viewers' real
                # focus as it turns reporting on; under an older server it
                # says "press a key to go live" until a key or a report.
                start_view(self.herdr, pane, login, False, self.sleep)
            del self.waiting[key]
            self.log(f"{login}: started its agent screen in {pane}")
        elif now - since >= RESTORE_WAIT_S:
            self._say(f"{pane}:busy", f"{login}: pane {pane} is still busy; "
                      "its agent screen is started when it reaches its prompt")

    def _restart_ended_views(self, now: float) -> None:
        """An agent pane whose screen was seen running and is now back at the
        operator's shell gets its screen again: the screen cannot leave itself,
        so an ended one crashed or was killed, and the second row's agent pick
        would show a bare shell. Once per ending: it must be seen running again
        before a later end starts it again."""
        for login, pane in list(self.agent_pane.items()):
            key = (login, pane, VIEW)
            if key in self.waiting:
                continue
            try:
                info = self.herdr.process_info(pane)
            except Exception as error:  # looked at again at the next map read; a pane gone, _refresh drops
                self._say(f"{pane}:look:{printable(str(error))}",
                          f"{login}: its agent pane {pane} could not be looked at: {printable(str(error))}")
                continue
            if any(is_agent_view(p.get("argv") or [], login) for p in info.get("foreground_processes") or []):
                self.view_seen.add(pane)
            elif pane in self.view_seen and at_bare_shell(info):
                self.view_seen.discard(pane)
                self.waiting[key] = now
                self.log(f"{login}: its agent screen in {pane} had ended; starting it again")

    def _requeue_ended(self, now: float) -> None:
        """With every tab kept, a shell or status pane whose moveto ended (a
        dropped ssh, a person's exit) is queued to connect again, at each
        map read. Under "focus" the lost focus's pause queues it, and the
        next focus connects it; with every tab kept nothing pauses, so
        nothing else would. The harness pane's attach is _attach_ended's."""
        for login, tab in (self.tabs or {}).items():
            if login not in self.harness_pane or tab.undetermined:
                continue
            for role, mode in ON_FOCUS:
                pane = tab.panes.get(role)
                if (pane is None or (login, pane, mode) in self.waiting or pane in self.pausing
                        or now - self.typed_at.get(pane, -ENTRY_GRACE_S) < ENTRY_GRACE_S):
                    continue    # queued, or its moveto typed there may not have started yet
                try:
                    bare = self._bare(pane)
                except Exception as error:  # looked at again at the next map read
                    self.log(f"{login}: {printable(str(error))}")
                    continue
                if bare:
                    self.waiting[(login, pane, mode)] = now
                    # A line a person half-typed at that prompt is dropped
                    # before the moveto, never run with it appended.
                    self.resumed.add(pane)
                    self.log(f"{login}: its {role} in {pane} had ended; connecting it again")

    def _bare(self, pane: str) -> bool:
        info = self.herdr.process_info(pane)
        shell = info.get("shell_pid")
        return shell is not None and shell == info.get("foreground_process_group_id")

    def _show(self, login: str, pane: str, shown: Shown, now: float) -> None:
        last = self.sent.get(login)
        if last is None or last[0] != shown or now - last[1] >= RESEND_AFTER_S:
            report = report_command(pane, shown)
            reported = False
            try:
                for command in (account_command(pane, login), report, *label_commands(pane, shown)):
                    self.herdr.call(*command)
                    reported = reported or command == report
            except Exception:
                # A label command that fails after the state went out still
                # leaves a state to read back; its error reaches the caller.
                if reported:
                    self._read_back(login, pane, shown)
                raise
            self.sent[login] = (shown, now)
            if last is None or last[0] != shown:
                self.log(status_line(login, shown.label or shown.status))
            self._read_back(login, pane, shown)

    def _safeguard(self, login: str, pane: str, shown: Shown, now: float) -> Shown:
        """An idle harness whose screen's last turn is the safeguard error
        for SAFEGUARD_SETTLE_S shows blocked, so herdr's attention and sound
        reach the person, and the stop is logged and reported once. The deck
        reads the screen and types nothing: the stop hands the turn to a
        person by design, and the deck does not take it from them (j27)."""
        if shown != Shown("idle", ""):
            # The verdict goes, the time of the last read stays: a session
            # that turns idle again soon is read on the look's own pace.
            self._safeguard_clear(login, keep_look=True)
            return shown
        looked = self.safeguard_look.get(login)
        if looked is None or now - looked[0] >= SAFEGUARD_LOOK_S:
            try:
                screen = self.herdr.text("pane", "read", pane, "--source", "visible")
            except Exception as error:  # read again at the next look; what was seen stands
                self.log(f"{login}: pane {pane} could not be read: {printable(str(error))}")
                self.safeguard_look[login] = (now, looked[1] if looked else False)
            else:
                self.safeguard_look[login] = (now, safeguard_stopped(screen))
        if not self.safeguard_look[login][1]:
            self.safeguard_since.pop(login, None)
            self.safeguard_said.discard(login)
            return shown
        since = self.safeguard_since.setdefault(login, (now, self.utc()))
        if now - since[0] < SAFEGUARD_SETTLE_S:
            return shown
        if login not in self.safeguard_said:
            self.safeguard_said.add(login)
            self.log(f"{login}: stopped on a model safeguard refusal since "
                     f"{since[1].strftime('%H:%M:%SZ')}; it waits for a person")
            # Must return at once: it runs inside the loop over every
            # account (main wires tell_in_background).
            self.tell_safeguard(login, since[1])
        return Shown("blocked", SAFEGUARD_LABEL)

    def _safeguard_clear(self, login: str, keep_look: bool = False) -> None:
        self.safeguard_since.pop(login, None)
        self.safeguard_said.discard(login)
        looked = self.safeguard_look.pop(login, None)
        if keep_look and looked is not None:
            self.safeguard_look[login] = (looked[0], False)

    def _read_back(self, login: str, pane: str, shown: Shown) -> None:
        """herdr answers a report it drops (another agent detected in the
        pane, a session another source owns, an agent exit just seen) as one
        it took, so the deck reads the state back and logs a difference: a
        blocked that never became herdr's red and sound is then in the log
        with what herdr held instead (j23, 2026-10-17)."""
        try:
            pane_info = self.herdr.call("pane", "get", pane).get("pane") or {}
            if not isinstance(pane_info, dict):
                raise DeckError(f"pane get answered {type(pane_info).__name__}, not a pane")
        except Exception as error:  # the next send reads it again
            self.log(f"{login}: pane {pane} could not be read back: {printable(str(error))}")
            return
        held = pane_info.get("agent_status")
        if held not in APPLIED_AS.get(shown.status, (shown.status,)):
            # The session's owner, never its id: a session another source
            # owns is one reason herdr drops the deck's reports.
            session = pane_info.get("agent_session")
            owner = (f"{session.get('source')}/{session.get('agent')}"
                     if isinstance(session, dict) else "none")
            self.log(f"{login}: herdr holds {printable(str(held))} for pane {pane} after the deck "
                     f"reported {shown.status} (agent {printable(str(pane_info.get('agent')))}, "
                     f"session {printable(owner)})")

    # ------------------------------------------------------------- before

    def _load(self) -> None:
        """The record left by the last run, a pending fall in it settled or
        dropped by whether this herdr server is the one that answered before
        the fall."""
        stored = self.load()
        server = self.server()
        self.befores = {login: at_start(b, server) for login, b in (stored or {}).items()}
        self.loaded = True
        if stored is not None and stored != self.befores:
            self._save(self.befores)

    def _note_befores(self, server: tuple[int, int]) -> None:
        """Each account's live count goes into its record, and a pending fall
        settles once this same server answers SETTLE_S after it. A fall is not
        noted for an account whose restore is still undecided."""
        at = self.utc().timestamp()
        befores = dict(self.befores)
        for login in self.placed:
            live = self.live(login)
            current = befores.get(login, Before())
            # A stale record changes nothing (README): neither a rise nor a fall.
            if live is not None and live.fresh:
                if live.count >= 1:
                    self.unsettled.discard(login)
                # Undecided (pending, or awaiting a retry of its restore), or
                # decided on a live = 0 from before: no fall is noted yet.
                settling = (login not in self.pending and login not in self.retry
                            and login not in self.unsettled)
                current = note_live(current, live.count, at, server, settling)
            befores[login] = settle(current, server, at)
        # An account no longer placed is dropped from the record here.
        befores = {k: v for k, v in befores.items() if k in self.placed}
        if befores != self.befores:
            self.befores = befores
            self._save(befores)

    def _save(self, befores: dict[str, Before]) -> None:
        try:
            self.save(befores)
        except OSError as error:  # kept in memory; written again at the next change
            self.log(f"cannot write the record of running sessions: {printable(str(error))}")

    def _lose(self, line: str) -> None:
        """herdr-lost: pending falls are discarded, so a session that died with
        herdr is still recorded as running at the restore that ends the loss."""
        if not self.lost:
            self.log(line)
        self.lost = True
        self.instance = None
        befores = {login: lost(b) for login, b in self.befores.items()}
        if befores != self.befores:
            self.befores = befores
            self._save(befores)

    # ------------------------------------------------------------- reading

    def _accounts(self, now: float) -> list[Account] | None:
        try:
            accounts = self.accounts()
        except Exception as error:
            # listed_at stays: the next map read reads the list again.
            self.list_failed_at = now
            # Said once per reason: a read that keeps failing is tried at
            # every look, and the log would carry it every 2 s.
            why = printable(str(error))
            self._say(f"accounts:{why}", f"cannot read the accounts: {why}")
            return None
        self.said = {key for key in self.said if not key.startswith("accounts:")}
        self.account_list, self.listed_at = accounts, now
        return accounts

    def _listed(self, now: float, whole: bool = False) -> list[Account] | None:
        """The account list as a map read sees it: the one read last while it
        is younger than ACCOUNT_LIST_REFRESH_S, else read again. A whole
        restore takes only one read in this look. The list is read at most
        once a look: a read that failed is not tried again until the next."""
        if self.list_failed_at == now:
            return None
        if self.account_list is not None and self.listed_at is not None and (
                self.listed_at == now
                or (not whole and now - self.listed_at < ACCOUNT_LIST_REFRESH_S)):
            return self.account_list
        return self._accounts(now)

    def _tabs(self, logins: set[str], quiet: bool = False) -> dict[str, AccountTab] | None:
        try:
            tabs = self.herdr.account_tabs(logins)
        except Exception as error:
            if not quiet:
                self.log(f"cannot read herdr's tabs: {printable(str(error))}")
            return None
        shared = {login for login, tab in tabs.items() if tab.others}
        if not self.lost:
            # Every read follows a move, whichever asked for it (a map read, a
            # focus read, a restore): one that only noted the new map would
            # leave the next read nothing to tell the move from.
            for login in list(self.harness_pane):
                self._follow_moved(login, tabs.get(login), self.shared | shared)
        self.shared = shared
        self.tabs = tabs
        return tabs

    def _say(self, key: str, line: str) -> None:
        if key not in self.said:
            self.said.add(key)
            self.log(line)


# The agent_status herdr answers for a reported state: an idle the person
# has not looked at yet reads as done.
APPLIED_AS = {"idle": ("idle", "done")}


def _is_rule(line: str) -> bool:
    """A border of Claude Code's prompt box: a run of box-drawing dashes,
    with or without its corners."""
    body = line.strip().strip("╭╮╰╯")
    return len(body) >= 10 and set(body) <= {"─", "━"}


def last_turn_lines(screen: str) -> list[str]:
    """The lines of the screen's last turn: what stands above the prompt box
    at the bottom, up to the blank line before it. A screen with no prompt
    box (scrolled, or a harness drawn otherwise) gives its last six lines:
    the marks still have to be at the bottom."""
    lines = [line.rstrip() for line in screen.splitlines()]
    rules = [i for i, line in enumerate(lines) if _is_rule(line)]
    if len(rules) < 2:
        turn = [line for line in lines if line.strip()][-6:]
    else:
        # The box is the last two rules; the turn ends at the upper one.
        above = lines[:rules[-2]]
        while above and not above[-1].strip():
            above.pop()
        start = len(above)
        while start > 0 and above[start - 1].strip():
            start -= 1
        turn = above[start:]
    return turn


def last_turn(screen: str) -> str:
    """The last turn as one line: each run of whitespace made one space, so
    a wrapped line reads as one."""
    return " ".join(" ".join(last_turn_lines(screen)).split())


# The harness's own result line: its glyph, then the error's first mark.
_ERROR_LINE = re.compile(r"\s*⎿\s*" + re.escape(SAFEGUARD_MARKS[0]))
# A line that starts a turn's next item, so ends the error's wrap.
_ITEM_GLYPHS = ("⎿", "●", ">")


def safeguard_stopped(screen: str) -> bool:
    """The error is the harness's own block: a line that begins with the
    result glyph ⎿ and the first mark, and the indented lines it wraps
    onto, which hold both marks. A message that quotes the error as an
    agent writes one (● first, later lines only indented) is no stop.

    An assumption, not a check: a ⎿ line is taken for the harness's. The
    screen is text the agent's model may write, glyph included, and a
    tool's output is drawn under ⎿ too, so such a line reads as a stop. Its
    cost is bounded: a false "safeguard stop" and one INFO, and the deck
    types nothing. Requiring more of the layout (no ● item above the line)
    would rest on a screen not yet captured live, and could miss a real
    stop, which costs an agent left waiting unseen."""
    lines = last_turn_lines(screen)
    for i, line in enumerate(lines):
        if not _ERROR_LINE.match(line):
            continue
        block = [line]
        for wrapped in lines[i + 1:]:
            if not wrapped.strip() or not wrapped[:1].isspace() or wrapped.lstrip().startswith(_ITEM_GLYPHS):
                break
            block.append(wrapped)
        text = " ".join(" ".join(block).split())
        if all(mark in text for mark in SAFEGUARD_MARKS):
            return True
    return False


def safeguard_teller(log: Callable[[str], None]) -> Callable[[str, datetime.datetime], None]:
    """What main gives the deck as tell_safeguard: the report, off the loop."""
    return lambda login, since: tell_in_background(lambda: tell_safeguard_stop(login, since, log))


def tell_in_background(tell: Callable[[], None]) -> None:
    """A report off the deck's loop: gzcoord-send may wait a minute on a
    slow relay, and every other account's pane waits on the loop."""
    import threading

    threading.Thread(target=tell, name="fabric-deck-tell", daemon=True).start()


def tell_safeguard_stop(login: str, since: datetime.datetime, log: Callable[[str], None]) -> None:
    """One INFO to SAFEGUARD_TELL_ROLE through gzcoord-compose and
    gzcoord-send, as the deck's login. A failure of any kind is logged,
    never raised: the alert on the pane is the deck's job, the message only
    its report, and the log is where a lost one is seen."""
    import tempfile

    stamp = since.strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        with tempfile.TemporaryDirectory(prefix="fabric-deck-") as scratch:
            path = os.path.join(scratch, "info.txt")
            subprocess.run(["gzcoord-compose", "INFO", "--to-role", SAFEGUARD_TELL_ROLE, "--subject",
                            f"{login} stopped on a model safeguard refusal at {stamp}", "-o", path],
                           capture_output=True, text=True, timeout=30, check=True)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            text = text.replace("CONTEXT:\n", "CONTEXT:\n"
                                f"The deck saw {login}'s session idle on Claude Code's safeguard\n"
                                f"error since {stamp}. It waits for a person; the deck typed\n"
                                f"nothing. Its pane is marked blocked ({SAFEGUARD_LABEL}).\n", 1)
            text = text.replace("NOTES:\n", "NOTES:\n"
                                "- The refused text is not carried; it is on the agent's screen.\n", 1)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            subprocess.run(["gzcoord-send", path], capture_output=True, text=True, timeout=60, check=True)
    except Exception as error:  # noqa: BLE001 — logged, never raised (above)
        detail = getattr(error, "stderr", None) or str(error)
        if isinstance(detail, bytes):
            # TimeoutExpired carries bytes whatever text= said.
            detail = detail.decode("utf-8", "replace")
        log(f"{login}: the safeguard stop was not reported: {printable(str(detail).strip()[:300])}")


def report_command(pane: str, shown: Shown) -> tuple[str, ...]:
    """Without --seq: herdr refuses a sequence number not above the last one
    from this source, and a restarted deck would start again from zero. The
    pane id comes first: release-agent's parser needs it there, and every
    command the deck sends has the one shape."""
    return ("pane", "report-agent", pane, "--source", AGENT_SOURCE, "--agent", AGENT_LABEL,
            "--state", shown.status)


def account_command(pane: str, login: str) -> tuple[str, ...]:
    """The account the pane runs as, which herdr's per-account transition
    sounds (`[ui.sound.accounts."<login>"]`) are chosen by. Sent before the
    state, so the first transition herdr sees already has its account."""
    return ("pane", "report-metadata", pane, "--source", AGENT_SOURCE, "--agent", AGENT_LABEL,
            "--token", f"{ACCOUNT_TOKEN}={login}")


def release_commands(pane: str) -> list[tuple[str, ...]]:
    """What the deck gives back of a pane it stops following."""
    base = ("pane", "report-metadata", pane, "--source", AGENT_SOURCE, "--agent", AGENT_LABEL)
    return [
        ("pane", "release-agent", pane, "--source", AGENT_SOURCE, "--agent", AGENT_LABEL),
        base + ("--clear-state-labels",),
        base + ("--clear-display-agent",),
        base + ("--clear-token", ACCOUNT_TOKEN),
    ]


def label_commands(pane: str, shown: Shown) -> list[tuple[str, ...]]:
    """The word a person reads in the agent row.

    herdr's default agent row shows the agent's name, not its state text,
    so the deck's word goes into the displayed name ("dormant" instead of
    "claude"), and back to herdr's own name while a harness runs. It also
    goes in as the state's label, for a layout that shows `state_text`; the
    labels from an earlier state are cleared first, so a status that comes
    back later (blocked, once shown as failed) reads as herdr's word again.
    herdr refuses a clear and a set in one call, so they are two."""
    base = ("pane", "report-metadata", pane, "--source", AGENT_SOURCE, "--agent", AGENT_LABEL)
    clear = base + ("--clear-state-labels",)
    word = shown.label
    if not word:
        return [clear, base + ("--clear-display-agent",)]
    command = base + ("--display-agent", word)
    if word != shown.status:
        # herdr shows an idle the person has not looked at yet as done: the
        # deck's word holds for both (measured live on the fork).
        for status in (shown.status, "done") if shown.status == "idle" else (shown.status,):
            command += ("--state-label", f"{status}={word}")
    return [clear, command]


def status_line(login: str, status: str, detail: str = "") -> str:
    suffix = f"  {detail}" if detail else ""
    return f"{login:<28} {status}{suffix}"


# ---------------------------------------------------------------- adapters


@dataclass
class Herdr:
    """herdr's CLI, as the deck's login sees it."""

    binary: str = field(default_factory=lambda: shutil.which(BIN) or BIN)

    def text(self, *args: str) -> str:
        result = subprocess.run(
            [self.binary, *args], capture_output=True, text=True, timeout=30
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()[:300]
            raise DeckError(f"herdr {' '.join(args)}: exit {result.returncode}: {detail}")
        return result.stdout

    def call(self, *args: str) -> dict:
        out = self.text(*args)
        return json.loads(out).get("result", {}) if out.strip() else {}

    def workspaces(self) -> list[dict]:
        return self.call("workspace", "list").get("workspaces", [])

    def account_tabs(self, logins: set[str]) -> dict[str, AccountTab]:
        """The first tab carrying each login wins; a duplicate is the
        operator's to sort out, not the deck's to close."""
        by_tab: dict[str, list[PaneInfo]] = {}
        for pane in self.call("pane", "list").get("panes", []):
            by_tab.setdefault(pane["tab_id"], []).append(
                PaneInfo(pane["pane_id"], pane["tab_id"], pane.get("label"))
            )
        tabs: dict[str, AccountTab] = {}
        for workspace in self.workspaces():
            listing = self.call("tab", "list", "--workspace", workspace["workspace_id"])
            for tab in listing.get("tabs", []):
                label = tab.get("label")
                if label in tabs:
                    tabs[label] = dataclasses.replace(tabs[label], others=tabs[label].others + 1)
                elif label in logins and tab["tab_id"] in by_tab:
                    tabs[label] = read_tab(label, tab["tab_id"], workspace["workspace_id"],
                                           by_tab[tab["tab_id"]])
        return tabs

    def process_info(self, pane_id: str) -> dict:
        return self.call("pane", "process-info", "--pane", pane_id).get("process_info", {})


class DeckError(RuntimeError):
    pass


def ensure_workspace(herdr: Herdr, label: str, cwd: str, spare_tabs: list[str]) -> str:
    """The workspace with this label, created if missing. A new workspace
    starts with one numbered tab; it is noted in `spare_tabs` to be closed
    once the account tabs exist, never one the operator had."""
    for workspace in herdr.workspaces():
        if workspace.get("label") == label:
            return workspace["workspace_id"]
    made = herdr.call("workspace", "create", "--label", label, "--cwd", cwd, "--no-focus")
    if made.get("tab", {}).get("tab_id"):
        spare_tabs.append(made["tab"]["tab_id"])
    return made["workspace"]["workspace_id"]


def moveto_list() -> str:
    return subprocess.run(
        ["moveto", "--list"], capture_output=True, text=True, timeout=60, check=True
    ).stdout


def moveto_enters(login: str) -> bool:
    """Whether moveto enters an account of another host: it answers
    `moveto <login> --print` with `via: ssh` once it reaches that host's
    pinned sshd (agent-fabric ADR-048). Today's moveto refuses a login
    this host has no account for: a tab with its agent screen only, until
    it answers. Any failure is "not yet", asked again at the next read."""
    try:
        result = subprocess.run(["moveto", login, "--print"], capture_output=True, text=True,
                                timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and "via: ssh" in result.stdout.splitlines()


def moveto_modes() -> frozenset[str]:
    """The modes this host's moveto has. agent-fabric's activation PR adds
    --wait and --watch, and fabric-resume's second-session refusal with
    them; --resume is armed only once --wait is there, because that refusal
    is what makes arming it safe (tab-states.md, fabric side)."""
    try:
        result = subprocess.run(["moveto", "--help"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return frozenset()
    return modes_in(result.stdout + result.stderr)


def modes_in(help_text: str) -> frozenset[str]:
    """The modes a `moveto --help` lists, each as a whole option token, so
    neither "--waitfor" nor "--wait-x" reads as --wait; --resume only with
    --wait."""
    modes = {mode for mode in (WAIT, WATCH, RESUME, ATTACH)
             if re.search(rf"(?<![\w-]){re.escape(mode)}(?![\w-])", help_text)}
    if WAIT not in modes:
        modes.discard(RESUME)
    return frozenset(modes)


def local_host() -> str | None:
    """This host's name as the fleet addresses it (the host part of
    fabric-whoami's address), or None when it cannot be told."""
    try:
        result = subprocess.run(
            ["fabric-whoami", "--json"], capture_output=True, text=True, timeout=30
        )
        address = json.loads(result.stdout).get("address", "")
    except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError):
        return None
    host, _, _ = address.rpartition("/")
    return host or None


def states_snapshot(log: Callable[[str], None]) -> list[str]:
    """One read of the state stream: a line per placed account."""
    try:
        result = subprocess.run(
            ["fabric-ctl", "all", "states", "--json"], capture_output=True, text=True, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        reason = str(error)
    else:
        # Exit 1 only means some account has no record; the relay's own
        # failures (unreachable, refused) exit higher with nothing on stdout.
        if result.returncode in (0, 1) and result.stdout.strip():
            return result.stdout.splitlines()
        reason = (result.stderr.strip() or f"exit {result.returncode}, no records")[:300]
    log(f"no state snapshot before restoring ({reason}); the stream is waited for")
    return []


def load_catalog(path: str | None) -> dict | None:
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


# ------------------------------------------------------------- the stream

# The stream child is restarted after it exits, waiting longer each time it
# dies young, and from the start again once it has run a while.
WATCH_BACKOFF_S = (1, 2, 5, 10, 30, 60)
WATCH_HEALTHY_S = 60


def next_backoff(failures: int, lived_s: float) -> tuple[int, int]:
    """After a stream ended having run `lived_s`: the new count of quick
    failures and the seconds to wait before starting it again."""
    failures = 1 if lived_s >= WATCH_HEALTHY_S else failures + 1
    return failures, WATCH_BACKOFF_S[min(failures - 1, len(WATCH_BACKOFF_S) - 1)]


STOP_CHILD_GRACE_S = 5


@contextlib.contextmanager
def stops_held():
    """A ctrl-c or kill inside the block is held, not acted on, and raised as
    KeyboardInterrupt once the block is done. Ignoring it instead would drop a
    stop that arrives while the deck is on its way out. Main thread only."""
    caught: list[int] = []
    held = {
        sig: signal.signal(sig, lambda signum, _frame: caught.append(signum))
        for sig in (signal.SIGINT, signal.SIGTERM)
    }
    try:
        yield
    finally:
        for sig, handler in held.items():
            signal.signal(sig, handler)
    if caught:
        raise KeyboardInterrupt


def reap_child(child: subprocess.Popen) -> None:
    """Terminate the child and reap it, killing it if it outlives the grace."""
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=STOP_CHILD_GRACE_S)
        except subprocess.TimeoutExpired:
            child.kill()
    child.wait()


def stop_child(child: subprocess.Popen) -> None:
    """reap_child, with a stop meanwhile acted on only after the reap."""
    with stops_held():
        reap_child(child)


@dataclass
class Stream:
    """`fabric-ctl all states --follow --json` on a reader thread, started
    again after the back-off whenever it ends. Lines go to `on_line`; the
    main thread stops it with `close`, which reaps the child (signals can
    only be held from the main thread)."""

    on_line: Callable[[str], None]
    log: Callable[[str], None]
    command: tuple[str, ...] = ("fabric-ctl", "all", "states", "--follow", "--json")
    child: subprocess.Popen | None = None
    closing: bool = False
    # Held while a child starts and while close() looks for it: close() returns
    # only after the child is reaped, because the deck exits at once and drops
    # this daemon thread, orphaning a child it was still starting.
    starting: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def run(self) -> None:
        import time

        failures = 0
        while not self.closing:
            started = time.monotonic()
            with self.starting:
                if self.closing:
                    return
                try:
                    self.child = subprocess.Popen(self.command, stdout=subprocess.PIPE, text=True)
                except OSError as error:
                    self.log(f"cannot start the state stream: {error}")
                    self.child = None
            if self.child is not None and self.child.stdout is not None:
                for raw in self.child.stdout:
                    try:
                        self.on_line(raw)
                    except Exception as error:  # a bad line must not end the stream
                        self.log(f"a state record was skipped: {printable(str(error))}")
                self.child.wait()
            if self.closing:
                return
            failures, wait = next_backoff(failures, time.monotonic() - started)
            code = self.child.returncode if self.child is not None else "none"
            self.log(f"the state stream ended (exit {code}); restarting in {wait}s")
            time.sleep(wait)

    def close(self) -> None:
        # The wait for a starting child is held too: a stop that interrupted
        # it would leave close before the reap.
        with stops_held():
            with self.starting:
                self.closing = True
                child = self.child
            if child is not None:
                reap_child(child)


# --------------------------------------------------------------------- run


def run(deck: Deck, stream: Stream, woken: "threading.Event") -> int:
    """Restore, then follow: every POLL_S, and at once when the stream
    delivers a record, so a harness and its session are seen together."""
    import signal
    import threading
    import time

    def stop(_signum, _frame):
        raise KeyboardInterrupt

    # Stopped by `kill` as by ctrl-c (a backgrounded process ignores SIGINT).
    signal.signal(signal.SIGTERM, stop)
    threading.Thread(target=stream.run, name="fabric-deck-states", daemon=True).start()
    try:
        try:
            deck.restore(time.monotonic())
            while True:
                deck.follow(time.monotonic())
                woken.wait(POLL_S)
                woken.clear()
        finally:
            stream.close()
    except KeyboardInterrupt:  # also a stop held while the stream child was reaped
        return 0


def main(argv: list[str] | None = None) -> int:
    import argparse
    import getpass
    import sys
    import threading

    parser = argparse.ArgumentParser(
        prog="fabric-deck",
        description="Fleet Deck: every agent account's herdr tab, restored and followed.",
    )
    parser.add_argument("--catalog", help="the role catalogue (default: identities/roles/catalog.json of the operator repository)")
    parser.add_argument("--registry", help="the hosts registry whose placement lists the accounts "
                        "(default: runtime/hosts/registry.json of the catalogue's checkout, else of the operator repository)")
    parser.add_argument("--exclude", action="append", default=[], help="a login to leave out")
    parser.add_argument("--cwd", default=os.path.expanduser("~/projects"))
    parser.add_argument("--no-fleet-tab", action="store_true",
                        help="do not open the fleet board as a tab of its own")
    args = parser.parse_args(argv)

    stamped = not sys.stderr.isatty()

    def log(line: str) -> None:
        # Detached (fleet-deck start), stderr is the log file: stamp each line.
        stamp = f"{datetime.datetime.now().astimezone().isoformat(timespec='seconds')} " if stamped else ""
        print(f"{stamp}fabric-deck: {line}", file=sys.stderr, flush=True)

    lock = hold_lock(lock_path())
    if lock is None:
        holder = lock_holder(lock_path())
        # The holder may have exited between the two calls: say what is known.
        who = f" (pid {holder})" if holder else ""
        log(f"another deck held the lock on this login{who}; this one stops")
        return 1

    host = local_host()
    if host is None:
        log("cannot tell this host's fleet name (fabric-whoami); "
            "state records of the same login on other hosts may be mixed in")
    records = StreamRecords()
    woken = threading.Event()
    exclude = {getpass.getuser(), *args.exclude}
    registry = args.registry or registry_path(args.catalog)
    source = AccountSource(placement=lambda: read_placement(registry), moveto_list=moveto_list,
                           enters=moveto_enters, host=host, exclude=frozenset(exclude), log=log)

    def take(raw: str) -> None:
        record = parse_state_line(raw)
        if takes_record(record, host, source.placed_on):
            records[record.login] = record
            woken.set()

    with contextlib.suppress(AccountsUnreadable):
        # Before the snapshot, so its records of other hosts' accounts are
        # taken too; the deck's first look reads the whole list again.
        source.prime(read_placement(registry))
    lines = states_snapshot(log)
    hosts = {r.host for r in map(parse_state_line, lines) if r is not None}
    if host is not None and hosts and host not in hosts:
        # fabric-whoami's short hostname and the stream's placement name
        # disagree: every account would read stale without saying why.
        log(f"no state record is for this host ({host}); the stream names {', '.join(sorted(hosts))}")
    for line in lines:
        take(line)

    path = befores_path()
    socket_path = herdr_socket_path()
    modes = moveto_modes()
    missing = sorted({WAIT, WATCH, RESUME} - modes)
    if missing:
        log(f"moveto has no {', '.join(missing)} yet: no pane is armed with it")
    log("harness: attached to each account's own server" if ATTACH in modes
        else "harness: in its pane (moveto has no --attach)")
    config = herdr_config_path()
    deck = Deck(
        herdr=Herdr(),
        accounts=source,
        records=records,
        modes=modes,
        cwd=args.cwd,
        catalog=load_catalog(args.catalog),
        parents=proc_parents,
        argv=proc_argv,
        ssh_endpoints=proc_ssh_endpoints,
        load=lambda: load_befores(path),
        save=lambda befores: save_befores(path, befores),
        server=lambda: server_instance(socket_path),
        log=log,
        fleet_tab=not args.no_fleet_tab,
        booting=lambda: lock_holder(boot_lock_path()) is not None,
        tell_safeguard=safeguard_teller(log),
        tabs_setting=lambda: deck_tabs(config),
    )
    return run(deck, Stream(on_line=take, log=log), woken)


if __name__ == "__main__":
    raise SystemExit(main())
