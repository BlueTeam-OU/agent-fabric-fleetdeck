# Fleet Deck: host at first sight, a Hosts screen, jobs that open

Interaction specification. Author: ux-designer-01 (job j268), 2026-12-07.
For: rust-ui-dev-01, who plans and builds it (language and plugin form
are theirs); python-dev, for the data (section 9); fabric-coordinator, for
the rulings (section 9, answered in REPLY 01a25199-637e).

Code is cited at fleetdeck `93a1049f` and agent-fabric `222de3dc3`.
Where the tree has moved since, the tree is right and this text is
corrected, never the other way round.

Revised after rust-ui-dev-01's plan (REPLY 01a251a4-1b7a, plan
`fleet-deck/plans/2026-12-07-fleet-deck-ux-plan.md`, moved there from
`fleet-deck/design/` after 6a19d889): its
R1-R4 are taken into A1, C1, section 6, F13 and K below, because the
plan showed this text could not be built as written or contradicted
itself. R5 needed no change here.

Revised again after phase 1 (#71, merged as 41dab3bd): section 14
reviews it. It takes into this text the choices the build made where
this text was silent, and it specifies what the review found
unspecified. Each change is marked `(revised: phase 1)`.

Revised a third time after rust-ui-dev-01's 40-column render of #73
(REPLY 01a2523c-3d42): at 40 columns neither title line said whose
screen, and from 60 down the agent view's did not. Section 15 says what
was seen. The narrow title lines in A2 and C2, the status line's rule in
section 2 and the banner's height in section 10 change. Each change is
marked `(revised: narrow)` and is for a later build.

Revised a fourth time after #73 merged (71875fb8): section 16 reviews
it against section 14. The cause rule in section 10, the board's footer
and the Hosts block's states change, and E.2 and B.6 check them. Each
change is marked `(revised: #73 review)` and is for a later build.

Revised a fifth time after rust-ui-dev-01 built section 15 on #76
(head d592b45b) and asked for two rulings (REQUEST 01a25299-a770):
section 17 reviews it. Section 10's short board and count form, the
board's status line (A1) and A2's where-piece change. Each change is
marked `(revised: #76 review)`.

Revised a sixth time when the owner ratified item D: agent-fabric
ADR-046's two amendments of 2026-12-13 (merged on agent-fabric #881)
allow its action and name the hand-over. Section 6 now cites them in
place of the plan, and its behaviour is no longer waiting. Each change
is marked `(revised: D ratified)`.

Revised a seventh time for ADR-046's two amendments of 2026-12-14
(rust-ui-dev-01, REPLY 01a27587-276a): the selection file names the
view's process, so a file a killed view left opens nothing, which is a
no-open case of its own; and the action opens the account's shell in
its `~/projects` and prints the worktree's path, no longer a shell in
the worktree. Section 6's checks now have an order, a job whose
worktree path is not sent opens the account's shell with a line saying
so, a shell that ends in error holds its pane until Enter, D.1-D.12
check it, and F17-F19 put D's pane in the focus table. Each change is marked `(revised: rule 4 of
2026-12-14)`.

Revised an eighth time because the jobs op now sends each job's
`branch`, `worktree` and `working_copy`, `null` where the record has
none, and a new `worktree` op reads one job's worktree state (agent-fabric
1a247be6b, ADR-029 A 2026-12-13). C2's Branch and Worktree sections
now show these values. They read `none on record` for `null`, and
`not sent yet` only for an account whose jobs op predates the change.
Section 9's table says what is sent. `created` and the job-to-PR join
are still not sent. Each change is marked `(revised: jobs op fields)`.

## 0. What the owner asked

The owner's words, in session, 2026-12-07:

> "are you able to do a full ux analisys of fleet-deck ? I think we need
> to improve. At first sight for example I need to understand on which
> host each is. I need also a screen that sum up each host respurces. For
> each agent I need to see the list of jobs but would be nice to navigate
> it to see the eventual related pr or branch/worktree related. … prepare
> a plan for ux improvement then send this plan to rust-ui-dev agents, to
> plan for the implementation in rust (they could use plugin or/create
> new rust plugin/projects about them). The plan could involve also
> python developer for their part."

Later: "you could improve the fleet-deck with more useful view", and
"check also how plugin system for herdr work, or let implementers check
it".

The owner's answers to my questions:

| question | answer |
|---|---|
| host resources to show | memory and pressure, CPU and load, disk, agents on the host: all four |
| what opening a job reaches | PR details in the deck, branch and worktree, a shell in the worktree; "The PR should be imported and showed as formatted text" |
| what the PR screen holds | description, gate facts, reviews and threads, commits and files: all four |
| host "at first sight" | group the board's rows by host, a heading line per host with its summary (sketch in A1) |
| terminal width | "the current one": measured on the operator's deck, not assumed (section 8) |
| where this lives | a for/ branch in the fleetdeck repository |

**How to read this text.** *Required* is what the owner asked or what a
state needs to be usable; a reviewer checks it. *Suggestion* is mine,
built only if rust-ui-dev and the owner want it. *Left out* is
deliberate. A label in `code` is a proposed word, unless the text
beside it says the language role gave it (item D's, section 6, "The
words"); wording is the language role's, and the meaning each label
must carry is stated beside it.

## 1. Findings: the walkthrough

A heuristic walkthrough (Nielsen's ten, plus the role's state, focus and
accessibility checks) of the whole deck: README's Start and stop, Keys,
Restore, What a person sees, Attach, Every tab or the focused one, and
the views. Walked as a person who knows the fleet but not the code.

Evidence:
- fixture renders of a populated board and agent view (the view tests);
- live snapshots taken as ux-designer-01, which is not a host operator,
  so they show the failure states only: `fabric-view snapshot board
  --width 80|120|200` and `snapshot agent ux-designer-01 --width 100`,
  2026-12-07 ~17:40Z;
- the code.

No owner session was observed. A finding that depends on the owner's
populated screen is marked **hypothesis** and is checked by the
operator-login snapshot (section 8).

Severity: **blocks** the task, **slows** it, **cosmetic**.

| # | finding | heuristic | evidence | severity | answered by |
|---|---|---|---|---|---|
| 1 | No row says which host its agent is on. The host appears only as the per-host memory lines under the board. | visibility of system status; recognition over recall | `view_render.py` `BOARD_COLUMNS` :556-575 (no host column); `host_line` :680 | blocks ("on which host each is") | A1 |
| 2 | At 80 columns the host line is cut mid-word with no `…`: `develop-qzapp: memory not read: … fabric-ctl: develop-qz` | visibility; error recognition | snapshot `board --width 80`, last body lines | slows | A1 (heading drop order), E |
| 3 | Host resources: only memory and pressure are drawn. CPU, load, CPU slots and disk are read but never shown. | match with the person's question | `host_line` :680-710; `control/ops/host.py` :36-106 returns `cpus`, `loadavg`, `disk`, `leases`, `top_rss` | blocks ("sum up each host resources") | B |
| 4 | The agent view names the host only in its second line, after role and project. | visibility | `agent_where` :1145-1149 | slows | A2 |
| 5 | A job line is `id state time title`: no branch, worktree or PR. | recognition over recall | `job_line` :962-964; the jobs op drops `branch`, `worktree`, `working_copy` (`control/jobs.py` :173-186 as it stood then; sent since agent-fabric 1a247be6b at :184-186, section 9, revised: jobs op fields) | blocks ("navigate it to see the related pr or branch/worktree") | C1, C2 |
| 6 | Nothing in the agent view can be selected or opened; it scrolls as one block. | user control; flexibility | `fabric_view.py` :672-674 (every other key scrolls) | blocks | C1 |
| 7 | No PR can be read in the deck: not its body, reviews or commits. | match; minimise switching context | no reader exists (fleet.py reads gate rows only) | blocks ("PR … showed as formatted text") | C3 |
| 8 | The PRs view reads agent-fabric's repository only, so InterWeave's and fleetdeck's PRs never appear. It says so, which is honest, but the task fails. | visibility; match | `report_render.py` :485-488 | blocks for every non-agent-fabric agent | C5 |
| 9 | A pushed branch without a PR is counted, not listed. | recognition | README :737-738; `bare_line` | slows | C5 |
| 10 | The PRs view has no selection, so a PR cannot be opened from it. | user control | `prs_lines` :447-489 scrolls only | blocks once C3 exists | C5 |
| 11 | One cause ("not a host operator") is repeated in every section it touches, each time in full, wrapped over two lines. The board instead cuts it with `…` in the footer, so the cause is never readable whole there. | aesthetic and minimalist design; help users diagnose | snapshot `agent`: Attention and Working jobs; snapshot `board --width 80` footer | slows | E |
| 12 | A section whose source failed can show nothing at all: `Delivered jobs` has a heading and no line under it while jobs are not read. It reads as "none". | visibility of system status (none vs not read) | snapshot `agent`: `Delivered jobs  op:jobs, 3 s ago` then a blank line | slows; misleads | E |
| 13 | Closed jobs are read (hostexec) while working jobs fail (op:jobs). The agent view shows 247 closed jobs and no working job, which can read as "it is doing nothing". | consistency; visibility | snapshot `agent` | slows; misleads | E |
| 14 | The agent view's second line gave `interweave` as the project while this session's job is in agent-fabric-fleetdeck. That is the session's binding, not the current job's. **Hypothesis**: on the owner's board this misleads when an agent switches projects. | match | snapshot `agent` line 2; `agent_where` reads `states.project` | slows | done: the jobs op sends each job's project (section 9, Q-P7) |
| 15 | The footer is the only key help. It already runs to two lines on the board, and the screens below add keys. | recognition over recall | `BOARD_KEYS`, `ATTENTION_KEYS` :49-51 | slows once keys grow | K (help) |
| 16 | In the in-tab agent pane, `q` and Esc do nothing, and the way out is `prefix+a`. The footer says so. Kept: a pane cannot call the socket. With drill-down, Esc gains a meaning there (back one level), defined in C4. | consistency | `fabric_view.py` :665-668; README :690-693 | cosmetic today | C4 |
| 17 | A local account's tab is labelled with its login, in its role's workspace. Nothing in the tab bar shows the host; only another host's accounts sit in a workspace named after the host. | visibility | `fabric_deck.py` :1609-1617 | slows | A3 (option, not built) |
| 18 | In the tab states, `unknown` stands for three different causes (moveto has no `--wait`; something else holds the harness pane; a stale record, which reads `stale`). The first two read the same word, and the remedy differs. | help users recognise, diagnose and recover | README "What a person sees", rows 7-8 | slows | carried: the contract is agent-fabric `docs/fleet-deck/tab-states.md`, outside this text |
| 19 | The login column is as wide as the longest login (`accountant-ee-blueteam-ou`, 25 cells). At 80 columns that is a third of the screen. Logins are not cut: `language-culture-en`, `-ge` and `-ru` differ only at their end. | flexibility (narrow screen) | snapshot `board --width 80`; `board_columns` :627 | slows at 80 | carried; A1's heading takes no column, so it makes this no worse |
| 20 | The cell marks are good and kept: `…` not read yet, `?` failed, `-` none, `~` stale, `>` selected; every colour has its word. Every new screen uses the same marks. | consistency | README :760-766 | (kept) | all items |
| 21 | `stop --all` asks for the word `stop` typed, and says what it stopped. This is the right guard for the deck's one destructive action, and it is kept. | error prevention | README :146-149 | (kept) | — |

## 2. Conventions every new screen keeps

Required, for every item below.

- **Cell marks**: as finding 20. No new mark is introduced.
- **Words carry the state**: every colour or style has its word or
  mark beside it, and `NO_COLOR` loses no meaning. A heading is a heading
  by its text (`──` and the host name), not by bold alone.
- **ASCII**: where the view draws ASCII-only (the sparkline already has
  an ASCII form), `──` becomes `--` and `·` becomes `|`.
- **Every line stands alone.** A terminal screen reader reads line by
  line, so each line names what it is about: a job's second line starts
  with `branch`, not a bare ref, and a host heading starts with its name.
- **Untrusted text** (titles, PR bodies, reviews, branch names) is drawn
  as text: control characters, escape sequences and bidirectional
  controls (U+202A-U+202E, U+2066-U+2069) are replaced as `vr.clean`
  does today. Nothing in such text is run, fetched or followed.
- **Fetch rule** (agent-fabric ADR-046 section 5): a screen fetches when
  it opens, refreshes only while focused, and `r` refetches. A costly
  section (PR detail, host blocks) is read only while its screen shows.
  The status line names the oldest value's age, as now. On a narrow pane
  the paused hint and the reading tail give way first (on job detail
  also the priority and the host, C2), its words take a short form
  (C2), and the title moves down a line, but the age never leaves it: it is cut only on a pane
  narrower than the short status words alone, 28 cells at most
  (`snapshot · cached 10 min ago`) (revised: narrow).
- **Style roles** (no brand values; the deck uses the terminal's
  palette): NORMAL, DIM, BOLD, SELECTED (reverse video), FAILED, WARN,
  NEEDS (magenta), WAITING (cyan), as `view_render.py` :24-33 has them.
  New uses: a host heading is BOLD; a disk at 90 % or more is WARN.
  DIM never carries the only copy of something a person must act on.
  Contrast: text in every role, SELECTED included, holds 4.5:1 against
  the terminal's background, and against the reversed background when
  selected. That is checked on the operator's terminal theme
  (section 8), because the deck does not choose the colours.

## 3. Item A: the host at first sight (required)

> "At first sight for example I need to understand on which host each is."

### A1. The board grouped by host

The sketch the owner chose:

```
── develop-qzapp · 30 agents · 1 needs you · mem 19.5/31.2G · load 3.1/8 · slots 1/2 ──
  agent              state    needs you     current job
> architect-cto-01   idle     owner 2h …    j40 Fleet Deck R1
  …
── fabric-h2 · 2 agents · 0 need you · mem 6.1/15.6G · load 0.4/4 · slots 0/1 ──
  operator-fabric-h2 …
