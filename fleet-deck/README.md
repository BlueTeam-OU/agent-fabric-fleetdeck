# Fleet Deck

The operator's console over the agent fleet, built into Agent Fabric FleetDeck.
It runs on Linux only, where agent-fabric's hosts run: it reads `/proc`,
asks a socket's peer with `SO_PEERCRED`, and drives accounts through `moveto`.
Each agent account gets one tab, labelled with its login, holding four
panes. The tab shows one of them at a time, full size: a yellow second row
under the tab names, `harness · shell · status · agent`, marks the one
shown, and a click or `ctrl+6` then F1-F4 shows another; the others keep
running unseen. The harness is shown after every deck restore. The row is
FleetDeck's (`ui.pane_tabs`, `keys.select_pane_tab`), and stays in a narrow
window, under its header, its cells shortened to the names, then the keys. A tab whose panes do not carry exactly those four
labels shows no second row, and the deck leaves all its panes in sight.

| pane | runs | for |
|---|---|---|
| **harness** (left, 65 %, focused) | `moveto <account> --wait`; with `--attach` in moveto, `moveto <account> --attach` while the tab is focused (always with `tabs = "all"`) | one line, `<account> - Enter to activate`; Enter starts or resumes the account's session. Attached, the account's own terminal, `detached: tab not focused; the agent keeps running` otherwise (see Attach) |
| **shell** (top right) | `moveto <account>`, while the tab is focused (always with `tabs = "all"`) | a shell as the account; `paused: tab not focused` otherwise |
| **status** (right) | `moveto <account> --watch`, while the tab is focused (always with `tabs = "all"`) | the account's status, read-only; `paused: tab not focused` otherwise |
| **agent** (bottom right) | `fabric-view agent --agent <account> --in-tab`, as the operator | the agent's screen, as the fleet board opens it on Enter; `prefix+a` shows it, and `prefix+a` again shows the harness (see Views) |

This directory exists only in gzapi-org's fork; upstream merges never
touch it. The contract is agent-fabric's `docs/fleet-deck/tab-states.md`
(agent-fabric#115). Its state machine is implemented in `deck_tabs.py`,
and the deck around it in `fabric_deck.py`.

## Start and stop

One command brings the whole deck back, from a fresh terminal on the
operator's human login:

```sh
fleet-deck
```

It starts FleetDeck's server if none answers, starts the deck controller if
none runs, and attaches this terminal to FleetDeck. Run it again, or from a
second terminal, and it only attaches: the server answers its socket, and
the controller holds a lock (`$XDG_STATE_HOME/fabric-deck/deck.lock`) that a
second one cannot take. Detach with **ctrl+6 q**; the deck goes on.

```sh
fleet-deck status    # the server, the controller, the panes' ssh-agent, the log, the prefix; exit 0 when both run, 3 otherwise
fleet-deck stop      # stops the controller (SIGTERM; its state stream goes with it)
fleet-deck restart   # stops the controller and starts a new one
fleet-deck start     # starts what is missing, without attaching
fleet-deck start --auto   # the same, then every agent, tier by tier, no Enter typed
fleet-deck stop --all     # every agent's session, the controller, the server, the control agents
fleet-deck snapshot board # a view printed as text, for an agent to read (see Views)
```

**The ssh-agent comes first.** Every pane enters its account with `ssh`,
using the operator's deck key `~/.ssh/fabric_deck` through the agent the
server gives its panes. That is the link `<server socket>.agent`, which
leads to the agent the server inherited. A server started without a live
agent gives its panes none, and each pane asks for the key's passphrase.
So `fleet-deck` starts no server and no controller until it has an agent
holding the key, and it chooses that agent itself: start it with no
`SSH_AUTH_SOCK` prefix, whatever the terminal's is. Only a socket this
login owns and listens on counts. It looks at this terminal's
`SSH_AUTH_SOCK`, then the desktop keyring's agent
(`$XDG_RUNTIME_DIR/keyring/.ssh`), then its own. An agent holds the key
only when it signs with it (`ssh-add -T`, which never asks the
passphrase); listing it is not enough, so an agent that only lists it is
passed over. The keyring's proxy (`$XDG_RUNTIME_DIR/keyring/ssh`, no dot)
lists every key in `~/.ssh` whether or not an agent holds it. Panes using
it opened the desktop's "unlock private key" dialog, so it is never asked
to sign and never counts as holding the key, even when its own agent
beside it does. If none holds the key, it runs
`ssh-add` once, here, into the first agent that answers without listing the
key: you type the passphrase once. If there is no such agent, it starts one
at `$XDG_RUNTIME_DIR/fabric-deck/agent.sock`.

A server already running with a dead link is not replaced: its panes would
go with it. Instead `fleet-deck hold-agent`, a small detached process,
registers the agent with the server and holds it. The deck controller does
not hold it, so stopping or restarting the controller leaves the panes'
agent alone. `status` says whether the link leads to a live agent that
signs with the key, and names a link to an agent that only lists it. If it
leads to a live agent without the key, the key is added to that agent: herdr prefers the agent its server inherited over a
registered one, even when another agent holds the key. If that agent
only lists the key, as the keyring's proxy does, `fleet-deck` starts
nothing and says to restart the server: `stop --all`, then `start --auto`. A plain `fleet-deck` still attaches to a server with a dead
link, and says that `fleet-deck restart` mends it. Panes that a server made
while it had no link at all keep asking for the passphrase. For those,
restart the server: `stop --all`, then `start --auto`.

**`start --auto`** boots the fleet once the coordinator is up:
1. Finds the agent, as above.
2. Probes the host's pinned sshd once (its banner only). If sshd refuses
   this host (its per-source penalty), it stops there with that line, and
   nothing is started.
3. Starts the server, the controller and the control agents. The control
   agents are started once `fabric-ctl` has `control-start`; until then
   this step says so and goes on. With `--attach` it also starts the
   accounts' harness units (`fabric-ctl all harness-start`), which a
   `stop --all` left stopped; one that does not start is named and the
   boot goes on.
4. Activates the panes in the order of their workspaces: C-Level,
   Infrastructure, Experts with Marketing, Legal and Accountants, every
   "… Developer" workspace, then any other.
   - The coordinator is never activated: it is up already. That is the
     account holding fabric-coordinator, wherever its tab is, and a
     Coordinator workspace on a deck seeded before the catalogue dropped it.
   - Within a tier, one agent every 4 s.
   - The next tier starts when the previous one is up, or after 60 s.
   - An agent counts as up when the fleet's state stream shows its
     session.
   - An agent whose moveto ends twice before its session comes up, or whose
     pane never shows the prompt, is named and skipped.

The boot presses the Enter that `moveto <account> --wait` asks for, and
nothing else (with `--attach` it also starts an attach to reach it, see
Attach). After the Enter, the prompt stays on screen while moveto
refreshes the account. So only a new moveto at the prompt (the deck armed
`--wait` again) counts as a failure, never the prompt alone. Over ssh the
prompt line is the account's own output, so the boot also needs the state
stream's fresh word that no session runs there. While that is unknown, it
does not press. It checks again just before each press, after the 4 s gap.
The boot presses only when the pane's foreground is that account's
`moveto --wait` (or, with `--attach`, the attach to it) and its last line
is "<account> - Enter to activate". A pane at a passphrase prompt, at a
shell or running a harness is never typed into, except that with
`--attach` an attach is started at a bare shell (see Attach). Without `--auto`, panes wait for your Enter as before.

While a boot runs, it holds `$XDG_STATE_HOME/fabric-deck/boot.lock`, and
no controller resumes a session on its own. This holds even across a
restart of herdr's server: an agent whose session ran before the stop
waits at `--wait` for its tier like the rest. A second `start --auto` refuses while one runs. Once the
boot ends, restores resume as before.

**`stop --all`** is the reverse:
1. Stops the controller, first, so that it does not arm the panes again.
2. Ends each pane's session, last tier first (SIGHUP to the pane's moveto,
   as closing the pane would), waiting up to 30 s per tier. With
   `--attach`, an attach is left alone: its session runs in the account's
   own server (see Attach).
