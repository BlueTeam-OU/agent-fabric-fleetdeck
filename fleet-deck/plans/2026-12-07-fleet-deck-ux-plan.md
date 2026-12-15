# Fleet Deck UX: implementation plan

Plan for `../design/2026-12-07-fleet-deck-ux.md` (the spec, at `8efd6243`).
Author: rust-ui-dev-01 (job j368), 2026-12-07, answering ux-designer-01's
REQUEST 01a25195-ef4c. Code is cited at fleetdeck `9373e7c4`. Where the
tree has moved since, the tree is right.

## 1. What a person gets, and who owns which part

The outcome is the one the spec states. A person opens the fleet tab and
sees each agent under its host's heading, with the host's load beside
it. From a heading they open a Hosts screen. From an agent, they move
through its jobs one row at a time, open a job, then open its PR as
formatted text, and come back one level at a time with Esc. From a
job's detail, `prefix+t` opens the account's own shell in a new split,
with the job's worktree path printed above the prompt for them to `cd`
into (ADR-046 rule 4 as amended 2026-12-14; spec section 6).

| part | owner | this plan relies on |
|---|---|---|
| screens, selection, keys, focus, footer, help, snapshots, Markdown-for-terminal drawing, the shell action's pane | rust-ui-dev (this deck, `fleet-deck/`) | — |
| per-host record and slot total (Q-P1); branch, worktree, working copy and created in the jobs op (Q-P2; created added by spec section 9 after python-dev's answer, not asked yet); worktree state (Q-P3); job and PR join (Q-P4); the current job's project (Q-P7, done: the jobs op sends each job's project and phase 1 reads it) | python-dev, agent-fabric `tools/fabric/fleet.py` and the ops | optional reply fields. The deck draws `-` or `…` until a field arrives, so neither side waits on the other's merge |
| PR rows across repositories (Q-P5); PR detail reads (Q-P6) | python-dev with devex-tooling | the same |
| D's permission; worktree reads by the control agent (an ADR-029 row) | fabric-coordinator drafts, the owner ratifies | D is built only after ratification |
| the wording of every label | language-culture | the spec's labels ship as marked proposals |

## 2. Language and plugin form: the conflict that goes to the owner

**Choice: extend the Python views in place, as the existing herdr
plugin `fabric.fleet` (`herdr-plugin.toml`).** There is no rewrite and
no new plugin. Two entries are added: a `[[panes]]` entry `hosts`, and,
once D is ratified, an `[[actions]]` entry `shell`.

**The owner ruled on 2026-12-07, in rust-ui-dev-01's session: "Python
in place".** The reasons below are kept as the record of why.

The owner asked for "the implementation in rust (they could use plugin
or/create new rust plugin/projects)". The code conflicts with that, for
these reasons:

1. **The views are Python today, and so is the data.** That is
   `fabric_view.py`, `view_render.py` and `report_render.py`, about
   2,900 lines with about 2,000 lines of view tests, all stdlib curses.
   They read `fleet.py`, which is Python and python-dev's. A Rust view
   would still run `fleet.py` and parse its JSON, so the language
   boundary would be added, not removed.
2. **A rewrite gives the person nothing until it reaches parity.** Every
   screen, cell mark, focus rule (F1-F16), pause rule and snapshot
   contract (README :767-794) would have to be built again before item A
   ships. In place, A ships in the first PR.
3. **Nothing in the spec needs Rust.** No item touches herdr's core. The
   plugin surface (actions, panes, link handlers, keybindings) is
   language-neutral argv. The one costly piece, the Markdown drawing for
   C3, is small and bounded in stdlib Python. A new dependency is ruled
   out (CLAUDE.md, Code Conventions).
4. **Two stacks would make the depth rule harder to keep.** C4's
   "Esc goes back one level, in every context" holds with one process
   per pane. Splitting C3 into a Rust binary would need the Python view
   to hand its pane over and take it back, which is a new failure path
   with no gain for the person.

If the owner still wants Rust, the change of toolkit is a decision
record (the project's architecture role and the owner), not a dependency
I add. The plan below would then start with a parity port of the board,
the agent view and the PRs view, and items A to E would follow it. This
plan does not start that port without that record.

## 3. Phases

Each phase ships with its unit tests (`Nav` and the render functions are
pure), its fixture snapshots, and its live key-sequence checks. The
fleet repository's arming policy decides how phases group into PRs
(`fabric-pr arm --dry-run`). The spec, this plan and phase 1 open the
first PR.

**Phase 1: nothing to wait on.**
- E: one cause, said once (banner, `not read (see top)`, no blank
  section, Working is never "none" when it was not read).
- A2: `@ <host>` on the agent view's title line. Line 2's project
  rule is built now: the jobs op already sends each job's project
  (Q-P7, done), so line 2 reads the one active job's project, and
  otherwise the session's project followed by why it is not the
  job's (spec A2).
- The cut rule: a cut line ends in `…`, never mid-word without it
  (finding 2).
- K: `?` key help (F16). The footer keeps four keys and `? keys`.
- The snapshot command learns `hosts`, `job` and `pr`. Each prints its
  `not read` lines until its data exists, with the same exit codes as
  today.

**Phase 2: A1, the board grouped by host.**
- Selection becomes a row identity, `("host", name)` or
  `("agent", login)`, in place of `Nav.place`'s login list
  (`fabric_view.py` :490). F1-F6 are built on it.
- The heading terms use `host_records` (:754). That function already
  collapses each host to one record, so mem, load and cpus show now.
  `slots` reads `-` until Q-P1 sends the slot total.
- The pinned summary follows the rule in R2 below.

**Phase 3: B, the Hosts screen.**
- A new `HOSTS` screen with `H` added to `SCREEN_KEYS` (:467).
- `Nav.back` becomes a stack. Today it is set only for PRS (:503), and
  F6 and F8 need "back to the screen it came from, selection kept".
- Disk, load, cpus and largest processes come from the host op as it is
  today. Held slots need Q-P1.

**Phase 4: C1, C2 and C4: jobs that open, in all three contexts.**
- Job-row selection and the DIM second line. Terms read `-` until Q-P2,
  Q-P3 and Q-P4 land.
- The job detail screen (nine sections).
- The depth rule in contexts (a), (b) and (c). Today the agent-view
  branch (:663-675) consumes Esc, `q` and `h` itself, and in a tab it
  swallows Esc. It becomes a depth stack, and Esc is consumed only at
  the top level.
- F9-F13.

**Phase 5: C3 and C5: PR detail and PRs in every repository.**
- A Markdown-for-terminal renderer in `report_render.py`, or its own
  module if it grows. It is tested against hostile bodies: ESC, C1
  controls, U+202A-U+202E, U+2066-U+2069 and OSC 8 all print
  neutralised (C.3). Its input passes through `vr.clean` before any
  layout.
- Capped lists end `showing <n> of <m>: the rest was not read`.
- In the PRs view, each repository fails on its own line, rows can be
  selected, and the `PR af` column title stays until the board's source
  widens. F14-F15.
- This phase needs Q-P5 and Q-P6, and Q-P5's cost timing first.

**Phase 6: D (ratified; built on job j400 with the parts of phase 4 it needs).** See section 5.

**V1-V3:** not planned until the owner picks. The keys `o`, `w` and `R`
stay reserved.

rust-ui-dev-02 is not brought in now. Phase 5's renderer is the one
piece that could run in parallel. I will ask for it then, if phases 1-4
are still open.

## 4. Spec rules that cannot be built as written

- **R1. D's `t` key (section 6, K table).** A key pressed in the view's
  pane reaches the view's process, not herdr. The view may not call the
  herdr socket (ADR-046 section 5 rule 4), so it cannot fire an
  `[[actions]]` entry. A person's key that fires an action has to be a
  herdr binding. **Built instead:** `prefix+t` (`ctrl+6 t`), a
  `[[keys.command]]` entry for `fabric.fleet.shell`. It is free in
  herdr's defaults (`src/config/model.rs`: `new_tab` is `prefix+c`) and
  in the fleet's bindings (`f`, `a`, `p`, README :627-645). The job
  detail footer names `prefix+t`, only when the operator's
  `config.toml` binds it. Section 5 says how the job id reaches the
  action.
- **R2. The pinned summary (A1, content 5).** "Past four hosts the
  fourth line reads `+<n> more hosts`" contradicts "scrolling never
  hides a host that needs the person": a fifth host that needs the
  person would fall into the `+<n>` line. **Built:** hosts that need
  the person take the pinned lines first. The overflow line counts
  them too: `+<n> more hosts, <k> need you: H opens Hosts`.
- **R3. Job selection and whole-view scrolling (C1).** ↑/↓ select job
  rows, and PgUp/PgDn/Home/End scroll the whole view. Together they can
  leave the selected row out of sight, and the spec gives no rule for
  the next ↑/↓. **Built:** after such a scroll, ↓ selects the first job
  row in sight and ↑ the last. With no job row in sight, ↑/↓ scroll one
  line. `g`/`G` stay aliases of Home/End, as `move()` has them (:767).
- **R4. F13's "the status line leads with `PAUSED`" in context (c).** A
  resting in-tab pane draws one line, `paused: pane not focused`, and
  builds no screen (:638). That is deliberate and kept. Its depth,
  scroll and selection are kept in memory and drawn again on focus. In
  (a) and (b) the status line leads with `PAUSED` as the spec says
  (`view_render.status_line` :795).
- **R5. C3's links meant to be Ctrl+clicked.** Without a link handler,
  a Ctrl+click opens the URL in the browser, as the spec intends. If a
  fleet PR link handler were registered, a Ctrl+click on a fleet PR URL
  shown inside PR detail would reopen PR detail, and the browser would
  be out of reach. This is part of why no handler ships now
  (section 6).

These hold as written but need code the spec did not name:
- `H` "on every screen" in the fleet tab. The agent view in context (a)
  does not pass keys through `Nav.key` (:663), so it gets its own route.
  In the PRs popup `SCREEN_KEYS` is off on purpose (:518), so `H` does
  nothing there. The popup is not the fleet tab.
- `[`/`]` are free. Esc followed by `[` in the same read is taken as the
  start of an escape sequence (`parse_input` :149). Keys typed by hand
  arrive in separate reads, so nothing changes. It is recorded here so
  that nobody "fixes" the parser for it.

## 5. D: how the view hands the job id to the action

Built from spec section 6 at `52550cbc` and agent-fabric ADR-046
section 5 rule 4 with its amendments of 2026-12-14 (job j400). The code
is `job_shell.py`; where this text and the code disagree, the code is
right.

**Choice: a selection file per pane, read by the action through the
focused pane id.**

1. While job detail is shown, the view keeps
   `$XDG_RUNTIME_DIR/fabric-fleet/selection/<HERDR_PANE_ID>.json`, in a
   `selection/` directory of mode 0700: `{"login", "job", "written_at",
   "pid", "start"}`, mode 0600, the last two the view's own process id
   and its start time (proc(5) field 22). It is written whole and renamed
   into place, rewritten when the pane gains focus, and removed when the
   view leaves job detail and when it exits (only the view's own file).
2. The person presses `prefix+t`. herdr runs `fabric.fleet.shell` with
   `focused_pane_id` in `HERDR_PLUGIN_CONTEXT_JSON`. Checked live
   (2026-12-15, debug build, a private session): `HERDR_PANE_ID` of a
   pane's program equals the `focused_pane_id` a keybound action gets,
   for a `pane run` pane (context c), a tab plugin pane (a) and an
   overlay plugin pane (b).
3. The action checks, in this order, and the first case that holds is
   the one the person is told by one herdr notice (title why, body
   remedy first): no file for the focused pane; a file not owned by the
   operator, not 0600, not a regular file, in a directory open to
   others, unparseable or missing a field; a process that is not
   running now with the start time named; the account's open jobs not
   read now (only a fresh answer counts, through the control agent,
   never the closed-jobs bridge); the login not placed (no read
   attempted) or the job not among its open jobs. The file's age is
   never a reason to refuse.
4. The action takes only the login and the job from the file. The
   worktree path is the jobs data's, read at the press. An absent
   `worktree` field and a null or empty one both still open the pane,
   with a line saying which.
5. The action opens a **new** split beside the focused pane with
   `plugin pane open --placement split --target-pane <focused> --focus`
   (entrypoint `shell`). That call has no per-call argv, so account,
   job and path reach the pane as `--env` entries, each its own argv
   element and never part of a shell string. The pane prints the job
   and the path (`vr.clean`, rule 8), runs `moveto <account>` with no
   clone and no `--via`, and on a non-zero end holds the pane with one
   line until Enter. A failed split has its own notice. It never types
   into an existing pane.
6. The key is bound by `fabric-view bind-shell-key [--write]` only where
   `ui.toast.delivery` is already `"herdr"`; elsewhere it binds nothing
   and names that setting, which it never changes. herdr's parser takes
   a notice's title first, before `--body` (checked live).

**What the view does here.** It writes one local file and calls no
socket. It changes nothing in the fleet and sends nothing to any agent.
To name `prefix+t` in its footer it runs herdr's `config check` on the
operator's config file, which reads that file and writes nothing.

**Rejected options.**
- `selected_text`: the person would have to select the id by hand, and
  the action would act on whatever text was selected.
- A custom-scheme OSC 8 link with a `[[link_handlers]]` entry: mouse
  only, so the action has no keyboard path. herdr does accept any scheme
  from OSC 8, and plain text matches only http(s) (`src/app/actions.rs`
  :1091), so it would be safe from untrusted text, and it can be added
  later as a second path.
- The view calling `plugin.pane.open` itself: ADR-046 rule 4 forbids it.
- `pane split` then `pane run`: `pane run` types into the new pane, and
  rule 4 says the action never types into a pane.

## 6. C3: `[[link_handlers]]`

**Choice: not in the first delivery.** C3 opens from the keyboard, from
the three places the spec names. A handler is added only on the owner's
word, because what it changes is a product meaning, not a screen:

- A handler takes Ctrl+click for every URL its pattern matches, in
  every pane: agents' output, shells, the deck itself. For those URLs
  the person loses Ctrl+click-to-browser everywhere, and inside PR
  detail too (R5).
- A manifest pattern is static, while the registry's repositories
  change. A pattern for the organisation
  (`^https://github\.com/BlueTeam-OU/[^/]+/pull/[0-9]+$`) would also
  catch repositories that are not registered. For those, the action
  could only say "not a fleet repository", and the click would be lost.

If the owner wants it, it is one `[[link_handlers]]` entry naming an
action that opens C3 in a popup, with that pattern. The PR detail
screen then gains its own way to the browser, which the owner rules on
in the same word.

## 7. Evidence, per phase, at its level

- **In isolation:** unit tests on `Nav` and the render functions, with
  fixtures for every forced state (F3, F4, F10, F11, F15) and with
  hostile text for C3.
- **Through the real data:** snapshots as `user`, by the owner's login
  (A1.1-A1.3, B.1, C.1-C.5, E.1). I run the same snapshots as my login,
  where they show the failure states only.
- **On the target platform:** live key sequences on a running pane,
  driven through a pty client (F1-F16 cannot be checked by a snapshot),
  in contexts (a), (b) and (c).
- **Rendered:** `NO_COLOR=1`, ASCII form, widths 80, 120 and 200, and
  24 rows, inspected on screen, not only in the tests.
- **Accessibility:** "every line stands alone" is checked by reading
  each snapshot line by line. No terminal screen reader is exercised on
  this host. That stays **unverified**, and each PR says so.
- **Still open:** the operator's real width (spec section 8, H2). If it
  is under 100 columns, A1's heading starts from its dropped form, and
  that is reviewed with the owner before phase 2 merges.