```

**Goal.** Every agent's host is visible without opening anything, and
each host's load is visible beside its agents.

**Content, in order.**
1. The status line. Its count (`0 of 32 need you`) stays fleet-wide.
   On a narrow pane it keeps section 2's rule (revised: #76 review;
   #76 cuts it from its end, so at 50 columns and below the age is
   lost: `Fleet · 0 of 32 need you, 32 not known · snapshot…`). It
   gives up, in this order, each step whole: the paused hint; the
   reading tail; the status words take their short form (C2); then
   the title (`Fleet · <counts>`) moves to line 2 whole, and line 1
   is the status words alone. Line 2 wraps whole after `Fleet ·` and
   at each `, ` between its counts where it does not fit; a count
   (`0 of 32 need you`, `32 not known`, and any other the title holds)
   is never cut, and at 20 columns every count fits a line. The rows'
   room counts the extra lines, and a short board gives them way as
   section 10 says. Acceptance A1.7: `snapshot board --width` 80, 50
   and 40 as ux-designer-01 (not a host operator, so `<n> not known`
   is in the title; the snapshot holds the counts it reads), and a
   fixture at 40 and at 20, paused, the oldest value `3 min ago` not
   from cache (`PAUSED · 3 min ago`), with 32 agents, 0 needing the
   person and 32 not known: line 1 ends with the age at every width;
   at 40 and 20 line 1 is the status words, and the lines under it
   hold `Fleet`, `0 of 32 need you` and `32 not known`, each whole.
2. The column header, once, as today.
3. For each host, in the registry's `hosts` order:
   - The **heading line**: `── <host> · <N> agents · <K> need(s) you ·
     mem <used>/<total>G · load <1-min>/<cpus> · slots <held>/<total> ──`.
     The needs-you count is there so that a host far down (fabric-h2
     below 30 rows) shows that it needs the person without scrolling.
   - Then the host's agents. Within a host the order is today's
     needs-you order, or the registry's after `s`.
4. An agent whose host is not known is under a last heading,
   `── host not known · <N> agents ──`.
5. The footer: the **pinned host summary**, one line per host:
   `<host> · <K> need you · mem <used>/<total>G · pressure some <x>% full <y>%`.
   It replaces today's host lines (`host_line`) and keeps their content
   and states. Up to four lines. Hosts that need the person take the
   lines first, then the rest in the registry's order. Past four hosts
   the fourth line reads `+<n> more hosts, <k> need you: H opens Hosts`,
   where `<k>` counts the hidden hosts that need the person (`, <k> need
   you` is left out at 0). Scrolling never hides a host that needs the
   person, and neither does the cap: a host that needs the person is on
   a pinned line or counted in `<k>` (revised: plan R2).
6. The footer's `?` lines and key line (see K for keys; section 10 for
   the `?` lines, their pointers and what gives way on a short board).

**States, per heading term.** Each term is one value with its own mark:
- not read yet: `mem …`;
- failed: `mem ?` (why is in the footer, once, or in E's banner);
- stale: `mem 19.5/31.2G~`;
- none: `slots -` (the host has no slot policy).

A heading always shows its host name, agent count and needs-you count,
since those come from the board's own records.

**Narrow screens.** The heading drops terms whole, in this order: slots,
then load, then mem. The host name, the agent count and the needs-you
count are never dropped. A heading still wider than the screen is cut
and ends in `…`. The same cut rule (ends in `…`, never mid-word without
it) applies to every pinned summary line, except a pointer, which
section 10 never cuts (revised: #76 review). That fixes finding 2.

**Keys and selection** (focus table rows F1-F6).
- A heading is a selectable row. ↑/↓ visit headings and agent rows alike.
- Enter on an agent row opens the agent, as today. Enter on a heading
  opens Hosts (B) with that host selected.
- `n`/`N` jump to the next and previous agent that needs the person,
  across host groups, skipping headings.
- `s` switches the order within each group; the grouping stays.
- `v` (compact) keeps the headings. In compact mode a heading drops its
  terms down to host, count and needs-you.

**Acceptance.**
- A1.1 `fleet-deck snapshot board --width 200` as `user`: one heading per
  host in registry order, each followed only by agents the registry
  places there, and each heading's agent count equals its rows.
- A1.2 The same at `--width 80`: every heading keeps host, count and
  needs-you; every cut line ends in `…`.
- A1.3 With one agent of fabric-h2 needing the person: its heading reads
  `1 needs you`, and the pinned summary line for fabric-h2 is on the
  first screen at a height of 24 rows.
- A1.4 `NO_COLOR=1`: headings are still told apart by `──`; the selected
  heading carries `>`.
- A1.5 Interaction (section 7): F1-F6 hold.
- A1.6 A fixture of six hosts where only the last needs the person: it
  is on a pinned line; with five needing the person, the overflow line
  reads `+3 more hosts, 2 need you: H opens Hosts` (three pinned, plan R2).

**Left out.** Folding a host group (hiding its rows). With two hosts it
saves little and adds a hidden state; it can be proposed when the fleet
has more hosts.

### A2. The host on the agent view's title line

`ux-designer-01 @ develop-qzapp · live · oldest value 3 s ago`. The host
moves from line 2 to line 1; line 2 keeps role and project. On a narrow
pane the host moves back below line 1 rather than the login being cut
(below, revised: narrow).

Line 2's project is the current job's: the project of the one active job
(finding 14, Q-P7). Otherwise it reads the session's project followed
by why it is not the job's, each case in its own words (built in
phase 1, kept): `(no single active job)` for none or more than one,
`(job names no project)` for one job that names none, and `(jobs not
read)` when the jobs could not be read. The deck never picks one.

Two changes (revised: phase 1):
- Jobs not read yet read `(jobs not read yet)`, apart from the failed
  `(jobs not read)`, as `…` is apart from `?` (section 2). Phase 1 draws
  `(jobs not read)` for both.
- At narrow width the reason in parentheses is kept whole: it moves to
  a line of its own first, then the project name is cut, marked `…`,
  then the role (A2's order below; revised: #76 review). Phase 1 cuts line 2
  from its end, so the reason goes first.

**Line 1 at narrow width (revised: narrow).** Line 1 names the screen:
whose it is. What names it is never cut while something else on the
line can give way, and it moves down to line 2 whole rather than being
cut. Line 1 is built as C2 gives for every status line (the title, then
the status words; a paused view leads with `PAUSED`). When it does not
fit, it gives up, in this order, each step whole:
1. the paused hint;
2. ` · reading <sections>`;
3. the status words take their short form (C2), and keep it at every
   later step;
4. ` @ <host>` moves below line 1;
5. the login moves below line 1, ahead of `@ <host>`, and line 1 is
   the status words alone;
6. the status words are cut from their end, only on a pane narrower
   than they are (section 2).
The age never leaves the status words (section 2): the login moves
down before it would.

**Below line 1 (revised: narrow).** What moved down is laid out under
line 1 in three pieces, in this order: the login, then `@ <host>`, then
the where-piece `<role> · <project> (<reason>)` that line 2 holds today
(the reason only where there is one). A piece goes on the same line as
the piece before it (the login and the host joined by a space, the
where-piece by ` · `) when it fits there, and starts a new line when it
does not. With nothing moved down, line 2 is the where-piece alone, as
today. So the lines read, for example, `@ develop-qzapp · ux-designer ·
interweave (jobs not read)` on one line, or `@ develop-qzapp` with the
where-piece on the line under it.

The where-piece fits by giving up, in this order (revised: #76
review):
1. it goes on the line of the piece before it, whole, where it fits
   there;
2. else it starts a new line, whole;
3. on a line of its own that cannot hold it whole, the reason goes to
   the next line, wrapped whole at its spaces;
4. only then is the project cut from its end, marked `…`, only as far
   as the line needs, and never below its first two cells (`ag…`);
5. then the role, cut the same way (`ux-design…`, at most down to
   `ux…`).
The earlier order cut the project and the role on the host's line
before starting a new line, and on a line of its own before moving the
reason down. #76, built to it, draws `ux-design… · in… (jobs not read)`
at 32 columns (section 17's render) and, driven by this text's review
at d592b45b, `@ develop-qzapp · ux… · in… (jobs not read)` at 43, but
the where-piece whole at 40-42 and at 24: a narrower pane showing
more. A name cut to two cells says less than the same
name whole on a line of its own, so the order now spends a line before
it cuts a name. With nothing moved down, line 2 follows steps 3 to 5.
The reason is never cut. A role or project is never dropped whole: two
cells and `…` still say a role or project is there.

The login and the host are never cut while they fit a line of their
own. Only a pane narrower than the login (or the host) alone cuts it,
and it is then cut in its middle, marked `…`, keeping its last three
cells: `rust…-01`, or `accountant-ee-bl…-ou` at 20 columns. Logins
differ at their end (finding 19: `language-culture-en`, `-ge`, `-ru`;
`rust-ui-dev-01`, `-02`), so a login cut from its end can name two
agents. The role gives way before the host because a login usually
carries its role in its own name (`ux-designer-01`).

The banners (section 10) sit under the last of these lines.

At 40 columns, as `ux-designer-01` with jobs not read, line 1 is
`ux-designer-01 · snapshot · 36 s ago` (step 4); `@ develop-qzapp` and
the whole where-piece (58 cells after the host) do not fit together,
so line 2 is `@ develop-qzapp` and line 3 is `ux-designer · interweave
(jobs not read)`, 40 cells. A 25-cell
login (`accountant-ee-blueteam-ou`) at 40 gives `snapshot · 3 min ago`
on line 1 (step 5) and the login whole on line 2.

Before #76's review I walked these orders over widths 20 to 200, both logins above, the
six status forms and ages of 7 to 10 cells, with a scratch script of
mine that counts cells as `view_render.py` `cells()` does; it is not in
the repository, so the acceptance below, not the script, is what a
reviewer checks. In that walk every case gave one result, no login was
cut from its end, and the age and the reason stayed whole wherever the
pane could hold them. That walk was of the earlier where-piece order;
the order above (revised: #76 review) has not been walked by script,
and A2.3 is its check.

Acceptance A2.1: `snapshot agent <login> --width 200` shows `@ <host>`
on its first line.

Acceptance A2.2: for a login whose jobs are not read, `snapshot agent
<login> --width <w>`, with `<w>` ten columns less than line 2's length
at `--width 200`, ends the where-piece's last line with the whole
`(jobs not read)` (line 2, or a line under it once the login or host
moved down, A2; revised: narrow; or, where the where-piece cannot hold
it whole on its line, the line under the where-piece, A2's step 3;
revised: #76 review). Phase 1 fails it: its cut takes the
reason first. While the jobs are still being read, that line ends with
`(jobs not read yet)` (checked on a test fixture with the jobs section
pending).

Acceptance A2.3 (revised: narrow): `snapshot agent ux-designer-01`,
for this login whose jobs are not read and whose session project is
`interweave`, draws:
- at `--width 80`, line 1 `ux-designer-01 @ develop-qzapp · snapshot ·
  oldest value <age>`, the long form, whole;
- at `--width 60`, line 1 `ux-designer-01 @ develop-qzapp · snapshot ·
  <age>`;
- at `--width 40`, line 1 `ux-designer-01 · snapshot · <age>`, line 2
  `@ develop-qzapp`, line 3 `ux-designer · interweave (jobs not read)`;
- at `--width 32`, line 1 `snapshot · <age>`, line 2 `ux-designer-01 @
  develop-qzapp`, line 3 `ux-designer · interweave`, line 4 `(jobs not
  read)` (revised: #76 review; #76 draws `ux-design… · in… (jobs not
  read)` as line 3, and its test pins it);
- at `--width 50`, line 2 `@ develop-qzapp` and line 3 `ux-designer ·
  interweave (jobs not read)` (revised: #76 review).
No width from 20 to 200 draws a `…` in the login or the host, or cuts
the reason; none from 24 up draws a `…` in the role or project
(`ux-designer · interweave` is 24 cells; revised: #76 review); and none from 21 up cuts the age (`snapshot · 10 min ago`
is 21 cells). The check is written for this 14-cell login, its
host and project; another login moves its steps to other widths, by the
arithmetic of the orders above.

Acceptance A2.4 (revised: narrow), on test fixtures, because a snapshot
is never live or paused, each on the host `develop-qzapp`, with the
oldest value `3 min ago` and, where a login is 25 cells, its jobs not
read (`(jobs not read)`):
- at `--width 40`, a 25-cell login, snapshot: line 1 `snapshot · 3 min
  ago`, line 2 the login whole, line 3 beginning `@ <host>`;
- at `--width 40`, a 25-cell login, paused: line 1 `PAUSED · 3 min
  ago`, line 2 the login whole;
- at `--width 40`, `ux-designer-01`, live, from cache: line 1
  `ux-designer-01 · live · cached 3 min ago` (exactly 40 cells);
- at `--width 20`, a 25-cell login, snapshot: line 1 `snapshot · 3 min
  ago`, line 2 the login cut in its middle, keeping its last three
  cells (`accountant-ee-bl…-ou`), and `(jobs not read)` whole on a
  line of its own.

### A3. Tabs and workspaces (option only, not built)

Finding 17. Options, for the owner to pick if the board is not enough:
- (a) a tab label `<login>@<host>`;
- (b) every account in a workspace per host.

(b) moves every tab and breaks the role-workspace order the boot relies
on (README :99-101). Neither is specified here.

## 4. Item B: a Hosts screen (required)

> "I need also a screen that sum up each host respurces." Owner: memory
> and pressure, CPU and load, disk, agents on the host.

**Goal.** For each host, answer: is it short of memory, CPU or disk, who
holds its CPU slots, and which agents and processes weigh on it.

**Opens:** `H` in the fleet tab, or Enter on a board heading.

**Content.** One block per host, in registry order:

```
── develop-qzapp · 30 agents ──────────────────────────────────────────
Memory   19.5 of 31.2 GB used · swap 0.4 GB · pressure some 0.3% full 0.0% (worst this hour 4.1% / 0.9% at 16:12Z)
CPU      load 3.1 2.8 2.2 over 8 CPUs · slots 1 of 2 held
           slot 1  rust-ui-dev-01  cargo test  since 17:20Z (22 min)
Disk     /      41 of 80 GB free · 49 %
         /home  3 of 40 GB free · 92 % WARN