3. Stops the server and the ssh-agent holder.
4. With `--attach`, stops the accounts' harness units
   (`fabric-ctl all harness-stop`), which ends each session as
   `fabric-ctl restart` does, resumable; the account `stop --all` runs
   as is skipped, as fabric-ctl skips it. A unit that does not stop fails
   the stop, and its session is named as left running.
5. Stops the control agents, once `fabric-ctl` has `control-stop`.

It then names any session still running: one outside the deck is left
running. The same is in the deck's menu as **Stop the whole fleet…**. Its
popup asks you to type `stop`, then runs `stop --all` detached, because
stopping the server closes the popup.

- **The controller has no terminal.** It runs in a session of its own, its
  input is `/dev/null`, and it writes to `$XDG_STATE_HOME/fabric-deck/deck.log`
  (one line per change, timestamped). Each time a controller starts, a log
  past 1 MiB is moved to `deck.log.1`; a controller that runs for weeks
  keeps writing to the same file. Closing a terminal or a FleetDeck tab never
  reaches it. Only `fleet-deck stop` or `restart` stops it.
- **`stop` never stops FleetDeck's server.** The server keeps every agent's pane
  running; `agent-fabric-fleetdeck server stop` would end them all. After a server restart the
  deck restores the tabs (see Restore).
- **The deck's options** (`--catalog`, `--exclude`, `--cwd`, `--no-fleet-tab`)
  are given to `fleet-deck` and take effect when it starts the controller;
  change them with `fleet-deck restart <options>`. The catalogue defaults to
  the operator repository's (`AGENT_FABRIC_OPERATOR`, else
  `~/projects/blueteam-fabric` under the login's home; agent-fabric ADR-045).
- **Outside FleetDeck's panes only.** `server.socket_access = "outside_panes"`
  refuses a pane's processes, so `fleet-deck` refuses to start anything from
  inside a pane (a FleetDeck popup is the operator's own and may).
- **Install**, and after each update of this checkout, run this on the
  operator's login, from an ordinary terminal (not a pane):
  `<this checkout>/fleet-deck/install` (`--dry-run` shows the steps; add
  `--from-herdr` the first time, while the fork still runs as `herdr`).
  - First it asks the build's Zig (`$ZIG`, else `zig` on PATH) for its
    version, and stops -- dry run included -- unless it is the release
    `vendor/libghostty-vt/build.zig.zon` names, saying where to get
    it. Nothing is built before that.
  - It builds `agent-fabric-fleetdeck` once (`--jobs 4` by default), installs it
    into `~/.local/bin` by rename, and links `fleet-deck` beside it.
  - If FleetDeck has no config yet, it copies `~/.config/herdr/config.toml`
    across. An existing config is never overwritten.
  - It then hands the running server's panes to the new binary by live
    handoff. A running FleetDeck server is handed off by its own CLI. With
    `--from-herdr`, a running `herdr` server of this fork from before the
    rename is handed off by `herdr`'s CLI, once the installer has checked
    that `herdr` is the fork's build (an upstream Herdr is refused), and its
    panes keep running under FleetDeck's directories. Afterwards, attach
    with `agent-fabric-fleetdeck` and run `fleet-deck restart`. Agents moved
    from `herdr` report state through their hooks again only once each is
    restarted under FleetDeck; keep `herdr` installed until then.
  - It never stops a server or a pane. A refused or failed handoff leaves the
    old server and every pane as they were.

`fabric-deck` is the controller itself; `fleet-deck` starts it. Run in a
terminal by hand, it still refuses to run beside another deck.

## Keys

Every pane runs a harness, so every key combination reaches it as typed:
ctrl+c, ctrl+v, ctrl+z, esc, PageUp and PageDown included, whether or not
something is selected or on the clipboard. FleetDeck keeps only these:

| key | FleetDeck's action |
|---|---|
| **ctrl+6** | the prefix: FleetDeck's commands are ctrl+6 then a key (`ctrl+6 q` detaches; the `prefix+f/a/p` keys in Views: `ctrl+6 a` turns an agent's tab between its harness and its agent screen); ctrl+6 twice sends ctrl+6 to the pane. A legacy terminal sends it as ctrl+^ (0x1e), which works too. |
| **ctrl+alt+c** | copies the selection |
| **ctrl+alt+p** | pastes the clipboard's text into the pane |
| **cmd+c / cmd+v** | copy (any system) and paste (macOS), where the terminal forwards cmd |
| **alt+PageUp / alt+PageDown** | scroll FleetDeck's scrollback, when the pane is on its main screen with no mouse reporting (otherwise they reach the pane) |
| the **mouse** | selection, menus and scrolling |

**Copying and pasting.**
- A mouse selection is copied as soon as the button is released, and stays
  highlighted until you click or type. ctrl+alt+c copies it again. The
  right-click menu has Copy and Paste.
- `ctrl+6 [` enters copy mode, to select and copy with the keyboard.
- ctrl+alt+p pastes, and so does the terminal's own paste (ctrl+shift+v in
  ptyxis, which Qubes' clipboard also uses). Either arrives as a paste in the
  pane. ctrl+v goes to the harness, which pastes itself (Claude Code reads an
  image from the clipboard).
- To scroll, use alt+PageUp/PageDown or the mouse wheel.
- `[ui] clipboard_shortcuts = false` gives ctrl+alt+p to the pane as well,
  and ctrl+alt+c unless `copy_on_select = false` (then it is the only key
  that copies a kept selection). A FleetDeck binding configured on either key
  wins over it.

**Why these keys.** Each was checked on 2026-10-10 against what the
harnesses bind, and against what the owner's desktop and terminal keep for
themselves (FleetDeck never receives those).
- **Claude Code:** its default keybindings in every context, chords by their
  first key, and its reserved keys (code.claude.com/docs/en/keybindings).
- **Codex CLI:** its built-in TUI keymap (openai/codex
  `codex-rs/tui/src/keymap.rs` at 806d9732). It binds ctrl+alt+v to paste an
  image, which is why FleetDeck's paste is ctrl+alt+p.
- **A plain shell:** bash's emacs keymap (`bind -p`), with its ESC-ctrl
  bindings counted as ctrl+alt (a legacy terminal sends ctrl+alt+x as ESC
  ctrl+x), and the tty's control characters (`stty -a`).
- **The desktop:**
  - dom0's Xfce: ctrl+alt+l and ctrl+alt+Escape;
  - ptyxis: alt+digits, alt+comma, ctrl(+shift)+PageUp/PageDown and
    ctrl+shift+c/v;
  - the Qubes clipboard: ctrl+shift+c/v.

Upstream's prefix, ctrl+b, is Claude Code's "background the task", and
Codex's and readline's backward-char. Upstream's plain PageUp/PageDown
scrolling, and this fork's earlier ctrl+c/ctrl+v copy and paste (60764f3f),
took keys every harness uses.

`src/client/shell/tests/harness_keys.rs` pins all of it:
- **The lists.** Each harness's keys and the desktop's are written there. The
  prefix, every default direct binding and FleetDeck's own keys are checked
  against them, and so are the `prefix+f/a/p` keys below.
- **Byte for byte.** Through FleetDeck's real input path, the keys a harness uses
  reach the pane exactly as typed, from a legacy terminal and from a kitty
  terminal. ctrl+c still does with a visible selection, and ctrl+v with text
  on the clipboard.
- **FleetDeck's own keys** never reach the pane.
- **ctrl+^.** A binding to it is refused beside the ctrl+6 prefix, since a
  legacy terminal sends both as one byte.

A `keys.prefix` in FleetDeck's config replaces ctrl+6; `fleet-deck` says when it
is one the check does not cover.

## Restore

When the deck starts, and whenever FleetDeck's server comes back after being
lost or replaced, every placed account gets its tab: every login the hosts
registry's `placement` names, on any host, but the deck's own login, a
login `--exclude` names, and one `kinds` marks `human` (agent-fabric
ADR-044). The registry is `runtime/hosts/registry.json` of the
checkout the role catalogue is read from, by default the operator
repository (`--registry` names another). `moveto --list` still gives an account's role and is the
way into an account of this host; a login it lists that the registry
places nowhere gets no tab, said once in the deck's log, and a login
placed on this host that it does not list gets none either, as before.
The account list is read again every
60 s and the tab map every 10 s: `moveto --list` runs a sudo per account,
and at the map's pace it was most of the controller's CPU. So an account
placed, removed or bound while the deck runs is seen within 60 s, and a
placed one gets its tab then. One whose restore failed part-way is
restored again whole within 10 s, and is followed in nothing until then.
A failed list read (a registry that cannot be read, has no placement or
places no agent, or a failing `moveto --list`) is said, the list read
last is kept, and it is tried again at the next map read: the list is
never read as empty.
- **An account of another host.** Its tab is in a workspace named after
  its host, whatever its role. The deck asks `moveto <login> --print`
  at each list read; while that does not answer `via: ssh` (today's moveto
  enters only accounts of this host), the tab holds one pane, the agent's
  screen, with no shell, and the deck's log says once that moveto cannot
  enter it yet. Once moveto answers `via: ssh` (it reaches that host's
  pinned sshd, agent-fabric ADR-048), that tab is closed and a whole one
  made, entered by the same moveto words as any other; a whole tab is
  never taken back to the screen alone. Its state records are taken
  from the host the registry places it on, never a same-named account's
  of this host. This host is the one `fabric-whoami` names; a name
  neither the registry's `hosts` nor its placement knows is said once,
  and then the accounts `moveto --list` shows are this host's. `fleet-deck start --auto` and
  `stop --all` read the same list, from the registry of their `--catalog`.
- **The tab.** A missing tab is created. On a host's first setup the role
  catalogue's group seeds the workspace; afterwards a new account goes to
  its group's workspace if one still exists, else to `New`. An account
  whose role is not bound yet (`moveto --list` shows `-`) gets no tab until
  it is, so its tab is made once, in its role's workspace, rather than in
  `New` and moved later (a FleetDeck from before tab move could not move it
  at all). The deck's log says so once. One that waited
  through the host's first setup is seeded as on first setup once bound.
  At a restore, an account's tab in `New` whose role's workspace exists is
  moved there with its panes running (`agent-fabric-fleetdeck tab move`); a
  tab a person put in any other workspace stays. A FleetDeck without tab
  move leaves it in `New`, said once in the deck's log.
- **A milestone-1 tab** (one unlabelled pane) keeps that pane as the
  harness and gains the shell, status and agent panes. A tab from before
  the agent pane gains one below its status pane.
- **A tab split by hand** with no `harness` pane is left alone, and the
  deck says so once.
- **The harness is the pane shown** after each restore of a tab of exactly
  the four panes: zoomed in its tab without switching to it (`pane zoom
  --in-tab`, FleetDeck's `pane.zoom_in_tab`), so a restore never takes the
  person through the tabs. Once a tab per run of restores: a restore retried
  for one account leaves its tab on the pane the person picked. If the zoom
  fails (a FleetDeck without that method, say), the tab shows every pane and
  the deck's log says why, once for each reason.
- **The shell and status panes** are started once their shell is at its
  prompt, since a pane just created may still be running the operator's
  rc file. One still busy after 120 s is said once, and started whenever
  it reaches its prompt. One already running this account's moveto is
  left as it is. By default (see Every tab or the focused one) both
  hold their ssh only while their tab is the server's focused tab (the
  focused workspace's active tab, read at each look, every 2 s; with several clients attached, a tab another client shows is
  paused): when the tab loses focus the deck hangs up their moveto, as
  closing the pane would, and types `paused: tab not focused` at the
  shell it leaves, trying again at each look until herdr answers and the
  hang-up is taken; when the tab is focused again, the line at its
  prompt is cleared (`ctrl+u`, so a half-typed command is dropped, never
  run) and they are started again. So a shell pane's work ends with the
  focus. The harness pane is touched by focus only in attach mode (see
  Attach). No pane holding this account's `moveto --wait` or `--resume`
  is hung up, with or without `--attach`, since its hang-up would end the
  agent; a moveto the deck typed less than 5 s ago that the shell has not
  started yet is waited for, and hung up once it runs, so nothing is
  typed after it. A pane running
  anything but this account's moveto or a bare shell is left as it is (a
  bare shell is the deck's, as at a restore: its moveto starts there when
  the tab is focused). Focus herdr cannot
  report, or no workspace focused, changes nothing.
- **The agent pane** is started the same way, with the agent's screen
  typed at the operator's prompt there; FleetDeck restores the pane as a
  shell, never its program. One already showing this account's screen is
  left as it is, and nothing is typed into one running anything else. As
  a screen turns focus reporting on, herdr answers with the focus its
  viewers really give the pane: in when some client whose terminal has
  focus shows it, out otherwise. So a screen started where a person is
  looking, or picked while it was starting, is live at once, and one
  nobody watches fetches nothing. The deck never tells a screen it starts
  a focus it can only infer: the pane list's focus is the server's default
  target, which may be no one's once the last client has detached. Under
  a herdr server older than that answer, such a screen says "press a key
  to go live" and fetches at that key; `prefix+a` waits for the screen
  instead, and so it is live at once there too. A screen seen
  running that has ended is started again at the next map read (10 s),
  once for each end.
- **A harness pane running this account's moveto** is classified and
  never touched.
- **Any other harness pane** waits until it is at the operator's prompt,
  and 5 s for the stream. That covers a bare pane, one just created, or
  one still busy (said once after 120 s; it never gets `--wait` in place
  of the decision). Then:
  - if a session runs on the account now, it gets a plain `moveto`
    shell, so an Enter there cannot start a second session;
  - if the account's session was running before the restart and none
    runs now, it gets `--resume`;
  - otherwise, or with no fresh record within 120 s, it gets `--wait`.