Agents   4 working · 22 idle · 1 needs you · 3 no session · RSS 9.8 GB · CPU 140 % · tok 7d 41M
Largest  rust-ui-dev-01 cargo 2.1 GB · … (six, by RSS: login, program, RSS)
```

- Memory: used of total, swap, pressure some/full avg10 now, and the
  worst of the last hour with its time. Pressure is shown as read: the
  deck sets no threshold for it, as `host_line` notes today.
- CPU: load 1/5/15 over the CPU count, and slots held of total. Each held
  slot gives holder login, its label, and since when.
- Disk: one row per mount, free of size and use %. At 90 % or more the
  row ends `WARN` (the word, and WARN style).
- Agents: counts by state, using the board's words, then the summed RSS,
  CPU and tokens over 7 days of the agents placed there.
- Largest: the six largest processes by RSS, as the host op reports them:
  login, program name, RSS. Never a command line (`host.py` docstring).

**States.**
- Loading: each line `…`.
- A host whose host section is read for no agent: its heading, then one
  line `not read: <why>`. When the cause is E's, it reads `not read (see top)`.
- Any value the Agents line draws (the state counts, needs you, RSS,
  CPU, tokens) that reads `?` for agents of this host with a cause no
  banner gives: the cause is said once, under the Agents line, in the
  form #73 gives a cause past the banners: `Agents not read: <cause>.
  It blocks <sections>.`, with section 10's section words (revised: #73
  review). #73 says only a cause past the banners there, so a cause no
  banner ever gave is said nowhere on Hosts: fabric-h2's block reads
  `RSS ? · CPU ?` and the screen never says why (section 16). Under
  section 10's revised cause rule that cause is fabric-h2's, and where
  it blocks two sections it becomes a banner naming fabric-h2; either
  way it is said on the screen. The line is the same whether the cause
  is past the banners or never was a banner's, and the machine line's
  `It also blocks` keeps taking a cause it shares.
- Stale: values keep `~`, and the block's heading ends `~ <age>`.
- No slot policy for the host: `slots -`.
- No held slot: no slot lines under CPU.

**Keys.**
- ↑/↓ move between host blocks (the selected block's heading carries `>`).
- PgUp/PgDn scroll.
- Enter returns to the board with that host's heading selected.
- Esc/Backspace return to the screen Hosts was opened from, with that
  screen's selection as it was.
- `r` refetches.

**Narrow.** Below 100 columns the Memory line wraps at `·` boundaries,
with an indent. A disk row keeps mount, free and use %.

**Acceptance.**
- B.1 `snapshot hosts --width 120` as `user`: one block per host, with
  the four groups in that order.
- B.2 A mount at 90 % or more ends `WARN` with `NO_COLOR=1`.
- B.3 A held CPU slot shows its holder login, as `fabric-lease` lists it.
- B.4 As a non-operator login, each block shows one `not read` line, not
  four, for the cause the banner gives.
- B.5 F7-F8 hold.
- B.6 (revised: #73 review) Where an Agents line value reads `?` for a
  cause no banner gives, that host's block says the cause once under
  the Agents line; no `?` on Hosts is left without its why on the
  screen, in a banner or in its block. Checked on `snapshot hosts` as
  ux-designer-01, which cannot reach fabric-h2 from develop-qzapp
  today.

**Suggestion (not the owner's ask).** Enter on a block could open a board
filtered to that host. That is a hidden mode on a board already grouped,
so it is not proposed: Enter returns to the grouped board at that host.

## 5. Item C: jobs that open (required)

> "For each agent I need to see the list of jobs but would be nice to
> navigate it to see the eventual related pr or branch/worktree related."
> "The PR should be imported and showed as formatted text."

### C1. Job rows can be selected

In the agent view's job sections (Working, Delivered, Closed):
- One job row is selected, marked `>`.
- ↑/↓ (and k/j) move between job rows, not lines. PgUp/PgDn, Home/End
  still scroll the whole view.
- The view scrolls to keep the selected row in sight when ↑/↓ moves it.
- After PgUp/PgDn/Home/End has scrolled the selected row out of sight,
  the next ↓ selects the first job row in sight and the next ↑ the
  last; the selection never jumps the view back to where it was. With
  no job row in sight, ↑/↓ scroll one line (revised: plan R3).
- With no job row (no jobs, or jobs not read), ↑/↓ scroll as today.
- The footer says `↑↓ job  Enter open`.

Each job row gains a DIM second line:

```
> j268  active    17:27Z  Owner 2026-12-07: fleet-deck UX plan (host grouping, …
        branch …x-designer-01/for/architect-cto/j268-fleet-deck · worktree clean
```

(revised: #87's choices, j329; the example was a start-kept cut with a
PR term, both ruled out below.)

- Its terms are `branch <name>`, `worktree <clean|dirty N changed|missing|?>`
  (revised: jobs op fields; was `dirty N files`, see C2 item 7)
  and `PR <repo>#<n>` (or `PRs <n>`, when several); the PR term only
  once jobs and PRs are joined (revised: #87's choices, j329, below).
- (revised: jobs op fields) The `worktree` term's state comes from the
  `worktree` op, one job per ask. Until one ask can answer every job
  (section 9, Q-P9), the deck asks only for rows in sight (and a
  row out of sight that the oldest value counts, "A row is in sight as
  laid out with the sections' own age" and "A row drawn with the
  counted age counts too", below), and a row
  reads `worktree …` until its answer arrives. A snapshot asks for every
  row it prints. In both cases the deck asks only for a row whose job
  records a worktree (a non-empty string, as in C2 item 7); every other
  row reads `worktree -` with no ask. The op's answer maps as in C2:
  `clean`, `dirty N changed`, `missing`, and `?` for a failed or
  refused one. A snapshot's asks run within its existing wait: a
  section still being read after 120 s is drawn `…`
  (`fleet-deck/README.md` :896). Each ask also has its own wait, W in
  C.1a (30 s for the `worktrees` section's class at agent-fabric
  47e13baea): a row whose ask ran out W unanswered reads `worktree ?`,
  and one still being read when the snapshot's wait ends reads
  `worktree …`; neither ever reads `clean` (revised: #84 r2). C.1a
  checks the `?` case and that no unanswered row reads `clean`; the
  `…` case at the snapshot's end is reached only by asks that together
  outlast its 120 s, which no fixture forces until the deck's asks are
  built (section 19, open), so it has no check yet (revised: #84 r3).
  How many rows one account can answer within the snapshot's 120 s
  wait, or each within W, is not promised. (revised: built; #90 r1) An
  account whose control agent runs agent-fabric d8686a11 or later
  answers `worktree` asks beside its loop
  (`tools/fabric/control/agentd.py` :307, `BESIDE_LOOP_OPS`); one that
  runs older code answers them in turn. (revised:
  Q-P9 answered) The first step is the op beside the loop, so one
  account answers the rows' asks side by side; one ask for every job
  comes only if the rows in sight are still not each answered within
  W (section 9, Q-P9; H6; revised: #84 r4). The first step changes nothing in what the deck asks or
  shows. (#82 r1) The deck does not wait for one row's answer before it
  asks for the next row in sight, so a slow row delays only itself
  once the account answers side by side.
- An unknown term reads `-`, and an unread one `…`. A job with no
  recorded branch or worktree reads `branch -` and `worktree -`: unknown,
  never `clean` (python-dev-01, REPLY 01a25198-4728, Q-P3).
- A branch that matches no PR reads `no PR`: a value, not a failure. An
  artifact's bare `#N` whose repository cannot be told reads
  `PR #N (repository not known)`: never a guess (Q-P4).
- Its terms drop on a narrow screen in the order PR, worktree, branch,
  and the line ends `…` where cut. (revised: #87's choices, j329: the
  order is now the branch cut first, then the worktree term dropped,
  and the branch is never dropped; see "Narrow width" below.)
- Closed jobs get no second line (history, and 200+ rows). They are
  still selectable.

(revised: #87's choices, j329) Choices that #87 (rust-ui-dev-01 j403,
head 09f2e02f) made where this text was silent, ruled here. Required:
- **No PR term until the join exists.** Until jobs and PRs are joined
  (Q-P4), the line has no `PR` term at all: it ends after the worktree
  term. #87 draws `PR -`. On this line `branch -` and `worktree -` mean
  "none on record", so a person reads `PR -` as "this job has no PR".
  That is false for every job that has one, and it is printed on every
  row (Nielsen's consistency heuristic: one mark, one meaning on one
  line). Job detail already says the honest thing (`not sent yet: jobs
  and PRs are not joined yet`). The term comes back, in the forms
  above, when the join is built.
- **Narrow width.** The branch is cut first, down to 16 cells, the
  `…` included, while that keeps the other terms whole. Then the
  worktree term drops whole, the line ends ` · …` (as #87 does), and
  the branch again takes as much of its end as fits before ` · …`.
  The branch itself is never dropped. The cut keeps
  the branch's **end**, with `…` in front: `branch …feat/j329-fleet-deck-87-confirm-or-change`.
  Every branch on one agent's view begins with the same
  `<host>/<login>/` (the fleet's branch rule), which the view's title
  line already names. A cut that keeps the start (#87:
  `branch develop-qzapp/ux-designer-01/f…`) therefore shows the same
  text on every row and tells the rows apart by nothing. Where even 16
  cells and ` · …` do not fit, the line is `branch …` and as much of
  the end as fits, with no ` · …`; it never shows the start.
- **`dirty` with no usable count reads `worktree dirty`**, with no
  number. This covers a `changed` that is absent or not a positive
  integer (0 or less, a string, a boolean): the op's contract gives `dirty` only with at least one changed
  path (agent-fabric `tools/fabric/control/worktree.py` CONTRACT), so
  `dirty 0 changed` contradicts itself. #87 draws `dirty 0 changed`.
  Job detail reads `dirty` alone in the same cases.
- **A reply the deck cannot read is a failure** (as #87 does): not an
  object, a `status` other than `ok`, `failed` or `refused`, or a
  `state` other than `clean`, `dirty` or `missing`. It reads
  `worktree ?` here and `not read: <why>` in job detail, never `clean`.
  The deck's own `<why>` words are proposals for language-culture.
- **Re-asking** (as #87 does): a row in sight is asked again once its
  answer is older than the `worktrees` section's TTL (60 s at
  agent-fabric 47e13baea), only while the pane is focused. `r` makes
  every answered row of the view due at once, so a row out of sight is
  asked as soon as it comes into sight. While a re-ask is out, the row keeps
  its last reading. A re-ask that fails or runs out W replaces it with
  `?`. An answer that comes after W does not replace the `?`: the
  ask's own `--timeout` is W, so such an answer is a race, and the row
  is read again at the next ask.
- **Each worktree reading of a row in sight, or of job detail's job,
  counts toward the status line's oldest value**: on the agent view, the readings of the rows
  asked for (the rows in sight, below); on job detail, its one reading.
  Its age is the time since its answer came. Only a reading that shows
  a state (`clean`, `dirty`, `missing`) counts. A `?`, `…` or `-` shows
  no value and does not count, and nor does a kept reading of a row out
  of sight. Section 2 says the status line names the oldest value's
  age. A reading kept while its re-ask is out, or in a pane that is not
  focused, or of a row scrolled back into sight after a while, can be
  older than every section, so leaving it out lets the line state a
  younger age than a value on screen. (revised: j330) #87 counts them
  at 8d645fa6; it counted only the sections' records when this was
  ruled. Two exceptions, ruled for #87 (j330, REPLY 01a27b76 to
  rust-ui-dev-01's QUESTION 01a27b75), and a rule the first one needs
  (#89 r3), all of which can make the line read older, never younger:
  - **A row is in sight as laid out with the sections' own age.** On a
    narrow pane, an older reading's age can lengthen the title line,
    move the host below it and take the last row in sight out of sight,
    the very row holding that reading (#87 r2 F5; for example
    language-culture-en at width 44, height 12). With the sections'
    younger age the title is shorter and the row is back, so no age
    agrees with the screen. That reading still counts, and the line
    keeps the older age with the row out of sight. Only there, and on
    the way the next bullet lays out, does a reading of a row out of
    sight count. The younger age would name an
    age younger than a value the line governs. Scrolling the row back
    would move the view against the person's own scroll, which the
    selection rules above forbid. The older age only claims less than
    is known. (revised: #89 r1 F2) **Such a row is asked as a row in
    sight is**: re-asked once its answer passes the TTL, and made due
    by `r`. Otherwise nothing refreshes the reading the line counts,
    and its age climbs on a focused pane until the person scrolls.
    Where the fresh answer's younger age makes the title shorter, the
    row comes back into sight. The view still does not scroll for it,
    except that a row selected by ↑/↓ is kept in sight as the
    selection rules above say.
  - **A row drawn with the counted age counts too** (revised: #89 r3
    F8, F9). An older age can be shorter in cells than the sections'
    age (`10 s ago` is 8 cells, `1 h ago` and `2 d ago` 7), and a
    shorter title can show a row that the sections' age does not,
    whose reading may be older still. That happens whenever a reading's
    age has fewer cells than the sections' age, for example `1 h ago`
    beside `10 s ago`, as after scrolling back to a row (#89 r4 F9). So the line is laid out
    with the age counted, every reading drawn there counts as well,
    and where that brings an older one it is laid out again with it,
    until a layout draws no reading older than its age. It ends: a
    longer age draws no row the layout before it did not, and an age
    of the same length draws the same rows, so it can go on only while
    the age gets shorter, at most a few times. A row counted on the
    way and then out of sight is kept and asked as the first
    exception says. The line is never younger than a reading drawn.
  - **A row's `clean`, `dirty` or `missing` reading counts even where
    its worktree term is not drawn**: dropped behind ` · …`, or cut
    with the line down to the branch alone (Narrow width, above). The
    row shows no state, but it is asked for, and its reading is the
    deck's to age. Counting only the terms drawn would make the line's
    age hang on where the line is cut, for no gain a person would
    notice. A `?`, `…` or `-` still does not count, drawn or not
    (#89 r1 F5).
- **For the worktree ask, a row is in sight when either of its lines
  is** (as #87 does): a row whose second line alone shows is asked, and
  so is one whose first line alone shows. This is the ask's rule only.
  A row counted out of sight under the oldest value's first exception,
  or on the way its next bullet lays out (above), is asked too (#89
  r2, r4).
  The selection rules above (↑/↓ after a scroll) still key on a row's
  first line. In C.1a, the pane shows whole rows, so the count "the
  third row in sight" is unchanged.

Acceptance C.1b, below, checks the PR term, the narrow width, the
count and the oldest value.

### C2. Job detail

Enter on a job row opens it, full screen in the same pane. Sections, in
order:

1. Title line: `<login> @ <host> · <job id> · <state> · <priority>`, then
   the title, wrapped whole.
2. Project and topic.
3. Source: `self`, `owner` or `REQUEST <message id>`.
4. Waiting: `blocked on` in the agent's words, and each checkable blocker
   with its state (`pr:BlueTeam-OU/interweave#859 merged`,
   `job:rust-ui-dev-02/j238 waiting`), cleared ones marked `cleared`.
5. Artifacts, one per line, as written.
6. Branch: name, commits ahead, and whether it is pushed; wherever it
   shows push or ahead words, with the time they were known: `pushed
   as of 17:20Z`, `not pushed, ahead 2 of the default branch as of …` (revised: jobs op fields; the forms
   are listed below). The time is when the account last learnt the
   remote's state: the deck never fetches (ADR-046 rules 3-4), so
   "pushed" without its time would claim more than is known.
   (revised: jobs op fields) The name comes from the jobs op's `branch`.
   Ahead and pushed come from the account's `worktree` op (`ahead`,
   `pushed`), read on the same terms as item 7's state. The op counts
   `ahead` from two different bases. When `pushed` is true, it counts
   commits beyond the branch's pushed ref. Otherwise it counts commits
   beyond the remote's default branch. So the line names the base. The
   line reads, one case each:
   - `pushed` true: `pushed, ahead N of the pushed branch`, or just
     `pushed` when N is 0;
   - `pushed` false: `not pushed, ahead N of the default branch`;
   - `pushed` null (the op could not look the branch up): `push state
     unknown`, then `, ahead N of the default branch` when `ahead` is a
     number;
   - `ahead` null (no remote ref to count from): the push words alone,
     then `, ahead unknown`;
   - `state` `missing`: the op sends neither value, so Branch shows the
     name alone, and item 7 says the worktree is missing;
   - the op fails or refuses, for a job with a branch name: Branch
     shows the name, then `not read: <why>`, and Worktree points at it,
     `not read (see Branch)`, under the said-once rule below;
   - the job's `branch` is `null` or empty while its `worktree` is a
     path: Branch reads `none on record`, and the op's `ahead` and
     `pushed` are not shown, since they would describe no recorded
     branch. The op is still asked, for item 7's state. If it fails or
     refuses, Worktree reads `not read: <why>` whole and Branch stays
     `none on record`.

   An unknown value is never shown as `not pushed` or `ahead 0`.
   (revised: Q-P8 answered; #82 r1) Each line then ends with the op's
   optional `fetched`: the last time the remote-tracking ref that
   `ahead` counts from moved, read from that ref's own log. That ref is
   the branch's pushed ref when `pushed` is true, else the ref the
   remote's HEAD names (`origin/main`; the op's own fallback where the
   clone has no `origin/HEAD`), never a move of `origin/HEAD` itself,
   except where `origin/HEAD` is a plain ref and not a symbolic ref: it
   is then itself the ref `ahead` counts from, and its own log is read
   (`worktree.py` :234-236 at agent-fabric d8686a11; #90 r1). A symbolic
   `origin/HEAD`'s own moves are never the time (#90 r2), for a fetch does not move it by default (unless
   `remote.<name>.followRemoteHEAD` is `always`) and `git remote
   set-head` moves it on its own; its log is read only for its `clone:`
   entry, below. A clone writes no log for the ref it names, so until a fetch
   moves it the time is the clone's own (the `clone:` entry of the
   remote HEAD's log): the clone read the remote then. It is never the
   time of the read, and never the time of a fetch that did not move
   that ref (#82 r2). The ending reads, one case each:
   - `fetched` a time: `as of 17:20Z`, the hour and minute in UTC, cut
     to the minute and never rounded up, with the date first (`as of
     2026-12-12 17:20Z`) when it is not today's UTC date;
   - `fetched` null (the op cannot tell: the ref has no log and there
     is no clone entry, or `ahead` has no ref to count from): `, time
     not known` in place of `as of …`, so `pushed, time not known`;
   - `fetched` an ISO 8601 time with another offset: shown converted
     to UTC, as above;
   - `fetched` present but not a time with a zone (any other string, a
     number): `, time not read: fetched is not a time`; the push and
     ahead words stay, since they were read;
   - the key absent (an account whose op predates it): `as of
     <login>'s last fetch`, with no time.

   The ending follows push or ahead words only: where Branch shows
   neither (`missing`, `not read`, `none on record`) it has none.
   The time can be older than the account's knowledge, never newer: a
   fetch that finds the ref unchanged leaves its log as it was, so the
   line then says less than is known. A fetch of other refs (a PR's
   ref, another remote, another branch) does not move the time, and a fetch from the main checkout or a
   sibling worktree that moves the ref moves it too, since the
   remote-tracking refs and their logs are the repository's, not the
   worktree's. A time the op cannot read for any reason other than a
   missing log fails the op, and
   Branch reads `not read: <why>` as above.
   Left open, deliberately: `not pushed` rests on a pushed ref that is
   absent, which no log dates, so it reads with the default branch's
   time. A fetch of the default branch alone, after the branch was
   pushed from another clone, can leave `not pushed as of <time>`
   wrong at that time; the deck cannot tell it from a true `not
   pushed`. Likewise, on an account that turned ref logging off after
   the clone (`core.logAllRefUpdates` false), a pushed ref made later
   has no log and takes the clone's time, from before the branch
   existed: older, as promised, but not a time the line was true at.

7. Worktree: the path on its own line, with nothing else on it, so it can
   be selected and copied whole; then its state (`clean`,
   `dirty: 3 changed` (revised: jobs op fields; the op counts changed
   paths, and an untracked folder is one), `missing`, which means the
   path does not exist).
   The state is read by the account's own control agent as its own
   login, only while a screen that shows it is open (fabric-coordinator
   ruling Q-C3, REPLY 01a25199-637e). The deck never reads another
   account's checkout itself.
   (revised: jobs op fields) The path is the jobs op's `worktree`. The
   state is the `worktree` op's answer for that job: `clean`, `dirty`
   with its `changed` count, or `missing`. The deck shows `…` until the
   answer arrives, and `not read: <why>` when the op fails or refuses.
   A failed read is never shown as `clean`. The op is asked only for a
   job whose `worktree` is a non-empty string. With the key absent (an
   account whose agent-fabric predates the op) or `null` or empty, it
   is not asked, and the section reads as the next paragraphs say.
   (revised: #87's choices, j329) `dirty` with no usable `changed`
   (absent, or not a positive integer) reads `dirty` alone, as in C1.
   A path wider than the line's room (the pane less the indent) is
   broken, never cut: a cut path cannot
   be used at all. It is broken only after a `/`, the last one that fits
   the line, and a segment wider
   than the line's room (the pane less the indent) is broken at the
   pane's edge. It is never
   broken at a space, which is part of the path (#87 breaks
   `/home/u/my projects/` after `my`). Every part starts in the same
   column as the first, with no extra indent. The cost is that a mouse
   copy across the break carries a line break, so "copied whole" holds
   only for a path that fits one line. Item D (`prefix+t`) is the way
   into a path that does not.
8. PR: one line per PR: `<repo>#<n> <title> · <verdict>`, selectable;
   Enter opens C3.
9. Created and updated, as times.

The selection is on the PR lines (↑/↓ between them). With no PR, ↑/↓
scroll. `[` and `]` jump to the previous and next section heading.

States: a section whose data is not read reads `…`, and a failed one
`not read: <why>` (or `see top`, E). When the job is no longer listed at
a refresh, the screen keeps its last values in DIM under a line
`<job id> is no longer listed by <login>'s jobs (as of <time>)`: the
line first, then the values. With no last value to keep, the line
alone (revised: #83, its deviation 3, which is this text). Esc still
goes back. D's key stays named there: pressing it gives D's
not-open-job notice, which is the answer the person needs.

A section can also be empty because its source does not carry it.
That is neither `…` nor a failure, and each reason is said once
(revised: phase 1), in one of two words:
- `not kept: <why>` when the source holds no such value: a job found
  only in the closed list, whose list keeps no source, waiting,
  artifacts, branch, worktree, PR, creation time or priority. Example:
  `not kept: the closed jobs list does not keep it`.
- `not sent yet: <why>` when the value exists on the account, or can be
  derived there, and the ops do not send it yet. This covers an open
  job's creation time (section 9) and its PRs, whose job ↔ PR join the
  ops do not make yet (Q-P4). Example: `not sent yet: the jobs op does
  not send it`; for PRs, `not sent yet: jobs and PRs are not joined
  yet`. (revised: jobs op fields) An open job's branch and worktree are
  sent now (section 9, Q-P2). They take this word only when the key is
  absent from the job, which happens on an account whose jobs op
  predates the change. That is the case D.6 checks.

(revised: jobs op fields) An open job whose `branch` or `worktree` is
present and `null` or empty has none on record (a queued job, for one). That is
a value, neither `not kept` nor `not sent yet`, and the section reads
`none on record` in DIM. It is said in each section where it holds and
is never pointed at, since it is not a reason. C1's second line shows
the same state as `branch -` and `worktree -`, and D's line reads `job
<id> has no worktree on record` (section 6). With no worktree on
record, Branch shows the name alone: the `worktree` op answers only for
a job that records a worktree, so it is not asked. Proposed words;
language-culture's to settle.

A section both words fit (a closed job's branch) reads `not kept`: the
value would be missing even once the op sends it. The first section
with a reason reads it whole; each later section with the same reason
reads `not kept (see <first section>)` or `not sent yet (see <first
section>)`. In a section with more than one value (Created and
updated), only the missing value's line carries the word, and the
other lines show their values: `created: not kept (see Source)`. Phase
1's `not read (see Working jobs)` is the same pattern for a failure.

A closed-only job's title has no `· <priority>` (revised: phase 1):
the closed list does not keep it, and phase 1's `?` there reads as a
failure.

A job found only in the closed list while the open list is not read
gets one line under the title (built in phase 1, kept): the open list
was not read, and a reopened job still shows closed here. No banner
ever stands above a found job: its own list was read, so at most one
list failed, and a banner needs two (section 10). The line takes the
open list's mark:
- failed: `? open jobs not read: <cause>. <remedy> A reopened job still
  shows closed here.`, with the cause under the cause rule (section 10)
  and `<remedy>` only for a cause whose remedy the deck knows; the line
  wraps whole, never cut;
- not read yet: `… open jobs not read yet; a reopened job still shows
  closed here` (built in phase 1, kept);
- failed for the cause the stale line above it already gives (the
  closed list stale for the same reason): `? open jobs not read (same
  cause as above). A reopened job still shows closed here.`, so the
  cause is said once (revised: phase 1). The stale line above then
  carries the cause and its remedy under the cause rule.

Title line at narrow width (revised: phase 1). This drop order is job
detail's. Its title line is built like every view's status line: the
title, then the status (`live` or
`snapshot`, then `oldest value <age>`, `from cache, <age>` or `nothing
read yet`), then ` · reading <sections>` while a read is under way. A
paused view leads with `PAUSED · <age>`, then the title, then the hint
(`not focused` or `press a key to go live`) (F13). When the line does
not fit, parts give way whole in this order until it does
(revised: narrow, from step 5):
1. the paused hint;
2. ` · reading <sections>`;
3. ` · <priority>`;
4. ` @ <host>` (the agent view names it);
5. the status words take their short form (below), and keep it at
   every later step;
6. the login moves to the start of line 2;
7. the state moves to line 2, after the login;
8. the job id moves to line 2, after the login and before the state,
   and line 1 is the status words alone;
9. the status words are cut from their end, only on a pane narrower
   than they are (section 2).
Nothing but the paused hint, the reading tail, the priority and the
host leaves the screen: the rest moves down whole, and the age never
leaves the status words (section 2).

Line 2 then reads `<login>[ · <job id>][ · <state>] · ` followed by the
job's title, which wraps whole after it (where the title was not read,
line 2 is what moved down, alone). As below A2's line 1, a part that
does not fit after the one before it starts a new line whole, so on a
20-column pane `ux-designer-01` takes a line and `j273 · delivered`
the next (`ux-designer-01 · j273` is 21 cells). The login is cut only on a pane narrower than the login alone,
in its middle, keeping its last three cells, as A2 gives.

Line 1 here names the job: a job id names a job only with its login
(`job:rust-ui-dev-02/j238`), so the login moves down whole and is never
cut while it fits a line of its own. Here it moves down first, because
the person came from that agent's view and the id and state are what
tell this screen from the next. The agent view keeps its login on line
1 longer (A2), because there the login is what names the screen.

**The status words' short form (revised: narrow).** Every status line
that gives up parts in order (this one and A2's) has a short form of
its status words. It drops the words around the age and keeps what
tells the states apart. There are six inputs with an age, and three
without:

| long form | short form |
|---|---|
| `live · oldest value 3 min ago` | `live · 3 min ago` |
| `snapshot · oldest value 3 min ago` | `snapshot · 3 min ago` |
| `PAUSED · oldest value 3 min ago` | `PAUSED · 3 min ago` |
| `live · from cache, 3 min ago` | `live · cached 3 min ago` |
| `snapshot · from cache, 3 min ago` | `snapshot · cached 3 min ago` |
| `PAUSED · from cache, 3 min ago` | `PAUSED · cached 3 min ago` |
| `<mode> · nothing read yet` | the same |

The short form keeps the age, and `cached` with it. Once a line takes
the short form, the later steps keep it, even where moving a part down
would leave room for the long form again: each width has one result.
The words are proposals for language-culture; H5 (section 13) is the
hypothesis they rest on.

At 40 columns, as `ux-designer-01`, job detail's line 1 is `j273 ·
active · snapshot · 36 s ago` (step 6), and line 2 begins
`ux-designer-01 · `. `j1351 · delivered · snapshot · 23 min ago` is 41
cells, so at 40 line 1 is `j1351 · snapshot · 23 min ago` and line 2
begins `ux-designer-01 · delivered · ` (step 7). Paused at 40, line 1
is `PAUSED · 3 min ago · j273 · active` and line 2 begins
`ux-designer-01 · `. These were walked over the same grid as A2's.

**Left out:** the job's state log. `tools/fabric/control/jobs.py` :178 keeps it on
the account on purpose. fabric-coordinator calls that the one
deliberate omission, and python-dev-01 advises against sending it (Q-P2).

### C3. PR detail, imported and shown as formatted text

Opens from: a PR line in job detail, a PR row in the agent view's PRs
section, or a PR row in the PRs view (C5). The same screen in all three.

Content, in order (the owner chose all four groups):

1. **Header**: `<repo>#<n> · <open|draft|merged <time>|closed>`, the title
   wrapped whole, then the author agent (`AI <persona>, <role>` where
   known, else the GitHub login), the head and base branch, and the job id
   where joined.
2. **Gate facts**: work and fix commits, against the minimum (`6 work,
   2 fix, minimum 8`), checks (`passing`, `failing: <names>`,
   `running`), review on the head (`clean at <sha>`, `none`, `stale`),
   armed or not, queue position, and the gate's verdict in its words.
3. **Description**: the PR body, Markdown drawn for a terminal:
   - a heading: BOLD, with its `#` marks kept as text;
   - a list: `•` or the number, wrapped with a hanging indent;
   - code: indented four cells with a `│` gutter, never wrapped into
     prose; a long line is cut with `…`, and `→` scrolls it (suggestion);
   - a table: aligned columns when it fits, otherwise each row as
     `header: value` lines;
   - a link: its text, then the URL in `<…>`, so the URL is visible and
     can be Ctrl+clicked;
   - an image: `[image: <alt>]`;
   - HTML: its tags drawn as text, never interpreted;
   - a quote: `│ ` before each line.
4. **Reviews and threads**, newest first. Each: author, state
   (`approved`, `changes requested`, `commented`), time, body drawn as
   in 3. Open threads first, each with its file:line; resolved threads
   counted (`4 resolved, not shown`).
5. **Commits**, oldest first: short sha, subject, and its kind (`work`,
   `review-fix`, `merge`). Then the **files changed**: path,
   `+added -removed`.

`[`/`]` jump between these five sections, because a PR can be long.
Scrolling is PgUp/PgDn and ↑/↓ by line. There is no selection.

Every list (reviews, threads, commits, files) is read up to a cap.
A list that was cut ends with a line `showing <n> of <m>: the rest was
not read`, so a cut list never reads as the whole (Q-P6).

**States.**
- Loading: the header from the PR row the person came from, drawn at
  once; each section below `… reading from GitHub`.
- Failed: per section, `not read: <why>`, then `r retries`.
- Stale: a section's heading carries `~ <age>`.
- The PR merges or closes while shown: the header's state changes at the
  next refresh. The screen stays open and the scroll position is kept
  (F15).
- The PR is gone (renumbered, deleted, or no access): `not read: <why>`
  under the header, and Esc goes back.

**Untrusted.** InterWeave is public; anyone can write a body or a review.
Section 2's untrusted-text rule applies in full. A link is followed only
on a person's click, by herdr's own link handling.

**Ctrl+click on a PR URL** anywhere in the deck may open this screen,
through a herdr `[[link_handlers]]` action (`plugins.mdx` :94). Whether
and how is rust-ui-dev's choice (a suggestion here).

### C4. Back, focus and the three contexts

The agent view opens in three contexts:
- (a) from the board (Enter);
- (b) as an overlay (`prefix+a` on a tab without an agent pane);
- (c) in the account tab's agent pane.

Depth is **agent view → job detail → PR detail**, the same in all three.

- Esc or Backspace goes back one level, in every context.
- At the agent view's top level, today's behaviour stays: (a) back to the
  board; (b) Esc closes the overlay; (c) Esc does nothing, and the footer
  names `prefix+a`.
- `q` closes the pane at any depth in (a) and (b); in (c) it does
  nothing, as today.
- Going back puts the selection on the row that was opened (F12, F14).

### C5. The PRs view: every repository, and rows that open

> (finding 8: InterWeave's PRs never show)

- Reads the PRs of every registered project's repository, not only
  agent-fabric's (allowed: fabric-coordinator ruling Q-C4, REPLY
  01a25199-637e). The repositories come from `projects/registry.json`
  (16 projects on 2026-12-07). At that count the read is costly
  (python-dev-01: C3 past about ten), so it is read only while the PRs
  view is open. One repository that fails never hides the rest: its
  line reads `<repo>: not read: <why>`. Until it is built, the line
  `agent-fabric only: other repositories are not read` stays.
- The board's PR column keeps its source today. While that source is
  agent-fabric's alone, the column's title reads `PR af`, and the
  footer's key line says what `af` means once (on a narrow pane that
  note is the first to leave the key line, K; revised: #76 review). A `-` there must not
  read as "no PR anywhere".
- Grouped by owner, as now. Each PR row names its repository first
  (`interweave#859`) and its job id where joined (`j250`).
- A pushed branch without a PR is listed by name in DIM under its owner
  (`branch develop-qzapp/…/feat/j267-… · no PR`), not only counted.
- A PR row is selectable (↑/↓). Enter opens C3, and Esc returns to the
  PRs view with that row selected.

**Acceptance (C).**
- C.1 `snapshot agent <login> --width 120` as `user`: each working and
  delivered job has its second line, with branch and worktree terms
  or `-`, and a PR term only once jobs and PRs are joined (revised:
  #87's choices, j329).
- C.1a (revised: jobs op fields) `snapshot agent` on fixtures: seven
  open jobs, six recording a worktree and one with `worktree` `null`,
  with canned `worktree` replies `clean`, dirty with `changed` 3,
  `missing`, `failed`, `refused`, and one never answered. The ask's
  wait, W below, is fleet.py's own: the `worktree` ask runs `fabric-ctl
  ... --timeout <ctl wait>`, and a section's ctl wait is the first number
  of its class in `COST_CLASSES` (agent-fabric `tools/fabric/fleet.py`
  at 47e13baea: 30 s for C2, the `worktrees` section's class; the 120 s
  beside it bounds the whole program, not the ask). An ask unanswered
  at W is a failed row, drawn `?` (C1). The rows print `worktree clean`,
  `worktree dirty 3 changed`, `worktree missing`, `worktree ?`,
  `worktree ?`, `worktree ?` (the unanswered one, once W ended) and
  `worktree -`. The op is asked six times, never for the null row, and
  the snapshot exits 0 when its wait ends. The unanswered row never
  prints `clean` or `-`.
  In the running view, with ten rows that each record a worktree and a
  pane that shows five and stays focused throughout (a resting pane
  does not refresh), the op is asked only for the rows in sight. A row
  whose reply has not come reads `worktree …`, never `clean`, until its
  reply comes or W ends, when it reads `worktree ?`. (#82 r2-r5) The
  deck's asks for the rows in sight are out together, and a slow row
  delays only itself (C1): the canned op answers none of the five until
  it has received all five asks, in whatever order they come; it then
  answers four and never answers the one for the third row in sight,
  counted from the top of the pane, whichever place its ask had in the
  order received (#82 r6). Times count from the view opening. At
  W - 10 s (20 s with W at 30 s) the four
  show their canned states and the third row in sight reads
  `worktree …`. The check fails if any of the four still reads
  `worktree …` then: a deck that waits for one answer before its next
  ask never gets one, and a deck that draws the rows only once all five
  are answered shows none of them. It also fails if the third row
  reads anything but `worktree …` before W - 10 s, or anything but
  `worktree ?` at W + 30 s; the 30 s is the fixture's margin, not a
  promised redraw time (revised: #84 r1-r2; a release at 130 s, then a
  wait read as 120 s, both fell after the ask's own 30 s, so a correct
  deck failed).
- C.1b (revised: #87's choices, j329) On a fixture whose job records
  the branch `develop-qzapp/ux-designer-01/feat/j329-fleet-deck-87-confirm-or-change`
  and whose canned reply is dirty with `changed` 3, the second line reads:
  - at `--width 120`: `        branch develop-qzapp/ux-designer-01/feat/j329-fleet-deck-87-confirm-or-change · worktree dirty 3 changed`, with no `PR` term;
  - at `--width 80`: `        branch …/j329-fleet-deck-87-confirm-or-change · worktree dirty 3 changed`;
  - at `--width 58`: `        branch …nfirm-or-change · worktree dirty 3 changed` (the 16 cells, `…` included);
  - at `--width 57`: `        branch …/j329-fleet-deck-87-confirm-or-change · …` (the worktree dropped, the branch longer again);
  - at `--width 40`: `        branch …87-confirm-or-change · …`;
  - at `--width 35`: `        branch …nfirm-or-change · …`;
  - at `--width 34`: `        branch …-confirm-or-change` (no ` · …`);
  - at `--width 24`: `        branch …r-change`.

  With `changed` 0, absent, or `"3"` (a string), the term reads
  `worktree dirty`. The check fails if any width shows `PR -`,
  `develop-qzapp/ux` after a cut, or `dirty 0 changed`. In C.1, the
  terms are branch and worktree, with no PR term until Q-P4's join.

  Oldest value, in the running view on fixtures with an injected clock
  that stands still for the whole check, the pane focused, and every
  ask the fixture holds sent less than W before (so none runs out). The
  sections were read 10 s ago. In sight: row A shows a reading answered
  70 s ago, its re-ask out and held; row B shows one answered 40 s ago,
  under the TTL, with no ask out; row C reads `worktree ?` from a
  failure 5 min ago, has just scrolled into sight, and its re-ask is
  out and held. Out of sight: row D holds a reading answered 10 min
  ago. The status line reads `oldest value 1 min ago`. It fails at
  `40 s ago` (A left out), `10 s ago` (every worktree reading left
  out, as #87 did before 8d645fa6), `5 min ago` (C's `?` counted) and `10 min
  ago` (D counted). Then `r` is pressed, the clock still standing: B
  is marked due and asked, and its ask is held. The line still reads
  `oldest value 1 min ago`. Any other age fails: marking a row due
  does not age its reading.

  (revised: j330) The two exceptions and the rule between them, on the
  same kind of fixture, the clock standing:
  - Narrow pane (revised: #89 r1 F4, the fixture of #87's
    `test_the_age_drawn_is_never_younger_than_a_reading_in_sight_at_any_size`):
    login `alice`, ten queued job rows `j1` to `j10`, each with a
    branch and a worktree. `j5` holds a `clean` reading answered
    10 min ago, and every other row one answered 1 s ago, the
    sections read as recently. With the
    host `h`, and again with `develop-qzapp-a-long-host-name`, at
    every width from 20 to 60 and every height from 12 to 29, from the
    top of the view, line 1's age is `10 min ago` (in its long or its
    short form) whenever `j5` is in sight as laid out with the
    sections' age. It fails if line 1 states a younger age while `j5`
    is drawn, or `10 min ago` while `j5` is out of sight in both
    layouts. Across the sizes, each of three cases must occur at least
    once, or the fixture failed to test the exception: `j5` in sight
    and counted; `j5` out of sight and counted; `j5` out of sight and
    not counted. In the second case, the first row in sight is the
    same with either age (the view did not scroll), and `j5` is
    asked, its answer being past the TTL; a fresh `clean` answer to
    that ask brings `j5` back into sight and line 1 to the younger
    age.
  - Shorter older age (revised: #89 r3 F8; j344: `j5`, not `j10`,
    which no size here draws from the top, `j6` being the lowest row
    drawn): the narrow-pane fixture
    with the sections read 10 s ago, `j3` holding a `clean` reading
    answered 1 h ago, `j5` one answered 2 h ago, and every other row
    one answered 1 s ago, on the same hosts and sizes, from the top.
    Whenever `j5` is drawn, line 1's age is `2 h ago`, and whenever
    `j3` is drawn and `j5` is not, `1 h ago`. It fails if line 1
    states an age younger than a reading drawn. Across the sizes, the
    case "`j5` drawn with the 7-cell age and not with the sections'
    8-cell `10 s ago`" must occur at least once, or the fixture failed
    to test the rule. (revised: #89 r4 F10) Then again with `j5`
    answered 10 h ago (8 cells): wherever `j5` is drawn with `1 h ago`
    and not with `10 s ago`, line 1 reads `10 h ago` with `j5` out of
    sight, the first row in sight is the same as with `1 h ago`, and
    `j5` is asked, its answer being past the TTL. That case must occur
    at least once. It fails at `1 h ago`, or if `j5` is not asked.
  - Term not drawn (revised: #89 r1 F1, F5): the C.1b fixture's job
    for login `alice` on host `h`, its `dirty` reading answered 3 min
    ago, the sections read 10 s ago and every other reading younger
    than that. At widths 57, 40 and 24, where its
    worktree term is not drawn, line 1's age is `3 min ago`, in its
    long or its short form as section 2's narrow order gives it. It
    fails at any younger age. With the job's reading a `?` from a
    failure 3 min ago instead, line 1's age is `10 s ago`, at each of
    the three widths.
- C.2 `snapshot job <login> <jN>` (new; see section 8) prints C2's nine
  sections in order.
- C.2a (revised: jobs op fields) `snapshot job` on fixtures: an open
  job's jobs-op record, and a canned `worktree` op reply in place of the
  account's, so no live account decides the outcome. For each, the
  Branch and Worktree sections print:

  | jobs op `branch` / `worktree` | `worktree` op reply | Branch | Worktree |
  |---|---|---|---|
  | strings | ok, clean, `pushed` true, `ahead` 0 | name; `pushed as of <login>'s last fetch` | path alone on its line; `clean` |
  | strings | ok, dirty, `changed` 3, `pushed` true, `ahead` 2 | name; `pushed, ahead 2 of the pushed branch as of …` | path; `dirty: 3 changed` |
  | strings | ok, clean, `pushed` false, `ahead` 4 | name; `not pushed, ahead 4 of the default branch as of …` | path; `clean` |
  | strings | ok, clean, `pushed` null, `ahead` 1 | name; `push state unknown, ahead 1 of the default branch as of …` | path; `clean` |
  | strings | ok, clean, `pushed` false, `ahead` null | name; `not pushed, ahead unknown as of …` | path; `clean` |
  | strings | ok, `missing` | name alone | path; `missing` |
  | strings | failed | name; `not read: <error>` | path; `not read (see Branch)`, never `clean` |
  | strings | refused | name; `not read: <reason>` | path; `not read (see Branch)` |
  | branch `null`, worktree string | ok, clean, `pushed` null, `ahead` 3 | `none on record`, no ahead or push words | path; `clean` |
  | branch `null`, worktree string | failed | `none on record` | path; `not read: <error>` |
  | branch string, worktree `null` | none: the op is not asked | name alone | `none on record` |
  | branch string, worktree `""` | none: the op is not asked | name alone | `none on record` |
  | both `null` | none: the op is not asked | `none on record` | `none on record` |
  | both keys absent | none: the op is not asked | `not sent yet: the jobs op does not send it` | `not sent yet (see Branch)` |

  (revised: Q-P8 answered) The replies above carry no `fetched` key, as
  an op from before Q-P8's build sends them, and `as of …` in them
  stands for `as of <login>'s last fetch` whole, not for an unread
  value. The fixtures below add `fetched` to the reply, with the
  fixture's clock at 2026-12-14T18:00Z. Worktree prints as in the
  table above; Branch prints:

  | jobs op `branch` / `worktree` | `worktree` op reply | Branch |
  |---|---|---|
  | strings | ok, clean, `pushed` true, `ahead` 0, `fetched` 2026-12-14T17:20:05Z | name; `pushed as of 17:20Z` |
  | strings | the same, `fetched` 2026-12-14T17:20:59Z | name; `pushed as of 17:20Z` |
  | strings | the same, `fetched` 2026-12-12T17:20:05Z | name; `pushed as of 2026-12-12 17:20Z` |
  | strings | the same, `fetched` null | name; `pushed, time not known` |
  | strings | the same, `fetched` `"yesterday"` | name; `pushed, time not read: fetched is not a time` |
  | strings | the same, `fetched` 1797283320 (a number) | name; `pushed, time not read: fetched is not a time` |
  | strings | ok, clean, `pushed` false, `ahead` 4, `fetched` 2026-12-14T17:20:05Z | name; `not pushed, ahead 4 of the default branch as of 17:20Z` |
  | strings | ok, clean, `pushed` null, `ahead` 1, `fetched` 2026-12-14T17:20:05Z | name; `push state unknown, ahead 1 of the default branch as of 17:20Z` |
  | strings | ok, clean, `pushed` false, `ahead` null, `fetched` null | name; `not pushed, ahead unknown, time not known` |
  | strings | ok, clean, `pushed` true, `ahead` 0, `fetched` 2026-12-14T18:20:05+01:00 | name; `pushed as of 17:20Z` |
  | strings | ok, `missing`, `fetched` 2026-12-14T17:20:05Z | name alone |
  | branch `null`, worktree string | ok, clean, `pushed` null, `ahead` 3, `fetched` 2026-12-14T17:20:05Z | `none on record` |

  This part fails if any Branch line shows 18:00Z (the read's time) or
  17:21Z (a time rounded up past the reply's), shows a time where
  `fetched` is null or not a time, shows `no fetch on record`, or shows
  any ending (`as of`, `time not known`, `time not read`) where Branch
  has no push or ahead words.

  The check fails if any row shows `clean`, `not pushed` or `ahead 0`
  for a value the reply did not carry, or if the op is asked in the
  last four rows. In every row, PR reads `not sent yet: jobs and PRs
  are not joined yet`. Created's line reads `created: not sent yet`,
  with the reason whole except in the last row, where it reads
  `created: not sent yet (see Branch)`. A snapshot waits for the
  op's answer, so the `…` shown before it is checked in the running
  view instead, with the first fixture's canned reply held back until
  the reviewer releases it, within W - 10 s of the ask (C.1a's W; past
  W the ask has ended and the row reads its failed form, revised: #84
  r2). Until then Branch shows the name and `…`,
  and Worktree the path and `…`, never `clean` or `not pushed`. On
  release, both show the first row's values.
  (revised: #87's choices, j329) The path's break, on the first row's
  fixture with `worktree` `/home/u/my projects/averyveryverylongsegmentwithoutanyslashes/x`,
  at `--width 30`: Worktree's lines are `  /home/u/my projects/`, then
  `  averyveryverylongsegmentwith` and `  outanyslashes/x` (the segment
  broken at the pane's edge), then `  clean`. The check fails if a line
  ends at the space after `my`, or if a part starts in another column
  than the first. At the room's boundary, the path
  `/home/u/projects/fleetdk/wt-9` (29 cells, one more than the 28-cell
  room) at `--width 30` prints `  /home/u/projects/fleetdk/` then
  `  wt-9`. It fails if the path prints on one line, which is cut.
  The path `/home/u/projects/fleetd/wt-9` (28 cells, exactly the room)
  prints on one line, `  /home/u/projects/fleetd/wt-9`; it fails if
  broken.
  With `changed` 0 and state dirty, Worktree reads
  `dirty`, never `dirty: 0 changed`.
- C.3 `snapshot pr <repo>#<n>` prints C3's five sections. A body holding
  ESC, U+202E and an OSC 8 link prints them neutralised.
- C.4 Key sequences F9-F15 (section 7) hold in contexts (a), (b) and (c).
- C.5 `snapshot prs` as `user` lists an InterWeave PR once Q-C4 allows,
  and a pushed branch without a PR by name.
- C.6 For `snapshot job ux-designer-01 j273` (revised: narrow; at 80
  revised: phase 1, C2's title line):
  - at `--width 80`, the status words `snapshot · oldest value <age>`
    are whole on line 1; a ` · reading <sections>` tail, if any, comes
    after them;
  - at `--width 60`, line 1 begins `ux-designer-01 · j273 · <state> ·
    snapshot · `, then the age, in the long form where it fits (a
    state of `?`, for a login whose jobs are not read, with an age of
    8 cells or fewer) or the short form;
  - at `--width 40`, line 1 is `j273 · <state> · snapshot · <age>`,
    and line 2 begins `ux-designer-01 · `;
  - no width from 20 to 200 draws a `…` in the login, the job id or
    the state, or leaves out the job id or the state.
  On a test fixture, paused, with the oldest value `3 min ago` and the
  state `active`: at `--width 40` line 1 is `PAUSED · 3 min ago · j273 ·
  active` and line 2 begins `ux-designer-01 · `; at `--width 28` line 1
  is `PAUSED · 3 min ago · j273` and line 2 begins `ux-designer-01 ·
  active · `.
  The check is written for this login and job id; another login, state
  or id moves the steps by C2's arithmetic (a 25-cell login's line 1
  takes the short form at 80 only when its job id, state and age
  together reach 23 cells or more: `j1351 · delivered` with an age of
  9 cells or more, `j273 · delivered` with 10).

## 6. Item D: the account's shell, with the worktree's path (required; ratified as agent-fabric ADR-046 A 2026-12-13, narrowed 2026-12-14)

> Owner: "a shell in the worktree".

**The ruling.** A view acts on nothing (agent-fabric ADR-046 section 5
rule 4): it calls no herdr socket and takes no action. Opening a shell
is an action, so fabric-coordinator ruled (REPLY 01a25199-637e) that it
needed an amendment. The owner ratified it on 2026-12-13 ("Ratify as
written"), and its hand-over on 2026-12-14; both are ADR-046's
amendments of 2026-12-13, merged on agent-fabric #881 and relayed in
REPLY 01a26e11-e2b0. Rule 4 now allows one action beside the views, on
these conditions (revised: D ratified). Two amendments of 2026-12-14
narrow it: the selection file names the view's process, and the action
opens the account's shell, not a shell in the worktree, and prints the
worktree's path. The owner chose the second in the coordinator's
session ("as you recommend, 2 than 3 later low priority"; ADR-046
amendment history), since a shell started in the worktree would need
a clone over ssh or sudo. So the owner's "a shell in the worktree" is
met for now by the account's shell with the worktree's path in front
of the person (revised: rule 4 of 2026-12-14).
- a person's key fires the action, never the view;
- it is a herdr `[[actions]]` entry that opens a NEW pane running moveto;
- the action takes the job id from the view, never a path, and looks up
  the worktree path again from the jobs data;
- no signed action, and nothing is sent to an agent's session.

How the view hands the job id over is rule 4's per-pane selection
file; this text does not restate its path or modes (revised: D
ratified).

**Behaviour a person gets, once built (revised: D ratified).**
- From job detail, `prefix+t` (`ctrl+6 t`), a herdr key binding, opens
  a **new** pane, a split beside the view. A key pressed inside the view
  reaches only the view, which may not fire an action (ADR-046 rule 4),
  so the key is herdr's, not the view's (revised: plan R1). The footer
  and `?` name the key only where herdr keeps it bound to the action,
  spelled as the operator's configuration spells it (`prefix+t` as the
  setup writes it); herdr's own `config check` is what says it is kept.
  A binding that lists several keys, of which herdr disables some, is
  bound but named nowhere on screen, footer and `?` alike, since which
  key herdr kept cannot be read back; the README says what the action
  does. The setup
  is `fabric-view bind-shell-key` (says whether the key can be bound)
  and `--write` (binds it). A view reads the binding when it opens, so
  a key bound later is named by views opened after it: the setup's
  last line says so beside its `reload-config` (revised: #83, its
  deviation 2). The setup's words, one line per outcome, are in
  "The words" below (revised: j324, language-culture-en's English).
- The view hands over the job id, never a path, through a per-pane
  selection file the action reads (agent-fabric ADR-046 section 5
  rule 4; revised: D ratified). What the person sees of it:
  - `prefix+t` anywhere but on a job detail gives a herdr notice, and
    nothing opens (the first case below).
  - A person who has stayed on job detail any length of time, or who
    has just focused a paused job-detail pane, is never refused as
    stale: the view keeps the hand-over current while it shows the job
    and renews it on focus. Rule 4 names no age at which the action
    refuses a hand-over, so the action has none (revised: D ratified).
  - Every case where the action opens nothing gives a herdr notice
    that says why and what to do. Each case's meaning is below, with
    its words as language-culture-en gave them (REPLY 01a27912, N1-N6;
    revised: j324; N1 and N5 as REPLY 01a27919). Every title starts
    `shell not opened: `, so the person reads what failed before why.
    "Opened" is said of the shell only; in a title "open" is said of a
    job only, as not closed (N5), so N1's title says a job detail is
    "shown", and "open" in a body is the verb for a screen, as `Enter`
    uses it. The action checks in the order listed, and
    the first case that holds is the one the person is told, so a pane
    whose view is gone is never sent "back to the agent view" it no
    longer has. Each notice is herdr's, not the view's footer, since
    the key never reaches the view. A notice's title says why, in at
    most 80 characters, and its body what to do, so herdr's cut at 80
    never takes the remedy away; a title is fixed text with the login
    or id at most, and anything of unbounded length (a cause, herdr's
    error) goes in the body after the remedy, since herdr keeps the
    first 240 characters of a body and cuts the rest. herdr's toast
    delivery is off by default (`ui.toast.delivery`), and with it off
    every notice here is dropped without a trace, so the press would
    end in silence. So the setup binds `prefix+t` only where
    `ui.toast.delivery` is already `"herdr"`. It never changes that
    setting, which is the operator's for every agent's notices; where
    it finds another value it binds nothing and says which setting the
    key needs. While another toast shows, herdr queues the notice
    (server and client) or drops it (a single process); within a
    second of the last notice it drops it in either mode. That is
    herdr's, and no check here claims otherwise (revised: rule 4 of
    2026-12-14).
    - No selection file for the focused pane. Why: no job is open in
      this pane. What to do: open a job, then press the key again.
      Words (N1): `shell not opened: no job detail is shown in this
      pane` /
      `open a job's detail in a fleet view, then try again`.
    - The file is there but not as the view writes it: another owner,
      other permissions (rule 4), or content the action cannot parse
      or that lacks a field rule 4 names (a view killed while
      writing). Why: the action did not find the hand-over the view
      keeps. What to do: open the job's detail again in a running
      fleet view, which writes it again. Words (N2): `shell not
      opened: this pane's job could not be read` / `open the job's
      detail again in a fleet view, then try again`.
    - The process the file names is not running now with the start
      time the file names (rule 4, amended 2026-12-14): the view in
      this pane was killed, or the pane id was reused by another
      program. For the person this is the first case's state: no
      running view shows a job in this pane. Why: no job view runs in
      this pane. What to do: open the job in a running fleet view,
      then press the key again. Words (N3): `shell not opened: no
      running fleet view shows a job in this pane` / `open a job's
      detail in a running fleet view, then try again`. The title stays
      true when a new fleet view runs in the same pane on the board or
      an agent view: in (c), a view killed with `kill -9` leaves its
      file, and a view started again in that shell keeps and removes
      only its own (revised: #86 review F1; title REPLY 01a27924).
    - The jobs data cannot be read at that moment (the account's
      control agent does not answer, or its jobs read fails). Why: the
      cause, in section 10's words for it. What to do: try again once
      the account answers, or meanwhile use the worktree path if job
      detail shows it (below). Words (N4): `shell not opened: the jobs
      of <login> could not be read` / `try again later. Or copy the
      worktree path from the job's detail, if it shows one. Cause:
      <cause>`. The cause is last, so herdr's cut at 240 takes only the
      cause's end.
    - The login or job in the file is no longer listed in the jobs
      data (rule 4). The action reads the account's open jobs only,
      through its control agent, never rule 5's closed-jobs bridge, so
      a job that has closed lands here: the agent view shows it as
      closed when its closed list is read, and the person stops there.
      A login that is no longer placed has no jobs read: the action
      attempts no read for it and gives this notice, not the not-read
      one above. Why: the agent or the job is not in the account's
      open jobs. What to do: go back to the agent view, whose list is
      current after `r`, or to the board if the login itself is gone.
      For a login no longer placed the remedy is the board, since that
      login's agent view has nothing current to go back to (revised:
      #83 review; the one body built sent this case to the agent view
      too). Words (N5), one title and two bodies: `shell not opened:
      <login> has no open job <id>` / for a job gone, `go back to
      the agent view, then press r to read its jobs again`; for a login
      no longer placed, `go back to the board: <login> is no longer
      placed`. Telling the two apart is the build's: the action must
      know which check failed (placement, or the open-jobs read), and
      say the body of that one (revised: j324). The title says "open
      job", since a closed job is still listed in the agent view's
      closed list, and is true of both bodies: a login no longer
      placed has no open jobs read at all (REPLY 01a27919, W1).
    - Every check passed but herdr could not open the pane (the split
      failed). Why: herdr could not split, with herdr's error as the
      detail. What to do: try again; a pane too small to split needs
      room first. Words (N6): `shell not opened: herdr could not split
      this pane` / `close a pane or make this one larger, then try
      again. Reason: <error>`. `<error>` is herdr's output where it
      printed any, and otherwise the deck's (the call timed out or
      could not start, or `exit status <n>`); "Reason:" is true of
      both, and the build need not tell them apart (revised: #86
      review F5; body REPLY 01a27924).
  - The file's age is never a reason to refuse (rule 4: the process
    check, not the age, keeps a left-behind file from opening a pane;
    revised: rule 4 of 2026-12-14).
- Past those checks the action opens a **new** pane running the
  account's own shell: `moveto <account>`, with no clone and no
  `--via`, entered as moveto enters it by default, in the account's
  `~/projects` (rule 4, amended 2026-12-14). The pane does **not**
  start in the worktree: a shell started there would need a clone over
  ssh or sudo, which rule 4 does not allow. The person changes into it
  themselves (revised: rule 4 of 2026-12-14). Whether `enter-ssh`
  takes a worktree is ADR-048's, not decided; if it is, this section
  is revisited to start the pane there.
  - Above the prompt the pane shows the job and, on a line of its own
    with nothing else on it, the worktree's path, escapes stripped
    (rule 8), as job detail shows it (C2, section 5 item 7), so it can
    be copied with the mouse or `ctrl+6 [` and pasted after `cd`. The
    path reaches the pane's command as an argument or as an environment
    entry of its own, never inside a shell string: it is outside text,
    and nothing in it is run (section 2). herdr's plugin pane open takes
    no argument per call, so the build passes account, job and path as
    environment entries (revised: #83, its deviation 1). Words (P1):
    `worktree of job <id>:` then the path alone on the next line.
  - No path to print: the pane still opens, since the account's shell
    is what the person would use anyway, and the line above the prompt
    says why in place of a path. Two cases, told apart by the jobs
    data's worktree field:
    - The field is absent: the account does not send it (C2's `not
      sent yet`). The worktree may well exist; the deck only lacks its
      path, which the account's own job list gives. Words (P2):
      ``job <id>: this account does not send the worktree path; run `fabric-jobs show <id>` to see it``.
    - The field is present and null (or empty), as the jobs op sends
      it for a job whose record has none: no worktree is on record
      for the job (a queued job, for one). Words (P3): `no worktree is
      recorded for job <id>`.

    A worktree on record that is gone from disk is not told
    apart: the action reads only the jobs data, which carries the path
    and not its state (section 9, Q-P3), so the path is printed and
    `cd` itself says it is missing (revised: rule 4 of 2026-12-14).
  - When moveto, or the shell it entered, ends with a non-zero status,
    the pane stays open with one line under what moveto or the shell
    last printed: why it ended, as its status, and that Enter closes
    the pane. Words (H1): `moveto <login> ended with status <n>;
    press Enter to close this pane`. It names moveto, not the
    account's shell, because when moveto refuses no shell ever ran;
    the line sits under moveto's own words, so the name ties the two
    (revised: j324, language-culture-en's point 3, accepted). So moveto's refusal (another host's account
    with no pinned sshd, rule 4) stays readable, a dropped ssh
    connection is said, and an `exit` after a failed command costs
    one Enter, never a dead pane with no word on it. A status of 0
    closes the pane at once, as any shell's `exit`. Why and remedy of
    a refusal are moveto's words (revised: rule 4 of 2026-12-14).
    Where moveto never started, the pane still holds, but H1 would be
    false: after H2 (no valid account), or where calling moveto fails
    to start it (the call raises, and the deck writes `moveto:
    <reason>` itself), the held line is `press Enter to close this
    pane` alone, H1's second half, under the line that says why
    (revised: #86 review F3). The case is the failed call, never a
    status: a shell moveto entered can also end with 127, and gets H1
    with its status (revised: #86 review F9).
- It never types into a running pane, the account tab's shell pane
  included.
- The new pane takes focus, whichever herdr call opens it. It closes
  like any shell (`exit`), or by Enter when held as above. Focus then
  returns where herdr returns it, and the view keeps its job and
  selection (F17, F18).
- No undo is needed: opening a shell changes nothing.

**The words (revised: j324).** language-culture-en gave every string
of item D in REPLY 01a27912 (read against d2f63018, titles measured
with a 25-character login and a 6-character id: the longest, N4, is
73). The notices (N1-N6), the pane's lines (P1-P3) and the held line
(H1) are in place above. The rest, verbatim; `<…>` is filled in by the
build. In a notice (herdr cuts a title at 80 characters and a body at
240), text of unbounded length is always last; the setup's lines are
not cut, and carry `<path>` and S2's `<value>` mid-line (revised: #86
review F8):
- H2, the pane's own refusal when it is given no valid account (not a
  case a person reaches through the action): empty, `no account
  given`; otherwise `not a valid account name: <value>`.
- K1, the `?` row: `open the shell of this job's account in a new
  pane` (50 characters: whole in the 62 cells job detail's `?` leaves
  beside its 18-cell key column at 80 columns, since `help_lines`
  cuts and does not wrap; and true whether the pane then shows a
  path, P1, or why not, P2 or P3, which its own first line says;
  REPLY 01a27919, W2). K2, the footer: `shell`
  (unchanged). K3, the description in the setup's `[[keys.command]]`
  block: `open the account's shell for the selected job`.
- `fabric-view bind-shell-key`, one line per outcome; every refusal
  starts `prefix+t not bound: `:
  - S1, the config cannot be read: `prefix+t not bound: <path> could
    not be read (<error>)`.
  - S2, toast delivery is not `"herdr"`: `prefix+t not bound: the
    key's notices need ui.toast.delivery = "herdr" in <path>, and the
    value is now <value>. Change that setting yourself, then run this
    command again`. Unset, `<value>` is `off (the default)`.
  - S3, not TOML: `prefix+t not bound: <path> is not valid TOML
    (<error>)`.
  - S4, herdr could not check it: ``prefix+t not bound: herdr could
    not check <path>, or ignored the whole file. Run
    `agent-fabric-fleetdeck config check` to see why``.
  - S5, already bound: `fabric.fleet.shell is already bound to <key>;
    nothing written`.
  - S6, bound but some keys disabled: `the action fabric.fleet.shell
    is bound in <path>, but herdr disables some of the keys it lists,
    so the footer and the help screen show none of them. Nothing
    written. To have the key shown, list one key only. herdr said:
    <lines>`.
  - S7, every key disabled: `prefix+t not bound: the action
    fabric.fleet.shell is in <path>, but herdr disables every key it
    lists. Bind it to a key herdr accepts, then run this command
    again. herdr said: <lines>`. Only where herdr disabled every key
    the entry lists; "herdr said:" stands in S6 and S7 alone, where
    the text is always herdr's lines.
  - S7a, the action's entry lists no key (today `key_state` gives it
    as held, `no key`, though herdr disabled nothing; the build tells
    it apart): `prefix+t not bound: the action fabric.fleet.shell is
    in <path>, but its entry lists no key. Add key = "prefix+t" to
    that entry, or remove the entry, then run this command again`
    (revised: #86 review F4; REPLY 01a27924).
  - S8, `prefix+t` cannot be added: `prefix+t not bound: it cannot be
    added to <path>. Reason: <reason>`. `<reason>` is either the
    deck's own (`a [[keys.command]] table added at the end of the file
    would not be valid TOML`) or herdr's lines on the key it would
    disable; "Reason:" is true of both, where "herdr said:" is not
    (language-culture-en's point 4, accepted).
  - S9, free, without `--write`: `prefix+t can be bound: add the lines
    below to <path>, or run this command again with --write:` then the
    block.
  - S10, written: ``prefix+t bound in <path>. Run
    `agent-fabric-fleetdeck server reload-config`; fleet views opened
    after that show the key in their footer``. This is the last line
    this section already requires (#83, its deviation 2), which the
    build lacks (language-culture-en's point 2, accepted; asked of
    rust-ui-dev-01 as REQUEST 01a27893 item c).

language-culture-en's four points, and whether each needs a build
change (revised: #86 review F6):
1. N5's two bodies: build change, yes. `decide` returns `NOT_LISTED`
   for an unplaced login and for a job not in the list alike, and
   `notice` has one body; rust-ui-dev-01, REQUEST 01a27893 item b.
2. S10's last line: build change, yes; REQUEST 01a27893 item c.
3. H1 names moveto: accepted; a string change in `held_line`, and
   the bare held line where moveto never started is a branch in
   `pane_main`, which today always calls `held_line`: build change,
   yes.
4. S8's "Reason:": accepted; a string change only (`setup_main`).
   N6 now says "Reason:" too.
5. (From #86's review, REPLY 01a27924.) S7a, an entry with no key:
   build change, yes: `key_state` must tell it from HELD.

Every string above but K2 differs from the build at d2f63018, so the
build changes them as string changes, besides the build changes of
points 1, 2, 3 (the bare held line) and 5 (revised: #86 review
F10).

The first English said `job <id> is not listed for <login>` for N5,
false for a closed job, and gave K1 in 86 characters, cut at 80
columns and promising a path P2 and P3 do not show; both were asked
back (W1, W2) and answered in REPLY 01a27919, as above.

**Acceptance for D (revised: rule 4 of 2026-12-14).** On a running
deck as `user`, each a key sequence; focus is F17-F19. D.1, D.7 and
F17 run in each of C4's contexts (a), (b) and (c).
- D.1 On a job detail with a worktree path, `ctrl+6 t` opens a new
  pane: the account's shell in its `~/projects`, and above the prompt
  the job and its worktree path alone on a line; `cd` to the pasted
  path lands in the worktree.
- D.2 `ctrl+6 t` on the board, Hosts or the agent view gives the
  no-job notice and opens nothing.
- D.3 In context (c), on a job detail, kill the view (`kill -9` its
  process from another pane), focus its pane, press `ctrl+6 t`: the
  killed-view notice, nothing opens. There the view is typed into the
  pane's shell, which outlives it. In (a) and (b) the view is its
  pane's own program, and `kill -9` closes the pane with it, leaving
  its file behind (#83 review, live), so there D.3 is a fixture only: a
  selection file for the focused pane id naming a process that is not
  running, or one running with another start time; same notice
  (revised: #83 review).
- D.4 Fixture: the focused pane's file with mode 0644, owned by
  another login, not parseable, or without the process fields: the
  could-not-be-read notice.
- D.5 Fixture: the account's control agent not answering: the
  not-read notice with its cause; then a job closed since its detail
  was opened, and a login no longer placed: the not-open-job notice,
  whose body sends the first to the agent view and the second to the
  board.
- D.6 A job whose account does not send its worktree field: the pane
  opens, and the line above the prompt says the path is not sent. A
  queued job whose worktree field is `null`: the pane opens, and the
  line says no worktree is on record.
- D.7 An account on another host with no pinned sshd: the pane shows
  moveto's refusal and the held line; Enter closes it. Then in a pane
  that opened, `cd /nonexistent; exit`: the held line with the
  status; Enter closes it. Then `true; exit`: the pane closes at once.
- D.8 Each notice of D.2-D.5 and of a failed split has a title that
  says why and a body that starts with what to do, and the title fits
  80 characters with a 25-character login. Fixture: a not-read cause
  of 300 characters; the remedy is still shown whole. A screen reader reads the
  notice as herdr reads its notices (a precondition: where herdr
  exposes no accessible notice, D.8's reader half is blocked, not
  passed). Precondition: `ui.toast.delivery = "herdr"`, no other
  toast on screen, and none in the last second. And where the setup finds any other value, it
  leaves the setting as it was, does not bind `prefix+t`, and says
  which setting the key needs (section 6).
- D.9 Fixture: the focused pane's selection file with a written time
  a day old, naming the running view's process and its start time:
  `ctrl+6 t` opens the pane (no age refusal).
- D.10 Fixture: a worktree path holding ESC, a C0 control and U+202E
  (C.3's fixture): the line above the prompt shows them neutralised,
  and the terminal's state is unchanged after it.
- D.11 With the account's tab shell pane holding a half-typed line,
  press `ctrl+6 t` on a job of that account: the half-typed line is
  unchanged and nothing was sent to that pane.
- D.12 Order: in context (c), kill the view of a job that has since
  closed, then press `ctrl+6 t` in its pane; in (a) and (b), D.3's
  fixture naming a job that has since closed: the killed-view notice,
  not the not-open-job one (revised: #83 review, as D.3).
- D.13 Each notice, pane line and setup line reads as "The words"
  gives it, for each case's fixture: N1-N6, P1-P3, H1, H2, and
  `bind-shell-key` on a config for each of S1-S10 and S7a. In D.5 the
  not-placed login's notice carries the board body and the closed
  job's the agent-view body, under one title. S10's line names that
  views opened after `reload-config` show the key (revised: j324).
  Fixtures for the cases no other D.n reaches (revised: #86 review
  F2): N6, herdr's split refused (`HERDR_BIN_PATH` naming a stub that
  records its argv and refuses only `plugin pane open`, once with a
  message and once silently: the recorded `notification show` body
  has `Reason:` before herdr's message, and before `exit status
  <n>`); H2, the pane run with the account empty and with `a/b`, each
  then held by the bare line (F3); a valid account with no `moveto` on
  `PATH`: the deck's `moveto: <reason>`, then the bare line (F9).
  Every setup fixture from S3 on holds `ui.toast.delivery = "herdr"`,
  or it lands on S2 (revised: #86 review F11): S4, a config naming a
  `[[keys.command]]` for the action, with `HERDR_BIN_PATH` unset and
  no `agent-fabric-fleetdeck` on `PATH`; S7a, an entry with no key; S8
  twice, a valid config whose `keys.command` is a table, not an
  array, so an appended `[[keys.command]]` is not TOML (the deck's
  reason), and one whose `prefix+t` herdr disables (herdr's lines).
- D.14 K1-K3: in an 80-column pane in each of (a), (b) and (c), with
  `prefix+t` bound (S5 or S10; K1's row is drawn only while the key
  is bound), `?` on a job detail shows K1's row whole, no `…`
  (revised: #86 review F12); K2 is section 8's footer
  checks; S9's printed block carries K3 as its description.

**Until it is built (required now; revised: D ratified).** Job detail
shows the worktree path alone on its line (C2 section 7). A person can
copy it with the mouse or with `ctrl+6 [`, and `cd` there in the
account's shell pane.

## 7. Focus and selection: one table

Every case where a selected row can disappear or move, with its check.
Checks are key sequences on a running pane as `user`, with fixtures
where a state must be forced. A snapshot shows no selection, so these
cannot be checked by snapshot.

| # | where | case | the selection goes to | check |
|---|---|---|---|---|
| F1 | board | refresh reorders an agent | the same agent (today's `Nav.place`) | select an agent below the fold; force a needs-you change; it stays `>` |
| F2 | board | a heading is selected; refresh, or `s`, or `v` | the same host's heading | select the fabric-h2 heading; press `s`, then `v`; it stays `>` |
| F3 | board | the selected host's group disappears (no agent placed there any more) | the next heading below, else the previous; never nothing while rows exist | fixture: drop the host from placement |
| F4 | board | the selected agent moves host (re-placement) | the same agent, under its new heading | fixture |
| F5 | board | `n`/`N` from a heading | the first agent needing the person after (before) that heading in drawn order, wrapping; none: today's notice | select a heading; press `n` |
| F6 | board | Enter on a heading, then Esc in Hosts | Hosts opens with that host selected; Esc returns to the same heading | key sequence |
| F7 | Hosts | refresh | the same host's block | `r` |
| F8 | Hosts | Enter on a block | the board, that host's heading selected | key sequence |
| F9 | agent view | first open | the first row of Working jobs; else the first job row; else no selection, and ↑/↓ scroll | open an agent with no working job |
| F10 | agent view | the selected job moves section at a refresh (working → delivered) | the same job id, in its new section | fixture: change the job's state |
| F11 | agent view | the selected job leaves the lists | the same index, clamped to the last job row | fixture |
| F12 | job detail → back | Esc | the agent view, the opened job selected (F10/F11 if it moved) | key sequence |
| F13 | job detail | refresh while open; PAUSED | scroll position and PR selection kept. In (a) and (b) the status line leads with `PAUSED`, as every view. In (c) a resting pane draws the one line `paused: pane not focused`, as today, and draws the job detail again on focus, depth, scroll and selection kept (revised: plan R4) | focus another pane and back, in each context |
| F14 | PR detail → back | Esc | the screen it came from, the opened PR row selected (job detail, agent view PRs section, or PRs view) | key sequence from each of the three |
| F15 | PR detail | the PR merges, closes or disappears while shown | no move; header updates; scroll kept | fixture |
| F16 | help (K) | any key closes it | the screen and selection as they were | `?` then Esc |
| F17 | job detail → D's pane | `prefix+t` opens the pane (section 6) | focus to the new pane; the view keeps its job, scroll and selection, and draws as F13 says for its context while unfocused | on a job detail press `ctrl+6 t` without touching the mouse; type `pwd`: it runs in the new pane; focus the view: same job, same scroll |
| F18 | D's pane closes | `exit` with status 0, Enter on a held pane (section 6), or herdr's own close-pane key (closing the view's own tab closes the view with it and is not D's) | focus where herdr returns it; the view, if focused again, shows the same job and selection | in D's pane type `exit`; before touching anything, note which pane has focus: the one herdr returns it to, never none; then focus the view: same job and selection. Again after a held pane closed with Enter (D.7), and after herdr's close-pane key on D's pane |
| F19 | D's notice | `prefix+t` opens nothing (section 6's no-open cases) | focus stays on the pane it was on; the notice takes none | press `ctrl+6 t` on the board; focus and selection unchanged |

## 8. Keys, help, width and snapshots

**K. Keys (required).** These letters were checked against `Nav.key`,
`move()` (`fabric_view.py` :500-562, :767-775) and the agent-view loop
(:660-675).

Taken today: q Q r b c p P s v n N, j k g G, h l Tab, 1-7, Enter, Esc,
Backspace, arrows, PgUp/PgDn, Home/End. In the fleet tab, `SCREEN_KEYS`
is matched before any screen's own keys, so a new screen key must be
free on every screen.

| key | where | does |
|---|---|---|
| `H` | fleet tab, every screen | Hosts (B) |
| Enter | board heading / agent row; Hosts block; job row; PR line or row | opens it |
| Esc, Backspace | every new screen | back one level (C4) |
| `[` `]` | job detail, PR detail | previous / next section |
| `prefix+t` | herdr binding, focus on a job detail | the account's shell in a new pane; above its prompt the job's worktree path, or why there is none (D), once built and bound (revised: rule 4 of 2026-12-14) |
| `?` | every screen | key help |
| `o`, `w`, `R` | fleet tab | reserved for V1-V3, if the owner picks them |

`?` opens a list of the current screen's keys, closed by any key (F16).
The footer keeps the four most used keys and `? keys`. It never takes
more lines than today's two. On the board phase 1 built it as one line,
`↑↓ select  Enter agent  n/N needs you  q close  ? keys`, with `s` and
`v` listed only in `?` (kept; H4 in section 13). On a pane narrower
than the whole line, the `af` note included where C5 draws it, it stays
one line and gives up keys whole from its
right, `? keys` never: the `af` note (C5), then `q close`, then `n/N needs you`, then `Enter
agent`, then `↑↓ select` (at 20 columns `↑↓ select  ? keys`, 17
cells); every key stays in the `?` list (revised: #76 review; #76 cuts
the line from its end, so from 53 columns down `? keys`, the only way
to the rest, is lost). When the `?` list is
taller than the pane, its last key line reads `… <n> more keys: the
pane is too short to list them` (built in phase 1, kept): any key still
closes it, and a taller pane shows the rest.

**Every footer, not the board's alone (required; revised: #83
review).** Every screen's footer stays one line on a pane narrower than
its line and gives up keys whole, never cut short, in its stated order;
where no order is stated, from its right. Two keys are never given up:
`? keys`, the only way to the rest, and, in C4's context (c),
`prefix+a harness`, the only way out of the account tab's pane (C4).
At a3931725 no footer does this: each is drawn with `fit(keys, width)`,
which cuts from the end (`view_render.py` `footer_lines` for the board,
and job detail's, the agent view's, the PRs view's and the plans'), so
`? keys` goes first on each.

Item D made job detail the widest footer, and `prefix+t` itself halves
the view's pane, so the cut is met on the press D exists for. Job
detail in (a) and (b), `↑↓ scroll  prefix+t shell  Esc back  q close  ? keys`
(52 cells; 47 before D), drops `q close`, then `Esc back`, then
`↑↓ scroll`, then D's key: D's key outlasts the arrows, since the
arrows are any pane's habit and the footer is the only place outside
`?` that says D exists. Job detail in (c),
`↑↓ scroll  Esc back  prefix+a harness  prefix+t shell  ? keys`
(61 cells; 45 before D), drops `Esc back`, then `↑↓ scroll`, then D's
key. The agent view in (c) drops `r refetch` (or, with job rows,
`Enter open`), then the arrows' key. In (c), under 24 columns, the
line is `prefix+a  ? keys`: the word goes, the key stays.

Checks, each footer read at the width named (the drop order walked at
these widths with a scratch script outside the tree):
- job detail (a) and (b): at 40 `↑↓ scroll  prefix+t shell  ? keys`; at 32
  `prefix+t shell  ? keys`; at 20 `? keys`.
- job detail (c): at 40 `prefix+a harness  prefix+t shell  ? keys`;
  at 30 `prefix+a harness  ? keys`; at 20 `prefix+a  ? keys`.
- agent view (c): at 40 `↑↓ scroll  prefix+a harness  ? keys`, with
  job rows `↑↓ job  prefix+a harness  ? keys`.
- every other footer at 40 and 20: it ends in `? keys`, and every key
  on it is whole.

**Width (open).** "The current one" is the operator's deck width, which
I have not measured. Every narrow rule above is a drop order, and its
acceptance runs at `--width 80`, 120 and 200; the title lines' also at
60, 50, 40, 32, 28 and 20 (A1.7, A2.3, A2.4, C.6, E.3; revised:
narrow, and #76 review). The fleet-tab's real width
comes from the operator-login snapshot below. If it is under 100, A1's
heading starts from its dropped form and that is reviewed with the owner.

**New snapshots (required, for review).** `fleet-deck snapshot hosts`,
`snapshot job <login> <jN>` and `snapshot pr <repo>#<n>`, with the same
rules and exit codes as today's snapshots (README :767-794). Without
them no agent can review B, C2 or C3 except on the owner's screen.

**Operator-login check (asked of the owner's login, `user`).** One
`fleet-deck snapshot board` in the fleet tab's own terminal, with no
`--width`. It measures the real width and confirms findings 1, 14 and 19
on a populated board.

## 9. Data each item needs, and the questions

Here **python-dev** means agent-fabric `tools/fabric/fleet.py` and the
jobs/host ops. **devex-tooling** means `tools/fabric/github/`.
**rust-ui-dev** means the deck.

| need | for | today | asked of |
|---|---|---|---|
| per-host collapse of the `host` section (one record per host, not per agent) and the slot total from `policies/host-load.json` | A1, B | per agent; slot total not read (`lease.py` :525) | python-dev (Q-P1) |
| `branch`, `worktree`, `working_copy` in the jobs op | C1, C2, D | sent, `null` where the record has none (`tools/fabric/control/jobs.py` :184-186, agent-fabric 1a247be6b, ADR-029 A 2026-12-13); the key is absent on an account whose jobs op predates it; the deck does not read them yet (revised: jobs op fields) | python-dev (Q-P2), ruling Q-C2; done |
| `created` in the jobs op (revised: phase 1) | C2 | not sent; the account keeps it (`tools/fabric/jobsparts/render.py` :69) | python-dev; added after Q-P2 was answered, not asked yet |
| worktree state (clean / dirty N / missing) of another account's checkout | C1, C2 | the `worktree` op, one open job per ask, operator only, read by the account's own control agent (`tools/fabric/control/worktree.py`, 1a247be6b); the deck does not call it yet (revised: jobs op fields) | python-dev (Q-P3), ruling Q-C3; done |
| branch ahead / pushed | C2 | the same op's `ahead` and `pushed`, from local refs with no fetch; before agent-fabric d8686a11 it sent no fetch time (#90 r1), and `ahead` counts from the pushed ref when pushed, else from the remote's default branch (C2 item 6) (revised: jobs op fields); the fetch time is the optional `fetched`, when the ref `ahead` counts from last moved, from that ref's own log (`tools/fabric/control/worktree.py`, agent-fabric d8686a11); the deck does not read it yet (revised: Q-P8 answered; built) | python-dev (Q-P3, Q-P8); done |
| job ↔ PR join: by the PR's head branch, then the artifact parser (`jobsparts/artifacts.py` :21-32) | C1, C2, C5 | none | python-dev (Q-P4) |
| PR rows for every registered project's repository | C5 | agent-fabric's only (`fleet.py` `pr_rows` :463) | python-dev with devex-tooling (Q-P5), ruling Q-C4 |
| PR detail: body, reviews, threads, commits with kind, files | C3 | not read | python-dev with devex-tooling (Q-P6), ruling Q-C4 |
| the current job's project beside the session's | finding 14 | sent per job by the jobs op (`tools/fabric/control/jobs.py` :180); phase 1 reads it | python-dev (Q-P7), done |

**Questions for rulings (fabric-coordinator).**
- Q-C1: D's shell action, against ADR-046's "a view only reads".
- Q-C2: does adding branch, worktree and working copy to the jobs op need
  an ADR-046 amendment?
- Q-C3: may the deck read the state of a worktree inside another account?
- Q-C4: may it read PRs (rows and details) across every project's
  repository?
- Q-C5: should this text have a ux-designer remit in agent-fabric-fleetdeck?
  There is none today; this work rests on the owner's request in session.

**Answers so far.** From fabric-coordinator (operator-fabric-h2), REPLY
01a25199-637e:
- Q-C1: not allowed as ADR-046 stood. The amendment was drafted and
  the owner ratified it: ADR-046 A 2026-12-13, merged on agent-fabric
  #881 (section 6; revised: D ratified).
- Q-C2: no amendment needed. The fields are optional reply fields,
  python-dev's change.
- Q-C3: allowed only as a read by the account's own control agent, as
  its own login, with a new row in ADR-029. Never through sudo,
  hostexec or /proc from the deck.
- Q-C4: allowed. The repositories come from the registry. Detail is
  read only when a PR is opened. PR text is shown as data.
- Q-C5: recommended, limited to `fleet-deck/design/`; asked of the owner.

**Questions for python-dev** (feasibility and cost class per item; no
build yet): Q-P1 to Q-P7 above. All seven are feasible (python-dev-01,
REPLY 01a25198-4728), before `created` joined Q-P2. Their proposed order is Q-P7, Q-P1, Q-P2, Q-P4,
Q-P3, then Q-P5 and Q-P6 with devex-tooling. Q-P7 is done (phase 1
reads it). The costs of Q-P3 and Q-P5
are to be timed on the fleet before a build.

(revised: jobs op fields) Q-P2 (without `created`) and Q-P3 are built
(agent-fabric 1a247be6b). Two questions are new:
- Q-P8: can the `worktree` op send the time of the working copy's last
  fetch (for one, the mtime of `FETCH_HEAD`, `null` where it has never
  fetched)? C2 item 6 says `pushed` and `ahead` with that time. Without
  it, the line can only say "as of the last fetch" with no time. It is
  an optional reply field, like Q-P2's.
- Q-P9: C1's second line shows a worktree state on every job row, but
  the `worktree` op answers one job per ask, within a 105 s budget. Can
  one ask answer every open job of an account? The account's control
  agent answers `worktree` asks in turn, not beside its loop
  (`agentd.py` :306), so two slow rows can already outlast a snapshot's
  120 s wait. Until one ask can answer every job, C1's
  `worktree` term reads `…` until its row's answer arrives, and the deck
  asks only for rows in sight.

(revised: Q-P8 answered) **Answers to Q-P8 and Q-P9.** From
python-dev-01, REPLY 01a2760d-28a0, read from agent-fabric's
`tools/fabric/control/worktree.py` and `agentd.py`, not measured on a
live account:
- Q-P8: feasible, a stat and no fetch. `FETCH_HEAD` is per worktree,
  but the remote-tracking refs that `ahead` and `pushed` read are
  shared by the whole repository, so a fetch from the main checkout or
  a sibling worktree moves them without touching this worktree's
  `FETCH_HEAD`. The proposal was the newer of the worktree's and the
  common directory's `FETCH_HEAD` times, `null` where neither exists, a
  stat that fails otherwise failing the op, as an optional reply field
  `fetched`.

  (revised: #82 r1) That time can be newer than the refs: a fetch of a
  PR's ref, of another remote or of another branch writes `FETCH_HEAD`
  and leaves the refs the op counts from where they were (review of
  #82, round 1, F1, reproduced on git 2.56.1). A Branch line would then
  claim more than is known. So `fetched` is instead the time the ref
  `ahead` counts from last moved, from that ref's own log (C2 item 6).
  The log is the repository's, so a fetch from any worktree that moves
  the ref is seen, and a fetch that finds it unchanged leaves the time
  older than the account's knowledge, never newer. (#82 r2) A clone
  writes no log for that ref, only for `origin/HEAD`, whose own log a
  fetch does not move by default (unless
  `remote.<name>.followRemoteHEAD` is `always`) and `git remote
  set-head` moves alone (reproduced on git 2.56.1; #82 r3). So the default branch's ref is the one `origin/HEAD`
  names, never `origin/HEAD`'s log, and a ref with no log yet takes the
  clone's time from that log's `clone:` entry. `null` means the op
  cannot tell. How the op reads the logs is python-dev's.
- Q-P9: two separate changes, both feasible. First, the `worktree` op
  runs beside the loop (`BESIDE_LOOP_OPS`): it is read only
  (`--no-optional-locks`, no fetch, no write), so it does not race the
  loop, and one slow row no longer holds the account's other reads.
  Second, one ask for every open job, each with its own state and
  failure; its budget is no longer one job's, and agent-fabric ADR-029
  section 5 rule 12 sets each op's budget, so its total is
  fabric-coordinator's rule to set, not python-dev's. python-dev-01
  proposes the first, then a measure from the deck, and the second only
  if the rows in sight still do not fit the 120 s wait. This text takes
  that order, and measures the fit as each row answered within W of
  its ask (H6; revised: #84 r4). The second is not asked yet.

`fetched` and the op beside the loop are asked of python-dev-01 in
REQUEST 01a2766b-b8a7, taken as their j325; `fetched`'s source is
revised as above in REQUEST 01a27674-6a33 and corrected in
REQUEST 01a277e3-01a5. (revised: built) Both are built: agent-fabric
PR #896, merge commit d8686a11, 2026-12-16. `worktree` is in
`BESIDE_LOOP_OPS` (`agentd.py` :307), and `fetched` is read as revised
above (`worktree.py` CONTRACT), with one case C2 item 6 adds (#90 r1). The op's budget stays 105 s
(`worktree.py` :61, `BUDGET_S`: the list's 15 s, seven git calls of
10 s, three stop graces of 5 s and 5 s of margin; #90 r1). It bounds
the op's own run, not when its answer reaches the deck: an ask can
wait behind another read the account answers in turn, and a row's ask
starts only after the jobs answer. So C1's "not promised" stands. The second change,
one ask for every job, is still not asked (H6 decides it). The deck
reads neither yet (section 19).

**Questions for rust-ui-dev.**
- The language and plugin form: the owner's direction is quoted in
  section 0.
- D's hand-over (Q-C1 aside): answered by agent-fabric ADR-046
  section 5 rule 4, the per-pane selection file (revised: D ratified).
- Whether `[[link_handlers]]` fits C3.
- Any key above that collides with something I did not see.

## 10. Item E: one cause said once (required)

> Findings 11-13 (live snapshot).

**Goal.** When one cause blocks many sections, the person reads it once,
whole, with what to do, and no section reads as empty or "none".

- When the same cause fails two or more sections, a banner sits under
  the title lines: up to three lines as a rule, more only as the next
  point gives (revised: narrow). The cause is the refusal
  without the names of the layers that passed it on (`op:jobs: `,
  `fabric-ctl jobs: `), whatever source it came from (revised: phase 1;
  phase 1 built it so, and this line said "same source and reason").
  It is drawn in FAILED and starts with `not read:`, or `not read on
  <host>:` for one host's cause where the screen's title does not name
  the host (revised: #73 review):
  `not read: this login is not a host operator; jobs, host, tokens and
  usage cannot be read. Open the deck as the operator's login.`
  The wording is a proposal; the meaning must carry the cause, what is
  missing, and what to do.
- Each distinct cause that fails two or more sections, counted by
  their words below (states and presence are one, `session`; revised:
  #76 review), has its own banner, up to three lines each (built in phase 1, kept). A banner
  wraps whole at word boundaries. A word wider than the pane
  (`runtime/hosts/registry.json.` is 28 cells, a login up to 25) is
  broken at the pane's edge, after its last `/` that fits where it has
  one, and goes on at the start of the next line, with no `…`: broken,
  never cut. When the banner does not fit in three lines, the list of
  sections it blocks becomes their count (phase 1's `It blocks
  attention, jobs, tokens and usage` becomes `It blocks 4 sections`),
  by **the count rule** (revised: #76 review): a list of two or more
  sections becomes `<k> sections` only where that is shorter than the
  names; a list of one is always named, since `It blocks 1 section`
  says less than `It blocks closed jobs` and `1 section` (9 cells) is
  shorter than `closed jobs` and `pull requests`. A banner of one
  section is met only on job detail for a job not found, where one
  failed list blocks the screen (C2); every other banner, the line
  past the banners and the board's `see top` line hold two or more.
  The sections a banner blocks each still read `not read (see top)`. If it still does not
  fit, it takes as many lines as it needs: the cause and the remedy are
  never cut (revised: narrow; phase 1 cuts the third line, so at 60 and
  40 columns the remedy is lost, section 15).
- At most two banners are drawn (revised: phase 1), so that causes on
  many hosts cannot fill the pane. They are ordered by how many
  sections each blocks, most first, and in the order first met when
  equal. On a short pane, where the title lines and two banners would
  leave the body fewer than three lines, one banner is drawn and the
  other cause is counted in the next point's line. Where one banner
  alone would leave the body fewer than three lines, on the agent view,
  job detail and Hosts it is still drawn whole, as the first lines of
  the body, and scrolls with it, so nothing is cut and every section
  can still be reached (revised: narrow). These screens select a row or
  block (C1's job rows, C2's PR rows, section 4's host blocks), but
  PgUp and PgDn scroll the whole view there (C1; section 4 for Hosts;
  job detail as C1 gives the agent view, revised: #76 review), so `see
  top` names a place a key reaches without moving the selection, and
  the banner is the only place they say the cause whole. On the board
  every movement key, PgUp and Home included, moves the selection, so
  it follows the next point (revised: #76 review). Neither short-pane
  case is measured on a real terminal.
- **The board never puts a banner in its body** (revised: #76 review).
  It scrolls by its selection, so a banner in the body leaves the
  window as soon as the selection moves past it, while the footer still
  reads `see top`: #76 at d592b45b, driven at 80 columns and 12 lines
  with the 17th row selected, shows no banner and three `see top`
  pointers. A banner sits only under the last status line (A1 can make
  several), above the header: two where they, with the line past them,
  leave the body at least three rows, else one with that line, else
  none. With no banner drawn, no line past the banners is drawn
  either, and every pointer that would read `see top` reads `not read
  (Enter on an agent says why)`: the agent view says each cause whole,
  one Enter away. So `see top` is drawn only while a banner is on
  screen, at every selection. This was rust-ui-dev-01's proposal for a
  board shorter than its banner, widened to every board that would put
  a banner in its body.
- **A pointer is never cut** (revised: #76 review), on the board's `?`
  lines and host lines alike, `see top` or `Enter on an agent says
  why`. #76 fits footer lines to the width, so at 50 and 40 columns
  `? attention, jobs, usage, host, tokens:…` and `develop-qzapp: memory
  not read (Enter o…` say neither the cause nor where it is. A `?`
  line that points gives up, in order: its section names follow the
  count rule above; then the list goes (`? not read
  (Enter on an agent says why)`, 39 cells; `? not read (see top)`);
  then it wraps whole at its spaces. A host line keeps the host whole
  and wraps the same way. The wrapped lines count in the footer, and
  so in the body's floor above. The pointer's words are
  language-culture's; a shorter form from them replaces this one and
  keeps the order.
- **What gives way on a short board** (revised: #76 review). Once no
  banner is drawn and the pane is still too short for the status
  lines, the header, the footer's lines whole and one row, these give
  way, in order, each whole (a wrapped line with all its lines). A
  second row is drawn only when all that stays fits: every line below
  outranks an extra row (rust-ui-dev-01's Q1, REPLY 01a252ce):
  1. the `?` lines other than the one that points, to the footer
     limit's tail line;
  2. the host lines (A1's pinned summary, or today's host lines) past
     the first, to A1's `+<n> more hosts` line, which counts them;
  3. the tail line;
  4. the first host line and the `+<n> more hosts` line, to one line
     `<n> hosts, <k> need you: H opens Hosts` (`, <k> need you` left
     out at 0), so a host that needs the person is still counted (A1
     item 5); it wraps whole at its spaces where the pane is narrower,
     and A1's narrow cut does not apply to it;
  5. the title's lines under line 1 (A1), to the needs-you count
     alone, `<k> of <n> need you`;
  6. the hosts line of step 4. Here A1 item 5's promise yields: no line
     names a host that needs the person, and the fleet-wide `<k> of
     <n> need you` still says someone does, with `n`/`N` to reach them;
  7. the header;
  8. the `?` line that points, in its shortest form (`? not read (Enter
     on an agent says why)`): while it stays, every `?` cell on screen
     has a line that says where its cause is said. Below 39 columns it
     takes two lines (it wraps, never cut). A spare line too short for
     it holds the header where the header fits, else stays blank; it
     is never a second row, so no row is added while no line points.
  What stays to the last is line 1 with the age, the needs-you count
  (on line 1 where A1 keeps the title there, else on a line of its
  own), the selected row and the keys line in K's narrow form, `? keys`
  always in it. Below that, the keys line goes, then the needs-you
  count's own line, then the selected row, so a pane of one line is
  line 1 with the age. Once the count's own line has gone, no line
  says that anyone needs the person, and `n`/`N` still reach them;
  where A1 keeps the title on line 1, the count stays with it.
- With a cause beyond the banners drawn (a third or more, or a second
  on a short pane), one line follows the banners (revised: phase 1):
  `not read: <n> more causes also block <sections>`, or `not read: 1
  more cause also blocks <sections>` for one (revised: narrow), then
  where each is said whole. On the agent view and job
  detail, each further cause is said whole in place in the first
  section it fails, in reading order, and its other sections read `not
  read (see <that section>)`; the line ends `; each is said under its
  first section`. On the board and on Hosts, which have no section
  bodies, the line ends `; Enter on an agent says each whole` (on
  Hosts: `each host's block says it whole`). The line wraps whole, as a
  banner does, up to two lines; past that `<sections>` follows the count
  rule above, and if it still does not fit in two (a narrow agent pane)
  it takes as many lines as it needs. The pointer is never cut. The board never cuts a cause
  that blocks two or more sections into its footer.
- In the agent view the banners sit under both title lines, so line 1
  stays name, host and status, and line 2 role and project (built in
  phase 1, kept). On a narrow pane the host, and then the login, move
  below line 1 as A2 gives, which can make three or more title lines
  (revised: narrow); the banners stay under the last of them.
- **The cause rule**, for a banner and a `not read: <why>` in place
  alike (revised: phase 1):
  - The cause is drawn without the layer names that carried it
    (`op:jobs: fabric-ctl jobs: fabric-ctl: …`), wherever a why is
    drawn. Phase 1 strips them in banners only. It draws the why raw in
    the agent view's in-place `not read:` lines, the board's footer `?`
    lines, the board's host line, the Hosts block's line, the PRs
    view's per-agent lines, and job detail's stale and open-list lines.
    Each of these follows this rule, as does any later place a why is
    drawn.
  - `hostexec: <program> on <host>[ as <login>]: ` is a layer name too
    (revised: #73 review). It says which command carried the refusal
    and as which account, and the person can act on neither. #73 strips
    the `op:` and `fabric-ctl` names and the fleet section names, and
    keeps this one on purpose: `test_view_render.py`
    `test_the_prefixes_each_layer_added_are_not_the_cause` pins
    `hostexec: fleet_proc on h: timeout` unchanged. That pin changes
    with this rule. Today the agent view reads `not read: hostexec:
    fabric-jobs on develop-qzapp as rust-ui-dev-01: sudo: a password is
    required`, and at 80 columns the board's footer is cut before any
    cause is left (section 16).
  - The host the prefix names is kept, as part of the cause: a cause
    read through hostexec is that host's, so the same words from two
    hosts are two causes, and two sections failing with them on one
    host are one cause of two sections, which section 10 makes a banner
    (revised: #73 review). The program and the `as <login>` go
    everywhere. Where the host is drawn, by screen:
    - A banner whose cause is one host's, on a screen whose title
      lines do not name that host (the board, Hosts, job detail once
      C2 has moved `@ <host>` off): `not read on <host>: <cause>. It
      blocks <sections>.` On the agent view, and on job detail while
      its title holds `@ <host>`, the banner reads `not read: <cause>.
      …` as before. The line past the banners counts causes and names
      none, so it takes no host; a further cause said whole in place
      follows its screen's rule here. Built to this text,
      ux-designer-01's board today would draw as its second banner `not read on fabric-h2: Host key verification
      failed. It blocks resources and closed jobs.`
    - The board's footer `?` line: `on <host>` after the count (the
      footer point below).
    - The agent view: not drawn in the why; its title lines name the
      host, on line 1 or, on a narrow pane, below it (A2).
    - Hosts: not drawn in a block's own line; the block's heading
      names it.
    - Job detail: not drawn while the title line holds `@ <host>`; once
      C2's drop order has moved it off, a why reads `not read on
      <host>: <cause>`, and the stale line reads `~ stale: the last
      good value; the fresh read failed on <host>: <cause>`.
    - A stale `~` line, wherever drawn except where the screen's title
      names the host (above), names the host after its count
      or agent when every agent it counts is on one host, as the
      footer's `?` line does; the PRs view's stale caveat reads `~
      stale, read <age> on <host>: <cause>`, and the plan view's stale
      line `stale on <host>: <cause>` (revised: #76 review, as
      rust-ui-dev-01 built them; proposals for language-culture).
    - The PRs view's per-agent lines: `on <host>` after the agent, as
      the footer does, since that view names no host. Its unplaced
      line has no agent: a why there that came through hostexec reads
      `not a placed agent's: not read on <host>: <cause>`.
  - A section is named, in every why, by one word from this list, never
    by its source's identifier (revised: #73 review). #73 draws
    `closed_jobs`, `proc`, `states`, `prs_unplaced` and the rest as the
    fleet module names them. The list is the rule; it follows the agent
    view's headings, shortened where a heading is two for one source.
    Proposed words: states and presence → `session` (said once when
    both fail), attention → `attention` (`needs you` on the board and
    on Hosts, where that is the only label the person reads for it),
    proc → `resources`, jobs → `jobs` (Working and Delivered both),
    closed_jobs → `closed jobs`, prs and prs_unplaced → `pull requests`
    (said once), tokens → `tokens`, usage → `usage`, host → `host`.
    Each other identifier the fleet module sends (`plans`, `fabric`,
    `accounts`, `disk`) takes the heading of the screen that draws it,
    lower case; rust-ui-dev-01 lists those in the README, and an
    identifier no screen draws is a question back to ux-designer. The
    words are language-culture's to finalise.
  - The deck knows one cause today: a login that is not a host
    operator. For it the deck draws that cause and its remedy, and it
    drops the transport text fabric-ctl adds after it (`no agent would
    answer; not sent`). That text says how the refusal travelled, which
    the person cannot act on. Phase 1 draws it in the banner, and
    `test_view_render.py` pins the whole cause, that text included.
  - Every other cause is drawn as the op sends it, with the layer names
    stripped. Saying it in the person's terms would need a cause code or
    person-facing text from the ops, which they do not send. That is a
    question for fabric-coordinator and python-dev, not yet in section
    9's list, and not asked yet.
  - Where the deck knows what to do, the remedy follows the cause in
    place, as it does in a banner. Job detail's open-list line for a
    non-operator login carries, after its cause, the same `Open the
    deck as the operator's login.` the banner gives (C2's template).
  - The file the refusal names (`runtime/hosts/registry.json`) is
    drawn as the refusal names it.
  - The words are language-culture's to finalise.
- A cause of one section on the board's footer `?` line may be cut at
  narrow width, marked `…`; the agent view says it whole. The board
  adds no footer line for it (K) (revised: phase 1).
- A footer `?` line counts only the agents whose section failed with
  the cause it draws (revised: #73 review). #73 draws one line a
  section with the first failing agent's why, and decides from that why
  alone whether the section points at the banners: `? closed_jobs not
  read for 31 agents: … sudo: a password is required` counts the two
  fabric-h2 agents, whose own why is `Host key verification failed.`
  (section 16). Now:
  - A section's agents whose cause blocks two or more sections (a
    banner's, or one the line past the banners counts) join the `see
    top` line, so no such cause is cut into the footer; the section's
    other agents get a line for each other cause. A section can be on
    both.
  - A section's lines are ordered by how many agents each counts, most
    first, and in the order first met when equal.
  - When every agent a line counts is on one host, the line names it
    after the count: today, built to this text, `? closed jobs not read
    for 29 agents on develop-qzapp: sudo: a password is required`.
  - The footer's limit counts each line. Past it, a section none of
    whose lines is shown is named in the tail as today; a section with
    a line shown and another past the limit is named there `<section>
    (another cause)`.
  - Compare's `?` lines (`snapshot compare`) count and split the same
    way.
- Every affected cell reads `?` as today. The footer's `?` line, and
  every affected section line, reads `not read (see top)`, never the full
  text again.
- A section whose source failed always has a line under its heading
  (finding 12): `not read (see top)` or `not read: <why>`. It is never
  blank.
- When closed jobs are read and working jobs are not, the Working
  heading's line says `not read (see top)`. A view never shows "no
  working jobs" when it does not know (finding 13).

Acceptance E.1: `snapshot agent <login>` and `snapshot board --width 80`
as a non-operator login print the cause whole exactly once, and no
section heading is followed by a blank line.

Acceptance E.2 (revised: #73 review): as ux-designer-01 (not a host
operator; from develop-qzapp it cannot read the other develop-qzapp
accounts' closed jobs, nor anything on fabric-h2, today): `snapshot
board` at 200 and 80, `snapshot agent` of an agent on develop-qzapp and
of one on fabric-h2, and `snapshot hosts`. In their why lines (banners,
the line past them, `not read:` lines, footer `?` lines, a Hosts
block's `not read` and `Agents not read` lines) there is no
`hostexec:`, no `op:` and no source identifier (`closed_jobs`, `proc`);
a section heading's source (`op:jobs`, `proc-local`) is not a why line
and stays. Each footer `?` line's count equals the number of agents
whose own agent view gives that cause. A cause of one host names the
host on the board in its banner or footer line, and on Hosts in its
banner, or, said under a block's Agents line, by that block's heading
alone (the line itself carries no host). At 80 every footer line keeps
at least the start of its cause after the count.

Acceptance E.3 (revised: #76 review), on board fixtures of 32 agents
(30 on one host, 2 on another, none needing the person), the
non-operator cause failing attention, jobs, usage, host and tokens and
both hosts' records, the status words `snapshot · oldest value 3 min
ago` (not from cache; 20 cells in the short form), for every width
from 20 to 200 and height from 4 to 20, with the first, a middle and
the last row selected:
- `see top` is drawn only in a frame that holds a banner's first line;
- every `?` line and host line drawn that points ends, its wrapped
  lines joined, with the whole pointer: `(see top)` or `(Enter on an
  agent says why)`;
- with no banner drawn, no line past the banners is drawn;
- line 1 with the whole age, `0 of 32 need you`, the selected row and
  a keys line holding `? keys` are in every frame;
- every frame with room for the pointing `?` line whole beside those
  that stay to the last holds it (rust-ui-dev-01's Q1: at 40 columns
  from 5 lines; at 20 to 38, where it wraps to two, from 6), and no
  frame without it draws a second row.
On job detail, a fixture of a job not found, its open list read
without it and its closed list failed, past three banner lines still
reads `It blocks closed jobs`, never `It blocks 1 section`.

## 11. Item V: proposed views (options; the owner picks)

> "you could improve the fleet-deck with more useful view"

Each answers one operator question from data the deck already reads.
None is specified further until picked.

- **V1. What waits on me** (`o`). Everything the owner must act on, oldest
  first: jobs blocked on the owner, sessions waiting on a permission or a
  question, PRs whose verdict asks for the owner's word, and agents with
  the inbox off. Enter opens the item's agent, job or PR.
- **V2. Who waits on whom** (`w`). The blocker chains
  (`job:login/jN`, `request:id`, `pr:…#N`), as lines like
  `rust-ui-dev-02 j238 → waits on → ux-designer-01 j267 (delivered)`,
  with ages; a cleared link is marked `cleared`.
- **V3. Projects** (`R`). Per project: its agents, its open PRs with
  their verdicts, and its pushed branches without a PR.

## 12. Left out, deliberately

- Colour and brand values: style roles only (section 2).
- Tabs and workspaces (A3): options only.
- Any write to the fleet from a view. D is herdr's action, not a
  view's (agent-fabric ADR-046 section 5 rule 4; revised: D ratified).
- Mouse selection in the views (click a row to select it,
  double-click to open). herdr is mouse-first, so this is a likely next
  step, but every path above already works without it.
- Folding host groups (A1).
- The tab-state words (finding 18): agent-fabric's contract, raised
  separately.
- Wording: every quoted label is a proposal, with its meaning stated.

## 13. Hypotheses still unvalidated

- H1. Grouping by host lets the owner find an agent's host and a host's
  pressure "at first sight". It would be falsified if the owner still
  asks which host an agent is on after using A1 for a day. Checked by
  asking after the build.
- H2. The operator's deck is at least 100 columns wide, so the heading
  shows its memory term. Checked by the operator snapshot.
- H3. Selecting job rows with ↑/↓ (instead of scrolling lines) does not
  slow reading a long agent view. It would be falsified if the owner
  reaches for PgDn to read. Checked at the post-build review.
- H4. Moving `s` and `v` from the board's footer into `?` costs no use
  of them (phase 1). It would be falsified if the owner asks how to
  sort or switch views, or reaches them only through `?`. Checked at
  the post-build review.
- H5. Without `oldest value`, the short status form (`snapshot · 3 min
  ago`) is still read as the age of the oldest value shown, not as the
  time of the last read, and `cached 3 min ago` as values from the
  cache (revised: narrow). It would be falsified if, at a narrow pane,
  the owner trusts a number the long form would have shown as old, or
  asks how old the view is. Checked at the post-build review on a
  narrow pane.
- H6. With the `worktree` op beside the account's loop, every row in
  sight of one agent view is answered within W of its ask (C.1a's W,
  30 s at agent-fabric 47e13baea), so one ask for every job is not
  needed (revised: #84 r3, was 120 s of the view opening) (revised: Q-P9 answered; #82
  r1). It would be falsified if, once that build is on the fleet, the
  running agent view of the account with the most open jobs recording
  a worktree, in a pane at the operator's usual size, still shows a
  `worktree …` row in sight W after its ask, or a `worktree ?` row
  whose ask ran out W unanswered rather than failing. The agent view
  draws both kinds of `?` alike, and job detail is not relied on:
  whether it shows the view's answer or one of its own is not
  specified. The reason is read from the answer the view's fetch left
  in fleet.py's cache, without a new ask: `fabric-fleet --json --agent
  <login> --section worktrees --max-age 3600` right after the view's
  reading, where a job whose `why` is `no answer` ran out W. A record
  whose `at` is not the view's reading classifies no row. If the build
  caches the view's asks under another name (a job selector, section
  19), this command follows it (revised: #84 r2-r5). A
  snapshot, which
  asks every row it prints, is not this measure. (revised: built)
  python-dev's half is on agent-fabric's main at d8686a11; an account
  answers beside its loop only once its control agent runs that code.
  Checked after python-dev's build, on the operator's deck, with the count of rows in
  sight, the time of the slowest answer and how many rows ran out W
  recorded. A failure counts
  only where the deck had those rows' asks out together (C1); if it
  did not, it is a finding to rust-ui-dev, not a reason for the one
  ask. Otherwise the one ask goes to fabric-coordinator for its budget
  (section 9, Q-P9).

## 14. Review of phase 1 (#71)

Reviewed by ux-designer-01 (job j272), 2026-12-07, on master at
41dab3bd. What phase 1 built: E, A2, the cut rule, `?` help, and the
`hosts`, `job` and `pr` snapshots (rust-ui-dev-01, INFO
01a251f2-e641). Evidence is named per line; a check this login cannot
make is **blocked**, never passed.

**How it was seen.** `fleet-deck snapshot` from master, as
ux-designer-01, which is not a host operator: `board --width 80`,
`agent ux-designer-01` at 200 and 80, `hosts`, `job ux-designer-01
j271` (open) and `j269` (closed). The two-banner case and the `?`
overflow were not on this login's screen; they are taken from their
tests (`test_view_render.py`
`test_two_causes_are_two_banners_and_a_cause_of_one_section_none`,
`test_a_list_the_pane_cuts_says_how_many_keys_are_hidden`), which is
a reading of the code, not of a person's screen.

**Holds.**
- E.1: on the board at 80 and the agent view at 80 and 200, the
  non-operator cause is printed whole once, under the title lines, with
  its remedy; every section heading has a line under it; Working and
  Delivered read `not read (see top)`, never `none` (finding 13). The
  banner's wording changes still (item 3 below).
- A2.1: `ux-designer-01 @ develop-qzapp` leads the agent view's first
  line; line 2 is role and project with `(jobs not read)`.
- Section 9's Q-P7 row: the jobs op sends each job's project
  (`control/jobs.py` :179), and phase 1 reads it; the row now says so.
- The six choices phase 1 made where this text was silent are kept and
  written into A2, C2, section 10 and K above.

**Unspecified, now specified** (each a change for the next build,
marked `revised: phase 1` above):
1. Job detail's title line at 80 columns cut the oldest value's age
   (`snapshot job ux-designer-01 j269 --width 80`; the repository's
   `JobDetail` fixture gives `… snapshot · oldest va…` at 80). The status words are
   now never cut on a pane at least as wide as their short form (28
   cells at most, section 2); C2 gives the drop order,
   paused form included, and C.6 checks it, the paused form on a test
   fixture. (Revised again at 40 columns, section 15: the status words
   take a short form, and the login, then the state, then the job id
   move down a line whole; the age never leaves.)
2. Job detail for a closed job repeated `not read: the closed jobs list
   does not send it` three times and `not read: the jobs op does not
   send it yet` four times, and its title read `· ?` for a priority the
   closed list does not keep. An empty-by-source section is now a state
   of its own, `not kept` or `not sent yet`, each said once, and the
   closed job's title drops the priority (C2).
3. The cause was drawn with the layers and transport text that carried
   it: job detail's open-list line read `op:jobs: fabric-ctl jobs:
   fabric-ctl: … no agent would answer; not sent` with no remedy, the
   banner kept fabric-ctl's `no agent would answer; not sent`, and the
   agent view's in-place lines, the board's footer `?` lines and host
   line, the Hosts block's line, the PRs view's per-agent lines, and
   job detail's stale line draw the why with its layers. The
   cause rule (section 10) covers each. It changes the banner text that
   `test_view_render.py` pins whole. When the open list fails for the
   cause the stale line above already gives, it is said once (C2).
4. Banners had no limit and no order: one banner per cause, in the
   order first met, so causes on many hosts could fill the pane. Now
   there are two at most, ordered by sections blocked, and one line for
   the rest says where each is said whole (section 10).
5. A2's line 2 drew `(jobs not read)` for jobs not read yet, and its
   end-cut lost the reason first. A2 now words the not-read-yet case
   and keeps the reason; A2.2 checks it.

**Blocked from this login.**
- Every populated state: A1 (no grouping data), B's host blocks, C2's
  sections, A1.6. These wait on the operator-login snapshots
  rust-ui-dev-01 names (A1-C) and the width snapshot (user, j1351).
- The focus table F1-F16 and `?` in a pane: phase 1 built snapshots,
  not the screens' keys. Checked when those screens run.
- Contrast and `NO_COLOR` on the operator's terminal theme.

## 15. Review of #73 at narrow width

rust-ui-dev-01 built section 14 on #73 and rendered the 40-column case
(REPLY 01a2523c-3d42). I rendered it again from #73's head 1037494d,
as ux-designer-01, which is not a host operator, on 2026-12-07 at about
21:20Z: `fleet-deck snapshot agent ux-designer-01 --width` 80, 60, 50,
40 and 32, and `snapshot job ux-designer-01 j273 --width` 200, 80, 60
and 40. Each line below is quoted whole, as drawn; every `…` in it is
the renderer's. Live and paused lines were not rendered: a snapshot is
neither, so A2.4 and C.6 check them on fixtures.

**Seen.**
- Agent view line 1:
  - 80: `ux-designer-01 @ develop-qzapp · snapshot · oldest value 27 s ago`
  - 60: `ux-desig… @ develop-qzapp · snapshot · oldest value 26 s ago`
  - 50: `@ develop-qzapp · snapshot · oldest value 31 s ago`
  - 40: `@ de… · snapshot · oldest value 38 s ago`
  - 32: `snapshot · oldest value 43 s ago`
  From 60 down, line 1 does not hold the whole login; from 50 down, no
  part of it. At 40 the status words take 32 of the 40 columns.
- Agent view line 2, at every width from 80 to 40: `ux-designer ·
  interweave (jobs not read)`; at 32: `ux-designer · i… (jobs not
  read)`.
- Job detail line 1:
  - 200 and 80: `ux-designer-01 @ develop-qzapp · j273 · ? · ? · snapshot
    · oldest value 44 s ago` (45 s at 80)
  - 60: `ux-designer-01 · j273 · ? · snapshot · oldest value 46 s ago`
  - 40: `ux-d… · snapshot · oldest value 47 s ago`
  At 40 the line holds no job id and no state.
- The non-operator banner, agent view: at 60 its third line is
  `attention, jobs, tokens and usage. Open the deck as the ope…`, at 40
  `runtime/hosts/registry.json. It blocks …`; the remedy is not drawn
  whole at either. At 80 it is whole in three lines. On job detail
  (one section blocked) it is whole at 60 and cut at 40.

**Judgement.** #73 built the text as it then stood: C2 cut the title
from its end and kept the status words whole down to about 32 columns.
So the 40-column lines that do not say whose screen it is follow from
that text, not from a fault in the build.

**Now specified** (revised: narrow), for a later build:
1. The status words have a short form (C2), taken before the host
   leaves line 1 on the agent view, and after the host and priority
   leave on job detail.
2. The agent view keeps the login whole on line 1 as long as it can:
   the host moves below it, then the login (A2). The age never leaves
   (section 2). Below line 1 the login, the host and the where-piece
   start a new line when they do not fit, and the reason is never
   cut. A login is never cut from its end; on a pane narrower than the
   login, it is cut in its middle and keeps its last three cells.
3. Job detail keeps the job id and state on line 1 and moves the login
   to line 2 whole, then the state, then the job id (C2).
4. A banner that does not fit in three lines counts its sections, then
   takes the lines it needs; a word wider than the pane is broken, not
   cut; the remedy is never cut (section 10).
5. A2.3, A2.4 and C.6 check it.

**Taken and left from rust-ui-dev-01's options.** (a) short status
words: taken, as a step of each drop order rather than a fixed width of
about 50 columns, so a short login keeps the long form where it fits,
and a 25-cell login's agent view shortens it below 75 to 78 columns
(by the age's width), its job detail at 80 only with a long state and
age. (b) the job id and state
before the login: taken, but the login moves to line 2 whole instead of
being cut, because a cut login names two agents (finding 19). (c) the
host to line 2: taken for the agent view. The three-line cap on the
banner is kept as the usual height; it no longer cuts the remedy.

**Not measured.** The deck's real width on the operator's screen (H2,
still open), so whether a pane ever reaches 20 to 28 columns; and the
short pane with one or two banners (section 10).

## 16. Review of #73 as merged (section 14 items 1-5)

Reviewed by ux-designer-01 (job j274), 2026-12-07, on master at
32e79747, which holds #73 as merged (71875fb8; rust-ui-dev-01, REPLY
01a25258-140a). The judgement is against section 14 as #73 built it;
the narrow title lines are section 15's, already handed on (REQUEST
01a25278-a3c4) and not repeated here. Between section 15's renders
(1037494d) and the merge, two commits changed the causes on Hosts, the
Delivered pointer, the known cause's match and compare's cut mark, not
the title lines; the agent view's line 1 at 40 still reads `@ d… ·
snapshot · oldest value 4 min ago`, as section 15 found.

**How it was seen.** `fleet-deck snapshot` from master, as
ux-designer-01, which is not a host operator, at about 21:55Z: `board`,
`hosts` and `prs` at 200 and 80; `agent` of ux-designer-01,
rust-ui-dev-01 (develop-qzapp) and operator-fabric-h2 (fabric-h2) at
200 and 80; `job ux-designer-01 j274` (open) and `j273` (closed) at 200
and 80. The fleet-deck test set (`just fleet-deck-test`'s nine modules)
ran: 683 tests, OK. A line taken from a test is a reading of the code,
not of a person's screen, and is labelled so.

**Holds.**
1. Item 1, at 200 and 80: job detail's title line keeps the status
   words whole, `ux-designer-01 @ develop-qzapp · j273 · done · snapshot
   · oldest value 24 s ago`; the agent view's line 1 is whole at 80.
   (Seen.)
2. Item 2: the closed job j273 says `not kept: the closed jobs list does
   not keep it` once, under Source, and `not kept (see Source)` under
   the five sections after it; `created: not kept (see Source)` beside
   `updated 21:46Z (1 min ago)`; the title has no `· ?` priority. (Seen.)
   `not sent yet` and its pointer: test only
   (`test_report_render.py` :295-297), because this login's open list
   is refused.
3. Item 3, for the known cause: every banner (board, agent view, job
   detail, Hosts) reads the cause, what it blocks and `Open the deck as
   the operator's login.`, with no fabric-ctl transport text; job
   detail's open-list line follows C2's failed template, remedy in
   place. (Seen.)
4. Item 4, two banners at most, ordered, and the more-causes line:
   tests only (`test_view_render.py`
   `test_banners_are_ordered_by_sections_blocked_and_limited_to_two`,
   `test_the_more_line_counts_the_sections_past_two_lines_and_never_cuts_its_pointer`,
   `test_a_further_cause_of_agent_sections_only_is_said_in_its_hosts_block`).
   This login meets one shared cause, so no screen of it drew a second
   banner.
5. Item 5: line 2 reads `(jobs not read)` where the jobs op refused, at
   200 and 80. (Seen.) `(jobs not read yet)`: test only
   (`test_view_render.py` :1060, :1068).

**Unspecified, now specified** (each marked `revised: #73 review`):
1. The cause rule named its layers by example (`op:jobs: fabric-ctl
   jobs: …`). #73 strips those and the fleet section names, and keeps
   `hostexec: <program> on <host> as <login>: ` on purpose, pinned by
   `test_the_prefixes_each_layer_added_are_not_the_cause` as part of
   the cause. Seen:
   - rust-ui-dev-01's agent view, Closed jobs: `not read: hostexec:
     fabric-jobs on develop-qzapp as rust-ui-dev-01: sudo: a password is
     required`;
   - operator-fabric-h2's, Resources: `not read: hostexec: fleet_proc on
     fabric-h2: Host key verification failed.`;
   - the board's footer at 80: `? closed_jobs not read for 31 agents:
     hostexec: fabric-jobs on develop-qzapp as…`, cut before any of the
     cause is left.
   Section 10 now drops the program and the login, and keeps the host
   as part of the cause, drawn per screen. So fabric-h2's Host-key
   failure, the same on its agents' Resources and Closed jobs, becomes
   one cause of two sections: a banner naming fabric-h2.
2. Every why names a section by its source's identifier: `closed_jobs`,
   `proc`, and in tests `prs_unplaced` and `states`. The person reads
   `Closed jobs` and `Resources` as the headings. Section 10 now gives
   one word per source, after the agent view's headings (heuristic:
   match between the system and the real world; the deck's own
   headings are the person's terms).
3. The board's footer gives one line a section, with the first agent's
   why and every failing agent's count, and decides from that first
   why whether the section points at the banners: `? closed_jobs not
   read for 31 agents: … sudo: a password is required` counts the two
   fabric-h2 agents, whose own why is `Host key verification failed.`
   The line says something false of two agents, and had the first
   agent's cause been a banner's, the other cause would be said nowhere
   on the board. Section 10 now gives a line for each section and
   cause, with its own count, the host when the count is all on one,
   and its place in the footer's limit; compare's `?` lines, built the
   same way, follow it.
4. On Hosts, fabric-h2's block reads `Agents   1 idle · 1 none · needs
   you ? · RSS ? · CPU ? · tok 7d ?`. Needs you and tokens point at the
   banner, but RSS and CPU fail for `Host key verification failed.`,
   which no banner gives, and nothing on the screen says it. #73 (its
   71875fb8) says a cause there only when it is past the banners.
   Section 4 now says any such cause under the Agents line, the state
   counts included; B.6 checks it.

**Not judged here.** The Hosts Agents line's `1 none` and the agent
view's `state none since -` for operator-fabric-h2 read as if nothing
were known; whether `none` is a state the board's words give is outside
section 14, and left for the review of B on an operator's screen.

**Still blocked from this login**, as in section 14: every populated
state (A1, B's host blocks, C2's sections, A1.6), the focus table
F1-F16 and keys in a pane, contrast and `NO_COLOR` on the operator's
theme, and the deck's real width (H2).

**Still not asked.** Section 10's question of a cause code or
person-facing text from the ops, now with two more causes seen in use
(`sudo: a password is required`, `Host key verification failed.`): for
fabric-coordinator and python-dev.

## 17. Review of #76 (section 15 items 1-5)

rust-ui-dev-01 built section 15 on #76 and asked for two rulings
(REQUEST 01a25299-a770). I reviewed its head d592b45b as ux-designer-01,
which is not a host operator, on 2026-12-07 at about 22:40Z. The
rulings went out first, in REPLY 01a252a4-5564, because they gate #76.
This section is what they changed here.

**Rendered.** `fleet-deck snapshot agent ux-designer-01 --width` 80,
60, 40, 32 and 24; `snapshot job ux-designer-01 j275 --width` 80, 60,
40, 32 and 20; `snapshot board --width` 80, 50 and 40. A snapshot has
no height. So for the short board I drove the board's renderer
(`view_render.board_lines`) from a script outside the tree, on the
same fleet data. It ran at widths 80, 50 and 40, heights 8, 10, 12, 14
and 16, with the first, the 17th and the last of 32 rows selected.

**Read on fixtures.** I read and ran the tests that check A2.4 and
C.6's paused clause (`test_view_render.py`
`test_a2_4_live_paused_and_a_long_login_on_fixtures`,
`test_report_render.py`
`test_c6_line_one_gives_up_parts_whole_and_the_login_moves_down`;
155 tests pass in those two files). Their assertions match the
acceptance text, line for line.

**Holds.**
- Agent view: the login stays whole on line 1 (`ux-designer-01 ·
  snapshot · 21 s ago` at 40). `@ develop-qzapp` moves below, and at
  32 the login moves below too (`snapshot · 22 s ago`, then
  `ux-designer-01 @ develop-qzapp`).
- Job detail: at 40 the job id and state stay on line 1 (`j275 · ? ·
  snapshot · 47 s ago`) and the login moves to line 2 whole. At 20
  the job id and state move below too, uncut.
- The age is on line 1 at every width rendered.
- The banner's cause and remedy are whole at 80, 60, 40, 32 and 24,
  and a wider word breaks after its `/`. `It blocks 4 sections`
  appears only past three lines.
- A2.3 and C.6 held at the widths they named when #76 was built.
  A2.3's 32-column line has since changed with A2's order (below), so
  #76's test that pins `ux-design… · in… (jobs not read)` changes
  with it, and so does
  `test_a2_2_the_where_piece_keeps_the_reason_whole_and_cuts_the_project_first`,
  whose reason moves under the where-piece (A2.2).

**Rulings.**
1. *Short board.* rust-ui-dev-01 proposed drawing no banner on a
   board whose body cannot show it beside one row, with the footer
   pointing at the agent view. The diagnosis holds, but the same fault
   remains one line taller. At 80 columns and 12 lines, with the 17th
   row selected, the banner is in the body and out of the window,
   while three footer lines read `see top`. On the live data of that
   moment the same held at 50 and 40 columns and 14 lines (the review
   of this text, on a fixture of its own, found 50 by 14 drawing the
   banner above the header; the live data's footer was taller). And
   from 50 columns down every `?` pointer is cut, and every host
   pointer once no banner is drawn: `develop-qzapp: memory not read
   (see top)` is 40 cells and stays whole. Ruled: the board never puts a banner in its body, and a
   pointer is never cut (section 10, E.3). The agent view, job
   detail and Hosts keep the banner in their body as section 10 had
   it: they select rows or blocks too, but PgUp scrolls the whole
   view there, so the top is reached without moving the selection.
2. *Count only where shorter.* Confirmed, with one change: one
   section is always named (section 10). `1 section` is 9 cells, and
   `closed jobs` and `pull requests` are longer, so comparing cells
   alone would draw the count the rule exists to avoid.

**Found beyond the rulings.**
- At 8 lines the board's keys line is not drawn: 1 row and 5 footer
  lines fill the pane, and the window is cut from the bottom. E.3 now
  checks the keys from 4 lines up. Whether master does the same was
  not checked.
- #76 cuts the board's keys line from its end. `BOARD_KEYS` is 54
  cells, so from 53 columns down `? keys`, the way to every other key,
  is lost: seen in the 50 and 40 board snapshots, and measured with
  the renderer's `cells()` and `fit()` by this text's review. K now
  gives the line a narrow form.
- The board's status line loses its age at 50 columns and below. A1
  had left it "as today", against section 2; A1 now gives its order,
  and A1.7 checks it.
- At 32 columns the where-piece is cut (`ux-design… · in… (jobs not
  read)`), and at 43 to 52 too (`@ develop-qzapp · ux… · in… (jobs not
  read)` at 43; the review of this text drove the renderer at those
  widths), but at 24 and at 40 to 42 it is whole. A2's
  order now starts a new line, then moves the reason down, before it
  cuts a name.
- Out of scope: the board's footer still draws `hostexec:`,
  `closed_jobs` and `proc`. That is section 16, which rust-ui-dev-01
  builds as j372 on the same PR.

**Not measured.** A real short terminal, a live or paused pane, the
operator's width (H2), contrast, and a screen reader's reading of the
new line splits.

**Now specified, for the build on #76 or after it:**
1. The board's banner never goes in its body; `see top` is drawn only
   while a banner is on screen (section 10).
2. A pointer is never cut (section 10).
3. One section is always named (section 10).
4. The board's status line follows section 2's order (A1, A1.7).
5. The where-piece starts a new line, then moves its reason down,
   before it cuts a name (A2, A2.3).
6. What gives way on a short board, in order (section 10).
7. With no banner drawn, no line past the banners (section 10).
8. The board's keys line keeps `? keys` at every width (K).
9. E.3, A1.7 and A2.3 check them.

**Carried, not decided here** (from the review of this text): a job
not found draws a banner for one failed list (#76, and phase 1
before it), which section 10's "two or more sections" did not
cover; the count rule now names it, and C2's acceptance does not yet
check it.

## 18. Review of #76 at 7def2748 (sections 15 and 16, and the rulings)

rust-ui-dev-01 built section 16 and rulings 1 and 2 on #76, head
7def2748 (REPLY 01a252ce). I rendered it as ux-designer-01, not a host
operator, on 2026-12-07 at about 23:30Z:
`snapshot board --width` 200 and 80, `snapshot agent rust-ui-dev-01`
(develop-qzapp) and `snapshot agent operator-fabric-h2` (fabric-h2) at
80, and `snapshot hosts --width 80`; and I drove the board's renderer,
as in section 17, at widths 80, 40 and 30 and heights 4 to 12.

**Holds (E.2).**
- No why line holds `hostexec:`, `op:` or a source identifier; the
  headings' sources (`op:states`, `proc-local`) stay.
- The board's second banner reads `not read on fabric-h2: Host key
  verification failed. It blocks resources and closed jobs.`; the
  fabric-h2 agent's view gives the same cause without the host.
- The footer counts `? closed jobs not read for 29 agents on
  develop-qzapp: sudo: a password is required`, the develop-qzapp
  agents whose own view gives that cause; at 80 the shared line reads
  `? 7 sections: not read (see top)`, and the one-section cause keeps
  its start.
- Hosts says `Agents not read: Host key verification failed. It blocks
  resources.` under fabric-h2's block, whose heading names the host.
- Ruling 1 holds as the REPLY gave it: no frame draws `see top` without
  a banner, and the pointers wrap whole.

**Differs from this text as revised by section 17, after #76 was
built to the REPLY** (for the build on #76 or after it; rust-ui-dev-01
decides which, with the closing review):
- The board's status line still loses its age at 40 and 30 (A1).
- The keys line still loses `? keys` from 53 columns down (K).
- The short board drops the `?` lines before the host lines and gives
  the freed line to a second row: at 40 columns and 5 lines no line
  points at the cause (rust-ui-dev-01's Q1). Section 10's order now
  keeps one pointing line over the header and over every extra row.

**Answered.** Q2: `fabric`, `accounts` and `disk` are drawn by no
screen, so no why names them; nothing to add. Q3: stale lines name the
host when their agents share one; the PRs and plan stale forms are now
in section 10; session's two sources are one section, so their shared
cause alone is no banner, as section 10's word list says.


## 19. Review of #83 (item D) as merged, a3931725

**What was reviewed, and how.** Section 6, D.1-D.12 and F17-F19
against master a3931725 (#83, head 1a1cb3b6). Three kinds of evidence,
kept apart:
- (R) Read: `fleet-deck/job_shell.py` (`bound_key` among it),
  `fabric_view.py` (`HandOver`, `AgentNav.keys`), `view_render.py`
  footers.
- (T) The tests: `python3 -m unittest test_job_shell test_fabric_view
  test_report_render`, 198 run, OK (9 skipped).
- (L) Live, as ux-designer-01, not `user`: a private session of the
  installed binary (0.10.0) with this tree's plugin linked, a scratch
  config with `ui.toast.delivery = "herdr"`, keys sent through the
  client's terminal (`ctrl+6 t`), panes, focus and toasts read through
  herdr's CLI. This login is no host operator, so its own open jobs
  are not read: a real press on a job detail ends at the not-read
  notice. The split's own step was therefore also run by hand with
  the argv `split_argv` builds (marked "stand-in"): the pane, moveto,
  geometry, focus and close are real; the action's checks on an open
  job are not.

| case | result | evidence |
|---|---|---|
| setup | pass | (L) without `ui.toast.delivery` binds nothing and names the setting; with it, says the key is free, and `--write` binds it; reload applied clean |
| D.1 | pass (stand-in), in C4 contexts (a) from the board and (b) the overlay | (L) a focused split: `job j271 worktree:`, the path alone on the next line, moveto's banner, a prompt in `~/projects`; `cd` to the path lands there. The real path (open job, as `user`) not run |
| D.2, F19 | pass | (L) on the board and on the agent view: `no job open in this pane: not opened` / `open a job's detail, then press again`; no pane, focus unchanged |
| D.3 | fixture pass; live in (c) not run | (L) in (a) and (b) a killed view closes its pane, so the old live step had no pane to press in there (revised above); the fixture gives the killed-view notice. The live kill in (c), whose shell outlives the view, is owed |
| D.4, D.9, D.10 | pass | (T), (R) in the checked order |
| D.12 | (T), (R) | the fixture order; the live step in (c) is owed |
| D.5 | not-read: pass; not-open: (T) | (L) a real press with jobs unread gives `jobs of ux-designer-01 not read: not opened` / `try again later: <cause>`, remedy first. The unplaced login's body is revised (section 6) |
| D.6 | (T), and rust-ui-dev-01's (L) | not run here |
| D.7 | pass, but moveto's refusal not run | (L) `cd /nonexistent; exit` held the pane on `ux-designer-01's shell ended (status 1); Enter closes this pane`; Enter closed it; `exit` closed at once |
| D.8 | titles: (T); reader half blocked | no screen reader run against herdr's toasts |
| D.11 | by construction (R) | the action calls no `pane run`/`send`; not run on a real account tab |
| F17 | pass with a finding | (L) the split takes focus; the view keeps its job; unfocused it leads with `PAUSED`. The split halves the view: 174 to 87 columns in the tab, and in the overlay it un-zooms it to about 41 columns, where the footer reads `↑↓ scroll  prefix+t shell  Esc back  q c…` (finding 1) |
| F18 | pass | (L) after `exit`, and after Enter on a held pane, focus returned to the view's pane, same job |

**Findings, to rust-ui-dev-01.**
1. The footer loses `? keys` at the width D's own split gives (section
   8, "Every footer", now required for every footer). Live (L): in
   the overlay under 52 columns. Computed (R) from `job_shell_keys`:
   61 in the account tab, not run there.
2. The not-open-job notice sends a login no longer placed to the agent
   view; section 6 now proposes `back to the board: <login> is no
   longer placed` for that case (words to language-culture; given
   as N5, section 6 "The words", j324).
3. The setup's last line names `reload-config` but not that views open
   before it do not name the key until reopened (section 6; given as
   S10, section 6 "The words", j324).

**Rulings on #83's three deviations.** 1, environment entries for
account, job and path: accepted, section 6 revised. 2, the footer
names the key only where herdr's `config check` keeps it, a partly
disabled list named nowhere: accepted as the person-facing behaviour,
section 6 revised; whether a view may run `config check` under ADR-046
rule 4 is fabric-coordinator's to say, not this text's. 3, the
no-longer-listed job draws its line, then its last values DIM: this
is C2's text, now with "with no last value, the line alone".

**Open, not findings.**
- The overlay stays un-zoomed after D's pane closes (live). Whether it
  should zoom back is herdr's behaviour and not specified here; a
  hypothesis to check with the operator: a person who opened the
  overlay full-screen expects it back full-screen.
- A 91-character path is wrapped by the terminal at 43 and at 87
  columns. It is still alone on its line; whether a mouse copy across
  the wrap gives the path whole, without a line break, is not checked.
  (revised: j329) Job detail's Worktree path is broken by the deck
  itself, after a `/` (C2 item 7). A break the deck draws is a real
  line end, so a copy across it carries a line break. That limit is
  written in item 7. Only D's banner, which the terminal wraps, is
  still unchecked.
- (revised: j329, settled by #87) The deck asks
  `fabric-ctl <login> worktree <jN> --timeout W` itself, one ask per
  row in sight, side by side. It never goes through fleet.py's
  `worktrees` section, so fleet.py needs no change for C.1a. The
  point below is kept as it was found.
- C1 wants a view's `worktree` asks for the rows in sight out
  together (C.1a). At agent-fabric 47e13baea fleet.py's `worktrees`
  section asks one job after another (`worktrees_read`, `for job in
  ids`), so C.1a's canned op, which answers none of the five until all
  five asks arrive, would see one ask per W. The section also asks
  every open job that records a worktree, not only the rows in sight
  (C.1a wants those alone), and `fabric-fleet` has no per-job
  selector. So either way, a job selector or side-by-side asks, needs
  a change to fleet.py: rust-ui-dev's and python-dev's to settle when
  C1's row is built. python-dev-01's j325 (agent-fabric PR #896, the
  `worktree` op beside the account's loop; section 9's Q-P9) is the
  account's half, not this one. Side-by-side asks without a selector
  would still ask the rows out of sight, so C.1a's rows-in-sight rule
  needs a selector, or another filter, in any case.
- C1's `worktree …` at a snapshot's end has no check (C1): once the
  deck's asks are built, a fixture whose asks together outlast the
  snapshot's 120 s is owed with it.
- Still owed as `user` on the real deck: D.1, D.7 (another host's
  account, moveto's refusal) and D.11, D.1, D.3, D.12 and F17 in context (c), and the
  board snapshot with no `--width` (section 8, j1351).