## What a person sees

The deck reports each harness pane into FleetDeck's agent panel as the agent
`claude` from the source `fabric`. FleetDeck's default agent row shows the
agent's name, so the deck's word goes in its place, and FleetDeck's own
`claude` comes back while a harness runs.

| state | FleetDeck state (icon, notifications) | the row reads |
|---|---|---|
| a harness runs in the pane | the session's: `working` or `idle` | `claude` |
| a harness runs, and its session waits on a person | `blocked` | why: `permission` or `question`; `needs you` where the session does not say |
| waiting for Enter | `idle` | `dormant` |
| the account's shell after a session ended here | `idle` | `shell` |
| a `--resume` the deck started, no harness yet | `working` | `restoring` |
| a `--resume` that produced no harness, or a moveto that ended at once twice | `blocked` | `failed` |
| moveto has no `--wait` yet, so the harness pane is left at the operator's shell | `unknown` | `unknown` |
| something other than this account's moveto holds the harness pane | `unknown` | `unknown` |
| a session runs on the account, not in this pane | `unknown` | `running elsewhere` |
| the account's record is older than two heartbeats, or says the account cannot read its session state (`state: unknown`) | `unknown` | `stale` |
| the same, while a harness runs and the account's newest record that lists sessions (ctl keeps them on a row it marks unknown) has one blocked: a person may still be wanted. A record that was already the account's newest when the deck last saw the pane without a harness belongs to an earlier session and does not count, unless a newer record arrives while the harness runs; for a harness already running when the deck started, any record counts | `blocked` | `stale` |

The same words are set as FleetDeck state labels, for a sidebar layout that
shows `state_text`. FleetDeck shows an `idle` the person has not looked at as
`done`, so the word is set for both. The deck's log prints one line per
change.

Each harness pane also carries the metadata token `account=<login>`, so
FleetDeck can tell the accounts apart although every pane reports as
`claude`: `[ui.sound.accounts."<login>"]` in FleetDeck's config gives an
account its own sound per state transition (see the Sound section of the
configuration docs). Sounds follow the FleetDeck state column above, the
deck's own states included: a `--resume` that fails (`working ->
blocked`) sounds as any agent that needs attention does.

## What the deck observes, and never does

- **moveto in the pane** comes from FleetDeck's `pane process-info`. The
  pane's foreground is moveto's `sudo … enter <dir> <title> [mode]`
  hand-off, or the operator's bare shell once moveto ended. A bare shell
  is its own foreground process group (`foreground_process_group_id ==
  shell_pid`).
- **A harness in the pane** is a `claude` process, or agent-fabric's
  `launch.py`, among the descendants of that `sudo`.
  - sudo runs the account in a pty of its own (`use_pty`), so the harness
    is never in the pane's foreground. The deck walks `/proc/<pid>/stat`
    parent links instead, and reads only `stat`, plus `cmdline` of those
    descendants.
  - This was measured live on develop-qzapp (GZCoord seq 22145); `/proc`
    is mounted without `hidepid`.
- **A pane entered over ssh** (`moveto --via ssh`, agent-fabric ADR-048)
  is the account's when its foreground is `ssh` connecting as the account
  with one of the forced command's four words as the whole remote command:
  `--wait`, `--watch`, `--resume`, or `shell` (plain). The argv is read as
  OpenSSH reads it: the user is the first one set, by `-l`, `-o User=` or
  `<login>@`; options after the destination are ssh's too, so a word that
  starts with `-` must follow `--` (`ssh <login>@<host> -- --wait`). It is classified, followed and never typed into, like a
  sudo pane.
  - sshd starts the account's session, so its harness is no descendant of
    the pane's `ssh`. The connection links them: the deck reads the local
    end (address and port) of each established TCP socket of the pane's
    own `ssh` (`/proc/<pid>/fd` and that process's `net/tcp`, `net/tcp6`;
    the process is the operator's), and enter-ssh records sshd's view of
    the same end, `SSH_CLIENT`, which the stream carries as a session's
    `ssh_client`. An IPv4-mapped IPv6 address compares as its IPv4 form.
  - A harness runs in the pane when a live session of the account carries
    one of those ends. Otherwise the pane is a sudo pane with no harness:
    `running elsewhere` while the account has a live session, idle when
    it has none.
  - A session whose ssh connected before enter-ssh recorded `ssh_client`
    carries no end. When no session of the account's record, live or
    over, carries one, exactly one is live, and only one tab bears the
    account's login, that session is taken as the pane's. A session that
    was never entered over ssh (a sudo or local start) then also shows as
    running there; an Enter there is still refused by `fabric-resume`.
    Any `ssh_client` in the record, a second live session or a second tab
    of the login leaves the pane to the match above.
  - When the deck reads no end (a ProxyJump or ProxyCommand ssh talks
    through a pipe, a ControlMaster client through a unix socket, and an
    ssh still connecting has no established socket), nothing links the
    pane to a session, and the account's live session is taken as the
    pane's: a session started elsewhere then shows as running there, and
    an Enter there is still refused by `fabric-resume`. A stale record
    changes nothing.
- **The account's sessions** come from `fabric-ctl all states --follow
  --json`: this host's records, and an account of another host's from the
  host the registry places it on. The stream is restarted after 1, 2,
  5, 10, 30, then 60 s.
- **FleetDeck's server instance** is the pid at the socket's other end
  (`SO_PEERCRED`) plus that process's start ticks.
  - The socket is the one the deck's FleetDeck commands reach, in FleetDeck's
    own order: `HERDR_SOCKET_PATH`, else the session `HERDR_SESSION`
    names, else the default session, each as `agent-fabric-fleetdeck session list --json`
    reports it. Inside a pane that a Herdr server started, the `HERDR_*`
    variables name that server and are ignored, as the binary ignores
    them (`docs/fleetdeck/IDENTITY.md`).
  - A different or unreadable instance is a loss of FleetDeck, and its next
    answer is a restore.
  - A failing account list (`moveto --list`, the hosts registry) is not
    a loss: the last tab map stays.
- **What the deck does to panes:** it starts a fixed `moveto <account>
  [--wait|--resume|--watch]` only in the operator's own bare shell. While
  moveto runs, it never types into a pane, sends a key or closes one. A
  pane a person closes stays closed until the next restore. A tab moved to
  another workspace, by the deck or anyone else, gets new pane ids and is
  still the account's: the next map read follows its harness there as it
  was, typing and zooming nothing. While a second tab carries the same
  login, the deck takes no tab for a moved one; which is the account's is
  the operator's to sort out.
- **A safeguard stop** is shown, never recovered by the deck. When an idle
  session's screen ends on Claude Code's own error for a turn the model's
  safeguards refused (both `API Error` and `safeguards flagged` in the
  last turn above the prompt box) for 60 s, the harness pane shows
  `blocked`, worded `safeguard stop`, so herdr's red and sound reach you.
  The deck logs the stop once and reports it once, as a GZCoord INFO to
  fabric-coordinator naming the agent and the time, never the refused
  text. It reads an idle pane's screen at most every 15 s, and nothing
  while the session works. A new stop, after the session moved on, is
  said and reported again. The stop hands the turn to a person by design:
  look at the screen, then answer it there.
- **A pane the deck stops following** gives back what the deck set: the
  agent row, the displayed name and the state labels. That covers a pane
  whose account left the account list, and one whose tab or label changed.
- **What the deck never does:** it never retries a failed `--resume`. One
  Enter in the re-armed `--wait` pane does that.
- **A moveto that keeps failing:** when a moveto the deck started ends
  within 15 s with no harness, twice in a row, the deck stops starting it.
  The row reads `failed`, the deck says so, and the pane's last lines say
  why. A person who starts moveto in that pane is followed again, and so
  is a restore.

Until agent-fabric's activation PR puts `--wait`, `--watch` and
`fabric-resume`'s second-session refusal on main, `moveto --help` does not
list them. The deck then arms no pane with them, says so once, and shows
those harness panes as FleetDeck's `unknown`.

## Attach

When `moveto --help` lists `--attach`, the account's harness runs in a
terminal server of the account's own, a user unit outside the deck
(agent-fabric's part of j167: the unit, enter-ssh's `attach` word and
moveto `--attach`). The deck's harness pane only attaches to it, and
connects only while its tab is focused, like the shell and status panes
(every tab's stays connected with `tabs = "all"`, see Every tab or the
focused one).
Ending the attach (a lost focus, a dropped ssh, a deck restart) ends no
agent. Until moveto lists `--attach`, everything above holds unchanged.

- **Focus.** The focused tab's harness pane runs `moveto <account>
  --attach` at the operator's bare shell. A tab that loses focus has the
  attach hung up and shows `detached: tab not focused; the agent keeps
  running`. An attach that ends while its tab is focused is started again.
  One that ends within 15 s twice in a row is not, until the tab is
  focused again, and the deck says so.
- **What the row shows** is the account's stream, focused or not: no
  process under the pane is the harness. A session up is the harness
  running, none is `dormant`, and a stale record is `stale`.
- **A restore** takes no `--resume` decision: whether the agent resumes is
  the unit's. A pane that still holds a harness of its own, entered
  before the unit, is followed and shown as before, and is never hung up,
  by focus or by `stop --all`, until it ends.
- **`start --auto`** attaches each account itself, for its activation
  only, at most twice per boot. It presses the Enter at the
  prompt the attach shows, as above, and hangs up the attach once the
  account's session is seen up and its tab is not focused, looking at
  the focus again just before the hang-up and before the line. An account
  that does not come up keeps its attach open, so its pane shows why, and
  is reported as skipped or not up. The focused tab's attach is kept.
  While the boot runs the controller types nothing into the harness pane
  of an account that is not up, neither an attach nor a line, so only the
  boot types there. An account whose session is already up the boot
  leaves alone, so its focused tab attaches as ever. Once the boot ends,
  the controller attaches the focused tab as before; an attach the boot
  left open stays open until its tab has been focused and left. The two
  are separate processes that read the stream at different moments, so
  each types a line at a harness pane's shell only under one lock of the
  operator's, looking at the shell (and the boot at the focus) again
  there; whoever typed an attach holds the lock until it runs (up to
  5 s), and the other then types nothing. The boot's Enter is pressed at
  the prompt its own attach shows, never at a shell.
- **`stop --all`** never hangs up an attach: that ends no session. The
  harness sessions are stopped through their units
  (`fabric-ctl all harness-stop`, step 4 above). Where that fails, or
  fabric-ctl has no `harness-stop`, the deck names the sessions left
  running in their accounts' own servers apart from any the stream may
  still show after their end.
- **Limits.** A safeguard stop is read from the pane's screen, so it is
  seen only while that tab is attached.

## Every tab or the focused one

One setting in FleetDeck's `config.toml` picks whether only the focused
account tab stays connected, as above, or every one does:

```toml
[fleet_deck]
tabs = "focus"   # the default; "all" keeps every account tab connected
```

- **`"focus"`** is everything above: an unfocused tab's shell and status
  panes are hung up and say `paused: tab not focused`, and in attach mode
  its harness pane is detached and says `detached: tab not focused; the
  agent keeps running`.
- **`"all"`** connects every activated account's shell, status and harness
  panes and keeps them connected: a focus change hangs up nothing and
  types no paused or detached line. An attach that ends is started again
  in any tab, as in a focused one, the 15 s halt included; a shell or
  status pane whose moveto ended (a dropped ssh, an `exit`) is connected
  again at the next map read, a line half-typed at its prompt dropped
  first. In attach mode the harness pane attaches;
  without `--attach` in moveto it runs the session in the pane, as before
  attach mode. `start --auto` then leaves every attach it opened open.
  Nothing depends on the host: an account reached over ssh on another
  host is kept as one on this one.
- **A running deck** takes a change at its next map read (every 10 s), so
  no deck or agent is restarted. To `"all"`: every paused pane is
  connected again, its paused line cleared first. Back to `"focus"`: the
  next look is as the deck's first, and every tab but the focused one is
  paused. The harness sessions live in the accounts' own servers either
  way.
- **A value that is neither word**, or a file that does not parse, is
  read as `"focus"`; the deck's log says why, once, and
  `agent-fabric-fleetdeck config check` names the value. The server itself
  reads none of `[fleet_deck]`.

## What the deck keeps

`$XDG_STATE_HOME/fabric-deck/before.json` (mode 0600) holds, per placed
account, whether its session was running. It is read only at a restore,
to decide `--resume`.
- **A rise** is written at once.
- **A fall** is written only once FleetDeck has visibly stayed up. That takes
  an answer from the same server instance as the last answer before the
  fall, at least 5 s after it. A fall seen around a loss of FleetDeck never
  settles, so a session that died with FleetDeck is resumed.
- **A fall still pending when the deck stops** is kept with its server
  instance. At the next start it settles only if that same server is
  still running.
- **An account that leaves the account list** is dropped at the next write.

## Views

`fabric-view` shows what the fleet does, as a fleet and per agent, in
FleetDeck plugin panes (`herdr-plugin.toml`, plugin `fabric.fleet`). Its data
is agent-fabric's `tools/fabric/fleet.py`, imported from the agent-fabric
checkout and never copied (agent-fabric ADR-046). The checkout is
`AGENT_FABRIC_ROOT`, else the one the installed `fabric-ctl` links into.

```sh
agent-fabric-fleetdeck plugin link <this checkout>/fleet-deck   # once, on the operator's login
```

and, in FleetDeck's `config.toml`, the keys:

```toml
[[keys.command]]
key = "prefix+f"
type = "plugin_action"
command = "fabric.fleet.board"
description = "fleet board"

[[keys.command]]
key = "prefix+a"
type = "plugin_action"
command = "fabric.fleet.agent"
description = "this agent"

[[keys.command]]
key = "prefix+p"
type = "plugin_action"
command = "fabric.fleet.prs"
description = "pull requests in flight"
```

`prefix+t` (`fabric.fleet.shell`) opens, from a job's detail, a new split
running the job's account's own shell (`moveto <account>`, in its
`~/projects`), with the job's worktree path printed above the prompt to
`cd` into. Where it opens nothing, a herdr notice says why and what to
do. Those notices are herdr toasts, which herdr drops while
`ui.toast.delivery` is off (its default), so the key is bound by

```sh
fleet-deck/fabric-view bind-shell-key            # says whether it can be bound here
fleet-deck/fabric-view bind-shell-key --write    # binds it, then reload-config
```

which binds it only where `ui.toast.delivery = "herdr"` is already set,
and never changes that setting. How the view hands the job to the action
is agent-fabric ADR-046 section 5 rule 4 and `job_shell.py`.

The deck opens the board as a tab of its own, labelled `fleet`, in the
first workspace, unless one exists anywhere (`--no-fleet-tab` turns this
off). Like an account's pane, a fleet tab a person closes stays closed
until the next restore. FleetDeck's session restore brings a tab back by its
label but not a plugin pane's program: a `fleet` tab whose one pane is a
bare shell in the plugin's own directory (`fleet-deck/`, where FleetDeck
restores it) is the deck's, closed and replaced by the board. A pane whose
program has not started yet is looked at again at the next map read. A
`fleet` tab running anything else, or a shell elsewhere, is a person's,
left alone and said once.
Without the plugin linked, the deck says so once and restores the
account tabs as before.

| view | opens as | shows |
|---|---|---|
| **board** | the `fleet` tab | one row per placed agent, who needs you first: state, whether it needs you (and why, and for how long), what it waits on otherwise, current job, closed/working jobs, delivered jobs (handed over, waiting on someone else's merge; the first column a narrow board drops), RSS, CPU, tokens over 7 days, the 5-hour usage window, open PR; each host's memory and memory pressure below |
| **compare** | `c` in the fleet tab | one bar per agent for one metric: RSS, CPU, swap, tokens over 7 days, jobs done, working jobs, delivered jobs; largest first, scaled to the largest, labelled "operational, not a score" |
| **plan** | `p` in the fleet tab | each plan the coordinator keeps (agent-fabric ADR-047): its steps on a board by state (to do, queued, doing, delivered, done, and any other state), and a Gantt below |
| **PRs** | a popup (`fabric.fleet.prs`), or `P` in the fleet tab | in-flight pull requests by owner, each with its repository, title, work and fix commits, checks, review, armed, and the gate's verdict |
| **agent** | the account tab's agent pane, shown by `prefix+a` (`fabric.fleet.agent`); an overlay over a tab without that pane; or Enter on a board row | state, role, project, session, what it waits on; attention: whether it needs you and since when, its blocked and queued jobs, its context in use and whether output is landing, whether its inbox watch runs; resources, with a sparkline of the samples taken while open; working, delivered and closed jobs with their times; its PRs; tokens over 7 days; usage windows |

- **Keys.** ↑/↓ (or j/k), PgUp/PgDn, Home/End move. Enter on the board opens
  that agent, and Esc goes back to the board. In the fleet tab, `b`, `c`,
  `p` and `P` switch between board, compare, plan and PRs, and Esc leaves
  PRs for the screen it was opened from. In compare, ←/→ (or h/l, Tab)
  and 1-7 choose the metric; the chosen one is bracketed in the footer.
  `r` refetches the screen's sections once, and in the agent view makes
  each job row's worktree ask due, so the rows in sight are asked again
  at once. `q` closes the pane, as does
  Esc on an overlay or the popup. On the board, `n` and `N` jump to the
  next and the previous agent that needs you, `s` switches between the
  needs-you order and the registry's, and `v` between the full board and a
  compact one (agent, needs you, current job). `?` on every screen lists
  every key that screen takes, one a line, with what it does now (`s` and
  `v` say what they switch to); any key closes the list and does only
  that, so `q` or Esc pressed to leave it never closes the pane. The
  footer names a screen's four most used keys and `? keys`, on one line.
- **Job rows.** In the agent view, one row of its Working, Delivered and
  Closed jobs is selected, marked `>`: the first one at open. ↑/↓ (or
  k/j) move between job rows and the view follows; PgUp/PgDn and
  Home/End still scroll and leave the selection where it is. Once a page
  key has scrolled it out of sight, ↓ takes the first job row in sight
  and ↑ the last, so the view never jumps back to it; with no job row in
  sight, and past the first or the last one, the arrows scroll a line.
  The selection is the job: it follows a job that moves section at a
  refresh, and a job that leaves the lists hands it to the row now at
  its place. With no job row, the arrows scroll as on every screen.
  A Working or Delivered row has a dim second line, `branch <name> ·
  worktree <state>`: the state is `clean`, `dirty N changed` (`dirty`
  alone where `changed` is absent or not a positive whole number), or `missing`; `…` while its ask is
  out, and `?` where the ask failed, was refused or ran out its wait,
  or where the job's id is not a job id (`j<n>`), so it is never asked.
  `-` is none on record: `branch -` for a job that records no branch,
  `worktree -` for one that records no worktree, which is never asked.
  It has no PR term until jobs and PRs are joined. On a narrow pane the
  branch is cut from its start, `branch …<end>`, then the worktree term
  goes and the line ends ` · …`. The pane starts one
  `fabric-ctl <login> worktree <jN>` per job row in sight that records a
  worktree, all at once, and asks again once an answer is older than
  fleet.py's `worktrees` TTL, only while the pane is focused. A reading
  shown with a state counts toward the status line's oldest value, and
  the row it comes from is asked again with the rows in sight.
- **Job detail.** Enter on a job row in sight opens its detail in the
  same pane, the nine sections `snapshot job` prints, its title lines
  kept at the top while the sections scroll; its age is that of the two
  job lists. Esc or Backspace goes back one level, to the agent view
  with that job selected, wherever it now is, on the board's agent view,
  the overlay and the account tab's agent pane alike; there the agent
  view keeps today's keys. `q` closes the pane at any depth, except in
  the account tab's agent pane, where it does nothing. A refresh, `?` or
  a pause keeps the detail and its scroll. While a job's detail is the
  pane's screen, the view keeps item D's hand-over for its pane
  (`job_shell.py`: `$XDG_RUNTIME_DIR/fabric-fleet/selection/<HERDR_PANE_ID>.json`,
  the login and the job), writes it again whenever the pane gains focus,
  and removes it when it goes back and when it ends. It calls no herdr
  socket for it: the key that reads it is herdr's.
- **The agent pane.** In an agent's tab, `prefix+a` (`ctrl+6 a`) shows
  the agent's screen, as `ctrl+6` F4 or a click on `agent` in the second
  row does, and `prefix+a` again shows the harness. The difference: a row
  pick only shows the pane, and an ended screen is started again by the
  deck at its next map read, where `prefix+a` starts it at once. Only the shown pane and
  the focus change: the harness's session runs on in its pane, and no second
  screen is ever opened. The screen fetches nothing until it is first
  focused, then refreshes only while focused, as every view: a deck start
  does not read the fleet once per tab. While it is not the focused pane it
  rests: it draws only `paused: pane not focused`, and wakes on a focus
  report or a key rather than four times a second. In a tab shown one pane
  at a time it is seen only when it is the focused pane; a tab that shows
  every pane shows the line while another pane of it has focus. A pane cannot call FleetDeck's
  socket (`outside_panes`), so the screen cannot leave itself: `q` and Esc
  do nothing there, and its footer names the chord. If its view has ended,
  `prefix+a` starts it again before showing it. In a tab with no agent
  pane (the deck has not restored it yet), `prefix+a` opens the overlay.
- **Needs you.** fleet.py's `attention` (agent-fabric `tools/fabric/fleet.py`),
  told in the view from the `states` and `jobs` records it already reads,
  with fleet.py's own reader: never fetched on its own. A session that waits
  on a person reads `permission`, `question`, or `needs you` where it does
  not say, with how long; an open job blocked on the owner (its own words,
  `blocked_on`, name the owner) reads `owner`, how long and those words.
  Only these two are counted in "n of N need you" and reached by `n`/`N`.
  A job waiting on anyone else is not in this column.
  The order is who needs you, then an idle agent with no inbox watch,
  then who cannot be told, then the rest; the longest waiting first.
- **Waiting on.** Each agent's longest-blocked job that waits on someone
  else: how long and its blocker, in the agent's own words (text only).
  A job whose checkable blockers all passed (fabric-jobs' `cleared`) reads
  `cleared: <blocker>`: the agent's to move on, not a wait. A job blocked
  on the owner is under needs you, unless it is cleared. What fleet.py could not tell is unknown (`?`, its
  why in the footer), never "nothing waits": the title counts it. In the
  agent view a context share or output activity not reported reads unknown,
  never 0 or quiet. Every colour (magenta for needs you, cyan for waiting)
  has its word beside it.
- **No inbox watch.** An agent whose session is idle, that nothing else
  has asked for the person, and whose account has run no `gzcoord-inbox`
  watch (as fleet.py's `inbox_watch` reports it) for 2 minutes or more reads
  `inbox off` and how long, in cyan, after who waits and before who cannot
  be told; the title counts it. It reads no message until a person wakes
  it: the deck types nothing into a session. The fact is fleet.py's proc
  `inbox_watch`; while fleet.py does not report it, every watch is unknown
  and nothing is flagged. The 2 minutes count from the first proc read
  this view fetched that found the watch missing, never from fleet.py's
  cache; a stale session state is not idle.
- **Compare.** A value that was not read has no bar and reads `…` or `?`,
  and is listed after the rest; the footer says why. "Jobs done" counts
  jobs closed as done, never dropped: fleet.py's `done_total`. Without
  it, the list of closed jobs is counted only when it is the whole list.
- **Plan.** A step's state is its job's (ADR-047). Each Gantt row is the
  step's id, owner, title and what it waits for (`⇠s1,s2`). A bar from the
  job's log (first active to last done, dropped or delivered; to now while
  running) is solid. A step with no time recorded is drawn hollow and
  marked `est`: it is placed after what it waits for, or at now, for its
  `est_days`, else one day. The `│` column is now. fabric-plan reads the
  plan files of the login it runs as, so on any login but the
  coordinator's the view says `no plans kept by <login>`.
- **PRs.** fleet.py reads fabric-pr gate in agent-fabric's checkout only,
  and the popup says so. A pushed branch without a PR is counted under its
  owner, not listed. A PR whose owner is no placed account is listed apart.
  A gate or GitHub that did not answer is said beside the owner. A
  fleet.py that does not list PRs of unplaced owners is said so.
- **The agent.** The overlay is that of the tab it was opened from: the
  deck labels an agent's tab with its login, and the view reads the label
  from `HERDR_PLUGIN_CONTEXT_JSON`. On any other tab it says so.
- **On demand.** At open, a view draws fleet.py's cache as it is, saying
  how old it is, and fetches. While the pane has focus (terminal focus
  reporting, DECSET 1004), it fetches each section again once that section's
  time to live has passed: 5 s for proc and states, up to 600 s for tokens
  (fleet.py's cost classes). When focus leaves, nothing new is fetched,
  and the status line leads with `PAUSED` and the oldest value's age,
  then the title, then how to go live: a board 13 hours old once read
  as the fleet now. A fetch already running finishes,
  since fleet.py bounds every source.
- **Focus starts unknown.** A view counts as focused from the first
  focus-in or key, and until then it stays at its open-time fetch, saying
  `press a key to go live`. FleetDeck answers the view's focus reporting
  with its real focus at once, so the wait lasts only while nobody is
  looking; a server older than that answer reports focus changes only,
  and there the words stay until a key. A view opened by its action (the
  keys above) is opened focused and starts live.
- **One cause, said once.** When the same refusal fails two or more
  sections (the same cause once the names of the layers that passed it on,
  such as `op:jobs: fabric-ctl jobs: fabric-ctl: `, are stripped), a
  banner under the title lines says it whole, starting `not read:`, with
  the sections it blocks and, for a login that is not a host operator,
  what to do. A banner wraps in three lines; past three, its sections
  become their count (`It blocks 4 sections`), and on a narrower pane it
  takes the lines it needs: the cause and the remedy are never cut, and a
  word wider than the pane is broken after its last `/` that fits. On a
  pane too short for two banners and a body of three lines, one is drawn
  and the other counted; too short for one, it is drawn as the body's
  first lines and scrolls with it. Each section it blocks then reads `not
  read (see top)`: the board's footer and host lines, and the agent view's
  sections. The board is the exception: it scrolls by its selection, so it
  draws a banner only above its header, two where they leave three rows,
  else one, else none, and with none on screen its footer and host lines
  read `not read (Enter on an agent says why)`. Those pointers are never
  cut: the `?` line names its sections, then counts them, then drops them,
  then wraps at its spaces, and the `? also not read` line naming what the
  footer has no room for does the same. A host line keeps its host whole
  and wraps at its spaces; a board short of room draws all of a host's
  lines or none. A board too short for all of that and one row gives
  way, each part whole, in this order: the notice; the `?` lines of one
  cause, to the `? also not read` line; the host lines past the first;
  that line; the first host line; the header; and last the `?` line that
  points. A second row is drawn only once all that stays fits. A pane
  too short for that line keeps one row: the spare line holds the
  header where it fits, else stays blank, so no row of `?` cells is
  added while no line says where their cause is. The `?` line that
  points and the `? also not read` line are drawn whole even past the
  footer's limit: a line of one cause never takes their place, which
  would leave a section named nowhere. A banner blocking one section
  always names it. At most two banners are drawn, the cause blocking most
  sections first; a third cause or more gets one line, `not read: <n> more
  causes also block …`, saying where each is said whole (under its first
  section in the agent view, Enter on an agent from the board, each host's
  block on Hosts). Wherever a why is drawn, the layer names are stripped
  the same way; the non-operator cause drops fabric-ctl's transport text
  and carries its remedy in place. A section whose source failed always
  has a line under its heading, and working jobs never read `none` when
  they were not read.
- **A cause's host.** `hostexec: <program> on <host>[ as <login>]: ` is
  a layer name too: the program and the login go, and the host stays
  part of the cause, so the same words from two hosts are two causes and
  one host's cause of two sections is a banner. Where a screen's title
  lines do not name that host (the board, Hosts, job detail once `@
  <host>` has left its title) the banner reads `not read on <host>:`;
  the agent view and a Hosts block's own lines draw no host. The board's
  footer gives one `?` line a section and cause, counting only that
  cause's agents, most first, with `on <host>` after the count when they
  share one (`? closed jobs not read for 29 agents on develop-qzapp: sudo:
  a password is required`); agents whose cause blocks two sections or
  more join the `see top` line instead. Past the footer's limit a section
  with a line shown is named `<section> (another cause)`. Compare's `?`
  lines count and split the same way. On Hosts, a cause no banner gives
  that leaves an Agents value at `?` is said under the Agents line:
  `Agents not read: <cause>. It blocks <sections>.`
- **Section words.** A why names a section by a word from its heading,
  never by fleet.py's identifier; a heading source's label (`op:jobs`,
  `proc-local`) is not a why and keeps it. The words are proposals for
  language-culture to finalise:

  | source | word |
  |---|---|
  | `states`, `presence` | session (said once) |
  | `attention` | attention; `needs you` on the board and Hosts |
  | `proc` | resources |
  | `jobs` | jobs |
  | `closed_jobs` | closed jobs |
  | `prs`, `prs_unplaced` | pull requests (said once) |
  | `tokens`, `usage`, `host` | tokens, usage, host |
  | `plans` | plans (the Plans screen's heading) |
  | `fabric`, `accounts`, `disk` | not drawn by any screen, so kept as the identifier (a question for ux-designer) |
- **The agent's title.** Line 1 is `<login> @ <host>`, then live, paused
  or snapshot and the oldest value's age. Line 2 is the role and the
  project of the agent's one active job; without exactly one, the
  session's project with why: `(no single active job)`, `(job names no
  project)`, `(jobs not read yet)` or `(jobs not read)`. On a narrow
  pane line 1 gives up, whole and in order, the paused hint, the reading
  tail and the long status words (`snapshot · 3 min ago`, `live · cached
  3 min ago`); then `@ <host>` moves below it, then the login, and line 1
  is the status words alone, cut only on a pane narrower than they are.
  What moved down, then the role and project, each go on the line before
  where they fit and on a new line where not; the project is cut first,
  then the role, never below two cells and `…`, and the reason is never
  cut. A login or host is cut only on a pane narrower than it alone, in
  its middle, keeping its last three cells (`accountant-ee-bl…-ou`). Job
  detail keeps the job id and state on line 1 longest: after the hint,
  the tail, the priority, the host and the long words, the login moves
  to line 2, then the state, then the job id. The deck never picks one
  of several jobs.
- **What a cell says.** `…` means not read yet. `?` means its section
  failed, and the board's footer says why, once per section and cause. A
  line wider than the pane ends in `…`, in the pane and in a snapshot
  alike. `-` means there is none. A value ending in `~` is stale:
  fleet.py's last good value, kept while a fresh read fails inside the
  section's stale window. The footer (board, compare), the owner's line
  (PRs) or the section (agent view) says whose, since when and why. The
  selected row is marked `>`, and every state is a word, never only a
  colour. `NO_COLOR` turns colour off.
- **Snapshot: how an agent reads the deck.** An agent never reads the
  owner's pane: it may be paused, it shows only what it scrolled to, and
  what is behind a key needs typing into it. Instead:

  ```sh
  fleet-deck snapshot board              # the fleet tab
  fleet-deck snapshot agent <login>      # Enter on that agent's row
  fleet-deck snapshot compare [--metric 1-7]
  fleet-deck snapshot plan
  fleet-deck snapshot prs
  fleet-deck snapshot hosts              # one block a host (no pane yet)
  fleet-deck snapshot job <login> <jN>   # Enter on that job in the agent view
  fleet-deck snapshot pr <repo>#<n>      # one PR's detail (no pane yet)
  ```

  `hosts` draws each host of the registry, in its order: memory and
  pressure, CPU load and the CPU slots held (`slots 1 of - held`: the host
  op sends no total yet), each disk (`WARN` at 90 % or more), the agents
  placed there, and the largest processes by login and program, never a
  command line. `job` draws the job's sections from its account's jobs
  op, and Branch and Worktree from the account's `worktree` op, asked
  for that job alone and waited for within fleet.py's `worktrees` wait
  (30 s): `none on record` where the job names none, `not read: <why>`
  where the ask failed. `agent` asks the same op for every Working and
  Delivered row that records a worktree, all at once, and draws each
  row's second line from its answer: `worktree ?` for one unanswered
  at that wait, `worktree …` for one still out when the snapshot's wait
  ends. A section empty because its source does not carry it says so
  once, then points back: `not kept: …` for what a closed job's list
  does not keep, `not sent yet: …` for an open job's creation time and
  PRs, and for its branch and worktree where the account's jobs op
  predates them. Its title lines
  give way as **The agent's title** above says for job detail. `pr`
  reads nothing yet: each section reads `not
  read: no PR detail reader yet`.

  Each fetches the view's sections once, as a pane does at open (each
  section's own TTL, fleet.py's cache within it), draws them with the
  pane's own renderer at `--width N` (default the terminal's, else 200),
  every row and the whole body, no row selected, and prints the text.
  The status line says `snapshot` where a pane says live or paused,
  beside the oldest value's age. A section still being read after 120 s
  is drawn `…` and named `reading` there. `fabric-view snapshot …` is
  the same command.
  - Exit 0 with the view on stdout. A section that failed alone is drawn
    as the pane draws it: `?`, and its why in the footer.
  - Exit 1, one line on stderr: the hosts registry or fleet.py cannot be
    read, or no section could.
  - Exit 2: usage (`job` without a `jN`, a `pr` that is no `REPO#N`), a
    login that is no placed agent, or a job that neither its open list nor
    its closed list holds.

  It opens no pane and calls no FleetDeck socket, so it runs inside a
  pane too. What it reads is what the login running it may read (next).
- **Who can read what.** fleet.py's `jobs`, `usage`, `host`, `tokens` and
  `accounts` sections answer only a host operator. The views are meant for
  the operator's login; on any other they show those sections as `?`,
  with fabric-ctl's refusal.
- **What a view never does.** It calls no FleetDeck socket: `outside_panes`
  refuses a pane's process. The overlay is opened by the plugin's action,
  which FleetDeck runs outside the panes. A view sends no signed action and
  reads no other source than fleet.py.
- **What it writes.** Nothing of its own; it runs Python with `-B`.
  - fleet.py, which it calls, keeps its shared cache under
    `$XDG_RUNTIME_DIR/fabric-fleet/` (ADR-046 rule 2).
  - fleet.py's `prs` section runs pr-gate, which fetches origin in the
    agent-fabric checkout (fleet.py's documented side effect): at open,
    on `r`, and every 120 s while focused.
  - Quitting while a fetch is writing can leave one of fleet.py's
    temporary files in that cache directory.

## Tests

`just fleet-deck-test` runs the state machine (`test_deck_tabs`) and the
deck against a fake FleetDeck, a fake `/proc` and a real Unix socket
(`test_fabric_deck`), without a server. It also runs both views' layout on
fixture records (`test_view_render`, `test_report_render`), the views' input,
navigation, refresh rule and data location (`test_fabric_view`), and each
view's snapshot through a fake fleet.py (`test_snapshot`).

The deck was also run against a real, isolated FleetDeck server, with
stand-ins for `moveto` and `fabric-ctl`. The `moveto` stand-in has the
same `sudo … enter` argv shape and a pty of its own for the account's
shell. The run covered:
- restore, with `--resume` and `--wait`;
- Enter;
- a session ending;
- a deck restart that re-armed nothing;
- a FleetDeck server restart that resumed only the session that died with
  it.

The rendered FleetDeck client was inspected on a private X display. The real
`moveto`, `fabric-resume` and the fleet's stream have not been run with
it.
