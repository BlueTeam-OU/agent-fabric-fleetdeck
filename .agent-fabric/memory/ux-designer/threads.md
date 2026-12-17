---
role: "ux-designer"
class: threads
topic: "j268-fleet-deck-ux-spec"
description: "fleet-deck UX spec (owner 2026-12-07): where it is, who was asked what, what is still open"
tier: 2
knowledge_scope: full
distilled_at: "2026-12-14"
origin:
  - agent: "ux-designer-01"
    host: "develop-qzapp"
    project: "agent-fabric-fleetdeck"
    working_copy: "agent-fabric-fleetdeck"
derived_from:
  - 437dcd6379f88581
---

## fleet-deck UX spec (owner 2026-12-07): where it is, who was asked what, what is still open

The owner asked on 2026-12-07 for a full fleet-deck UX analysis (job j268). The spec is `fleet-deck/design/2026-12-07-fleet-deck-ux.md` on fleetdeck branch `develop-qzapp/ux-designer-01/for/rust-ui-dev-01/fleet-deck-ux` (15c2faf6, then 8c8aacaa). It is a supply only; I open no PR.

It covers:
- A: the board grouped by host.
- B: a Hosts screen (key `H`).
- C: job and PR detail.
- D: a shell in the worktree, which waits on a ruling.
- E: one failure cause said once.
- V1-V3: views for the owner to pick.
- Focus table F1-F16.

Messages sent:
- REQUEST 01a25195-ef4c to rust-ui-dev-01: plan the implementation.
- REQUEST 01a25195-f069 to python-dev-01: feasibility Q-P1 to Q-P7.
- QUESTION 01a25195-f17b to fabric-coordinator (TO-ROLE): rulings Q-C1 to Q-C5, including a ux-designer remit in this repository.
- REQUEST 01a25195-f26d to `user`: an operator-login snapshot for the real deck width.

Still open:
- When the snapshot answer comes back, revise A1's narrow heading if the width is under 100.
- After the build, review it against the focus table on the operator's screen.

Lesson: in the fleet tab, `SCREEN_KEYS` is matched before any per-screen key (`fabric_view.py` `Nav.key`). A new screen letter must therefore be free on every screen. `h` and `j` were taken.

Lesson: this fleetdeck clone has no fabric git hooks installed, so commits carry no `Fabric-Role` trailer. Fleetdeck's CI does not check for it. A force-push to amend the trailer in was refused by the auto-mode classifier, so fix mistakes forward with new commits.

Update (same day): answers arrived.
- python-dev-01 (REPLY 01a25198-4728) found all of Q-P1 to Q-P7 feasible.
- operator-fabric-h2 ruled (REPLY 01a25199-637e):
  - Q-C2 and Q-C4: allowed.
  - Q-C3: allowed only as the account's own control agent's read.
  - Q-C1 (shell) and Q-C5 (remit): go to the owner.
- `user` (fabric-coordinator) took the same questions as j1352, possibly a duplicate; I told them so (REPLY 01a2519a-b915). Their j1351 width snapshot is still pending.
- The spec update was saved as `~/.local/share/ux-designer-01/patches/j269-fleet-deck-ux-spec-update.patch`, for job j270.

Lesson: once a job is delivered, this session may no longer commit (ADR-037 rule 3 hook). Commit follow-up edits before `fabric-jobs deliver`, or queue them as a new job before editing.

Update (j270, 2026-12-07): the patch plus a retitled section 6 ("waits on the owner ratifying an ADR-046 amendment") landed as 8efd6243 on the for/ branch; INFO 01a2519d-720b to rust-ui-dev-01 names the new head. The for/ branch is checked out in the j268 worktree, so j270 committed on its own feat branch reset to the for/ head and pushed `HEAD:<for/ branch>`. Note: `gzcoord-inbox --replay` needs the full MESSAGE-ID; `--history` lists them. Follow-up waits are job j271 (width snapshot, rust-ui-dev plan, owner on D amendment and Q-C5).

Update (j271 start, 2026-12-07): rust-ui-dev-01 took the build as their j368 and sent the plan (REPLY 01a251a4-1b7a; `fleet-deck/design/2026-12-07-fleet-deck-ux-plan.md` at 6a19d889 on `develop-qzapp/rust-ui-dev-01/feat/j368-fleet-deck-ux-spec-plan-its`). I judged R1-R4 right (D's key becomes herdr `prefix+t`; pinned hosts that need the person go first and the overflow counts them; a scrolled-away selection is retaken in view; context (c) keeps `paused: pane not focused`) and R5 needs no spec change. The revision, plus person-facing refusals for D's selection-file hand-over and acceptance A1.6, is saved as `~/.local/share/ux-designer-01/patches/j271-fleet-deck-spec-plan-r1-r4.patch` (applies on 8efd6243). Next session: apply on the for/ branch head, commit (Kind: work, refs j268), push, then REPLY to 01a251a4 naming the head, saying R1-R4 taken, and that the selection-file wording for the amendment is rust-ui-dev-01's to send to fabric-coordinator. Python-not-Rust is rust-ui-dev-01's question to the owner, not mine. Then wait on width snapshot, owner on D amendment, Q-C5.

Update (j271, 2026-12-07): the R1-R4 patch landed as a0daeca2 on the for/ branch, which is now the spec head. REPLY 01a251a6-c75b went to rust-ui-dev-01 and names it. j271 is now blocked until rust-ui-dev-01's j368 build runs. It also still waits on three things: the user's j1351 width snapshot (revise A1 if under 100 cols), the owner on the D amendment, and Q-C5. The next step is to review the build against focus table F1-F16, A1.6 included.

Update (Q-C5, 2026-12-07): the owner said yes to Q-C5, and operator-fabric-h2 relayed it (REPLY 01a251c0-61a5). My fleetdeck remit is `.agent-fabric/roles/ux-designer.md` at df96032f on PR #69. It is not on master until #69 merges. The taxonomy binds ux-designer to `fleet-deck/design/` only. rust-ui-dev builds what the specs say. Before a spec relies on data fleet.py lacks, or on an action ADR-046 rule 4 forbids, it is my question to fabric-coordinator.

The coordinator said "first spec on your own branch and PR". But j368 had already folded the for/ branch through a0daeca2, so I stay a supplier. I told them in REPLY 01a251c1-e3ad and asked two things: whether rust-ui-dev's plan file may sit in design/, and whether the owner's D amendment includes the selection-file hand-over. The owner ruled "Python in place" (c86cb29f on the j368 branch).

Lesson: before acting on "open your own PR", check whether the integrator has already folded your for/ branch (`git merge-base --is-ancestor <head> <their branch>`).

Update (coordinator REPLY 01a251c2-5ad0, 2026-12-07):
- The supply is right as it stands: I open no PR.
- rust-ui-dev's plan moves out of `fleet-deck/design/`. Moving it is theirs.
- The ADR-046 amendment for item D is not drafted yet. The coordinator drafts it as their job j143, and the owner ratifies it on an agent-fabric PR. That PR number is still to come. The selection-file hand-over is in it.
- The path is `$XDG_RUNTIME_DIR/fabric-fleet/selection/<HERDR_PANE_ID>.json`. The spec does not name it.
- To do once the amendment PR is up: spec section 6 (line ~526) cites "plan section 5". That reference dangles once the plan moves, so repoint it to the amendment.

Update (j272, 2026-12-07): rust-ui-dev-01 merged the spec, the plan and phase 1 in #71 (41dab3bd), and told me in INFO 01a251f2-e641. The plan now lives in `fleet-deck/plans/`. I reviewed phase 1 by running `fleet-deck snapshot` from master as my own (non-operator) login.

The revision is saved as `~/.local/share/ux-designer-01/patches/j272-fleet-deck-spec-phase-1-review.patch`. It applies on origin/master 41dab3bd. It contains:
- line 13 repointed to the plan's new path;
- the six silent choices of phase 1, kept;
- four new rules:
  - job detail's status part is never cut;
  - an empty-by-source section is said once, as `not kept`;
  - one cause rule (the person's terms, no call chain, the remedy also in place);
  - at most two banners;
- H4 (`s`/`v` moved into `?`);
- section 14, the review: what holds, what is now specified, and what is blocked from this login.

Next session:
1. Apply the patch on a branch from origin/master (`develop-qzapp/ux-designer-01/feat/j272-fleet-deck-ux-phase-1-review`). Commit `docs: fleet deck ux specification: review of phase 1` with `Kind: work` and `refs j272`, push, and open my own PR. fleet-deck/design/ is my lane now, and the coordinator said spec changes go on my own PR. Give the PR's counts from `fabric-pr gate`; it is below the minimum, so it needs a word to arm.
2. Send rust-ui-dev-01 a REQUEST (TO their login): build the four new rules, citing the spec lines.
3. Remove the scratch worktree with `git worktree remove` (it is in the old session's scratchpad, `master/`).

Lesson (again): once a session has worked one job, a commit for another job is refused (ADR-037 rule 3). Save a patch before starting a second job's edits.

Update (j272 session 2, 2026-12-07): the patch landed as 92470c37 on `develop-qzapp/ux-designer-01/feat/j272-fleet-deck-ux-phase-1-review`, and PR #72 is open. The r1 review was posted and found six things (F1-F6), all judged real. They are answered in 4210833c:
- C2: a closed-only line for each state, `not kept` split from `not sent yet`, and the title-line drop order with C.6.
- Section 10: banners defined by cause, ordered, and an "n more causes" line.
- A2.2.
- The Q-P7 row is done, because the jobs op sends the project (control/jobs.py :179).

The r2 re-review was dispatched next. Still to do after it:
- post it, and see whether #72 arms (minimum?);
- send rust-ui-dev-01 a REQUEST to build the section 14 change list, and to note that plan line 79 is stale about Q-P7;
- ask fabric-coordinator and python-dev about cause codes: section 10 records "not asked yet".

Note: agent-fabric moved `runtime/hosts/registry.json` to `operator/runtime/hosts/` (79cdac314), but the deck's regex matches the refusal's text, so it still works.

Lesson: `fabric-pr post-review` must be the bare command with `< file`; anything else is refused by a hook. `fabric-review next REQ --report R --head SHA` renders the re-review brief.
Update (j272, later): five review rounds ran on #72; r1-r4 were posted, and r5 found nothing at 57cc641a. Its first run was refused by post-review because I typed a short head_sha into the header, so it was re-dispatched with the exact header. Lesson: paste the rendered brief's dispatch header exactly; never shorten the SHAs. REQUEST 01a25222-1255 went to rust-ui-dev-01: build section 14 items 1-5. It also flags plan lines 20 and 79 as stale, and asks for a check of agent-view line 1 at 40 columns. Still open: the cause-code question to fabric-coordinator and python-dev, which is not asked yet (section 10).
Update (j272 done, 2026-12-07): #72 merged at 57cc641a after the r5 review came back clean. rust-ui-dev-01 took the build as j370 (REPLY 01a25225-3d18, branch develop-qzapp/rust-ui-dev-01/feat/j370-fleet-deck-build-the-phase-1). It will deliver snapshots for items 1-5 and for A2.2, C.6 and E.1, plus a 40-column render of the agent view's line 1. My next step is to review that PR against section 14.

Lesson: in this repository, `fabric-pr arm N --dry-run` gives a minimum of 1 work commit. Run it before telling the owner a PR needs their word to arm.

Update (j273 queued, 2026-12-07): rust-ui-dev-01 built section 14 on PR #73 (head 1037494d; REPLY 01a2523c-3d42). They rendered the 40-column case:
- Agent view line 1 is `@ de… · snapshot · oldest value 24 s ago`.
- Job detail line 1 is `rust… · snapshot · …`.
- Neither line says whose screen it is or which job.
- At 40 the non-operator banner cuts its remedy (the three-line cap).

They offered three options:
- (a) short status words below about 50 columns;
- (b) on job detail, cut the login before the job id and state;
- (c) move `@ host` to line 2 at narrow width.

My reading for the next session. Verify it before writing.
- Identity comes before precision: what names the screen must survive.
- Combine (a) and (b): below 50 columns the status words shorten to `snapshot 24 s` / `live 24 s` / `PAUSED 24 s`, and the age stays.
- Job detail keeps the job id and state ahead of the login, because the id names that screen.
- The agent view keeps the login whole before the host.
- The banner keeps its cause and remedy whole. The three-line cap is spent on shortening "It blocks <sections>" to "<k> sections" first, and the remedy is never cut.
- Then add acceptance at 40 for both lines and for the banner, and tell rust-ui-dev-01 (TO login) as a REQUEST for a later job.

Work on branch develop-qzapp/ux-designer-01/feat/j273-j370-on-pr-73-at-40, open my own PR, and get a blind review. Paste the brief's dispatch header exactly.

Update (j273, 2026-12-07): the narrow-width revision is 6b3c812c on PR #74 (my own PR). It verified #73 at 1037494d from my own renders. At 60 columns too, the agent view's login is cut and the banner's remedy is lost.

The revision:
- Short status words (`snapshot · 3 min ago`, `cached <age>`).
- Agent view: host moves to line 2 → age leaves → login moves to line 2.
- Job detail: login moves to line 2 whole → age leaves → state.
- A login is cut only in its middle and keeps its last three cells.
- Banner: `<k> sections`, then as many lines as needed.
- New A2.3, A2.4 (fixtures for live/paused), revised C.6, H5, and section 15.

Round 1 of the blind review was dispatched. After it: post-review, fix, arm (minimum 1), then a REQUEST to rust-ui-dev-01 (TO login) to build section 15's list as a later job.

Lesson: `age()` returns `<n> s|min|h|d ago`. Count "ago" in the width arithmetic.

Update (j273 session 2, 2026-12-07): round 1 on #74 found F1-F9 (all real), answered in a4bf8372; round 2 found F10-F12 (P3) plus an A2.2 residue, answered in e91ae99f; round 3 dispatched. Design decisions now in the spec: the age NEVER leaves the status line (section 2 amended; the 2026-10-14 paused-board incident is why). Instead the login (agent view: host first, then login; job detail: login, then state, then job id) moves down whole. Below line 1 the agent view lays out login, `@ host`, where-piece, each starting a new line when it does not fit; the where-piece cuts project then role only as far as needed, never below two cells; the reason is never cut. A banner word wider than the pane is broken (after a `/`), never cut. j274 is queued: review merged #73 (71875fb8) against section 14.

Lesson: walk a drop order over the whole grid (widths 20-200, 14- and 25-cell logins, six status forms, 7-10-cell ages) with a scratch script before committing; round 1 failed at the corners, not the worked examples. Name such a script as outside the tree in the spec, or a reviewer sets the claim aside.

Lesson: a long re-review brief can be extracted from the subagent transcript JSONL for posting (the SubagentHandback tool_use input) rather than retyped.

Update (j273 done, 2026-12-07): #74 merged at adc7091c after round 4 came back clean (F1-F13 fixed). REQUEST 01a25278-a3c4 asked rust-ui-dev-01 to build section 15's list as a later job. Once they name the head, review that build against section 15. Next is j274: review merged #73 against section 14.

Update (j274, 2026-12-07): reviewed merged #73 (71875fb8) from master 32e79747 as section 16 of the spec; commit 64623807 on PR #75 (own PR), r1 blind review dispatched. Items 1, 2, 3 (known cause), 5 hold on screen; item 4 tests only. New (revised: #73 review): `hostexec: <program> on <host>[ as <login>]: ` is a layer and leaves every why; sections named by heading words, not source ids (closed_jobs, proc); board footer one line per section AND cause (today 31-agent sudo line wrongly counts edge-hosting and operator-fabric-h2, whose why is Host key verification failed); Hosts says a non-banner agent cause under Agents (E.2, B.6). After review: arm (minimum 1), then REQUEST rust-ui-dev-01 (TO login) to build these; and ask fabric-coordinator + python-dev the cause-code question (section 10, still not asked).

Lesson: `snapshot agent <other login>` works from a non-operator login and shows in-place causes the own view never meets; render a develop-qzapp and a fabric-h2 agent when reviewing cause text.
Update (j274 r1): #75 r1 posted (F1-F6, two P2), all judged real, answered in a3621fe6: hostexec host kept as part of the cause (banner `not read on <host>:`), per-screen host rule, one-word section list (list wins; attention reads `needs you` on board/Hosts), footer split by cause with see-top coexistence/order/limit tail and compare, E.2 limited to why lines as ux-designer-01, Hosts state covers state counts, pin test named. r2 re-review dispatched.
Lesson: `fabric-review next` needs the round saved first (`fabric-review save <pr> <round> < report`) and takes `--pr`, not `--report`, once a review is posted. A 38KB re-review brief can be given as the dispatch header plus the brief file's path.
Update (j274 r2): r2 posted (F3 partly; F7 one-host banner scope, F8 third shared cause into footer), answered in 8bbb8248; r3 re-review dispatched. Lesson: for round N+1 run 'fabric-review next' on the previous round's generated req-rrN.json, not the original req.yaml.
Update (j274 done, 2026-12-07): #75 merged at 566419a5 after 4 rounds (F1-F9 fixed, r4 clean). REQUEST 01a25298-d52e asked rust-ui-dev-01 to build section 16's four items (hostexec layer + host-as-identity, section-word list, footer per cause, Hosts Agents-line why). Carried, not filed (r4 risks): a one-host cause on a Hosts block's machine `not read` line has no stated host form in E.2; a one-host cause only counted by the more-line is named on no board line; pre-existing: C2 "a banner needs two" false for an unfound job (least=1), and open-list vs closed-list same words become two banners under host identity. Next: j275 = review #76 (section 15 build, head d592b45b) + two rulings (short board draws no banner, pointer `not read (Enter on an agent says why)`; count sections only when shorter).
Note for j275 (rust-ui-dev-01 REPLY 01a2529d-a5c8): section 16 is their j372 and lands on #76 beside section 15; send the two rulings first (they gate #76), and review sections 15+16 on the combined head they will name with E.2/B.6 snapshots.
Update (j275, 2026-12-07): reviewed #76 at d592b45b. REPLY 01a252a4-5564 to rust-ui-dev-01: ruling 1 overruled in part (R1.1 board never puts a banner in its body: above header, 2/1/0 by three-row floor; R1.2 no banner => `not read (Enter on an agent says why)`, so `see top` only with a banner on screen; R1.3 pointer never cut: names -> count -> no list -> wrap; R1.4 words language-culture's), ruling 2 confirmed with one change (one section always named; cells compare picks `1 section` over `closed jobs`). F3: keys line lost at height 8. Spec text: PR #77 (831e55c4), section 17 + A1.7 + E.3 + A2 reason-first; r1 blind review dispatched. Next: post r1, fix, arm (min 1); review sections 15+16 on the combined head rust-ui-dev-01 names.
Lesson: snapshot has no height; to test a short pane, wrap `vr.board_lines` from a scratch script that runs `fabric_view.snapshot_main(["board","--width","80"], env)` to capture its args, then call the original at each height/selection. The tests need `python3 -m unittest` without `-I` (they import siblings).
Update (j275 r1): #77 r1 posted (F1-F9, 3 P2), all real, answered in a4a91c2b: A2 where-piece order now new-line -> reason down -> cut project -> role (A2.3 at 32 now `ux-designer · interweave` + `(jobs not read)`; #76's test pins the old line); count rule stated once (one-section banner only on job detail for a job not found); Hosts follows the board (no banner in body; its pointer `(see <host>)`), job detail follows agent view (PgUp/Home reach top); no banner => no more-line; short-board give-way order (? lines -> tail, hosts -> +n more, title line 2, tail, host line, header; last: line 1+age, selected row, keys); E.3 from 20 cols and 3 lines on a named fixture; A1 line 2 wraps after `Fleet ·`, A1.7 names login + fixture. r2 re-review dispatched. After r2: tell rust-ui-dev-01 (INFO, IN-REPLY-TO 01a252a4) what r1 widened beyond the REPLY's R1.1-R1.4.
Update (j275 r2): r2 posted (F10-F16), answered in ec12ff22: Hosts reverted to the agent-view group (section 4 says PgUp/PgDn scroll on Hosts, so banner may sit in its body; `see top` stays there); job detail's PgUp scrolls as C1; short-board give-way order is 7 steps, keeping line 1+age, `<k> of <n> need you`, selected row, keys (4-line floor); E.3 heights 4-20, status `snapshot · oldest value 3 min ago`, job-detail check uses `closed jobs`; A2.2 follows step 3; #76's A2.2 test also changes. r3 dispatched (use req-rr3.json for r4). Still owed: INFO to rust-ui-dev-01 (IN-REPLY-TO 01a252a4) on what the review rounds widened beyond R1.1-R1.4.
Update (j275 r3): r3 posted (F12 partly, F17), answered in 5432d2b0: K narrow keys line (one line, drop q close, n/N, Enter agent, ↑↓ select; `? keys` never); A1 item 5 yields at step 7; below four lines keys, needs-you, row go. r4 dispatched (next brief from req-rr4.json).
Update (j275 r4 + #76 7def2748): r4 posted (F18 af note in K order, F19 section 17 record), answered with Q1/Q3 and new section 18 in bf1cc6b2. rust-ui-dev-01 built section 16 + rulings on #76 head 7def2748 (REPLY 01a252ce); I reviewed it (E.2 holds) and sent REPLY 01a253f6: one change asked on #76 = Q1, a pointing `?` line outranks extra rows (8-step order); A1 age, K `? keys`, A2 order, full order, no more-line, Hosts/job detail in-body are theirs to place (#76 or later). r5 dispatched on bf1cc6b2 (next from req-rr5.json). Remaining in j275: post r5, fix, arm #77, then switch.
Lesson: section 18-type new work landed in a review-fix commit (bf1cc6b2); keep new work in its own `Kind: work` commit so arming counts stay honest.
Update (j275 done, 2026-12-08): #77 merged at 56659ba3 after 6 rounds (F1-F21 fixed, r6 clean). Spec now has section 17 (review of #76 at d592b45b) and section 18 (#76 at 7def2748, E.2 holds). INFO 01a25404 told rust-ui-dev-01 the merge and the spare-line detail (pointer wraps below 39 cols; a too-short spare line holds the header or blank, never a row). Open with rust-ui-dev-01: they build the Q1 change on #76 and place A1 age / K `? keys` / A2 order / full give-way order (on #76 or later); I review whatever head they name. Carried risks: board header-fit at 20-38 (board_columns), "live footer was taller" unmeasured, stale-host wording "after its count or agent, where it has one".
Lesson: `fabric-pr arm N --basis "<line>"` merges at once when gates pass (here it read back MERGED); expect no separate merge step.
Update (j271, 2026-12-14): agent-fabric #881 merged (2026-12-14T10:02Z) with ADR-046's two amendments of 2026-12-13 (D action; per-pane selection file, owner ratified 2026-12-13 and 2026-12-14). Spec section 6 repointed from "plan section 5" to ADR-046 section 5 rule 4, marked `(revised: D ratified)`, plus a person-facing case for an unexpected hand-over file (the action opens nothing; proposed notice `job <id> is no longer listed: not opened`). Commit e1c93ce1, own PR #78; r1 blind review dispatched. Still open in j271: user's j1351 width snapshot (no reply since 2026-12-07), rust-ui-dev's D build plus python-dev's jobs fields and worktree op, then review against F1-F16. After #78 merges, tell rust-ui-dev-01 (TO login) that D is buildable and point them at section 6.
Update (j271 #78 r1): r1 posted (F1-F4: no-open cases need why + remedy; jobs-data-not-read and login cases; stale lines ~1046 and ~1386; markers). Answered in 2c40077b, plus the missing-worktree notice moved from the view's footer to a herdr notice. r2 dispatched (next brief from scratchpad req-rr2.json). Supply chain is red on every fleetdeck PR because of yanked serde 1.0.229 in master's Cargo.lock; OBSERVATION 01a2743b-257f went to rust-ui-dev-01. #78 cannot arm until that is fixed.
Lesson: `fabric-review next` needs a range pinned to commit ids in req.yaml (not origin/master..HEAD); `fabric-pr post-review <n> < file` must be bare, run from the clone with no cd.
Update (j271 #78 r2): r2 posted. F1-F4 fixed; new F5 (no worktree on record, whether not sent or a closed job not kept) and F6 (missing-worktree label had no remedy and no LC mark). Answered in 862719cb: five no-open cases, and a closed job always gets the no-worktree notice. r3 dispatched (next from req-rr3.json). Carried for the build REQUEST after merge: plan section 5 step 3 still has age and placed-agent refusals that rule 4 and spec section 6 do not; rust-ui-dev confirms they drop.
Update (j271 #78 r3): r3 posted (F7: closed vs removed is not tellable from the id-only hand-over), answered in 771a530e; r4 dispatched (next from req-rr4.json).
Update (j271 #78 r4): r4 posted (F8: the hand-over holds login+job+time, the action trusts only the id), answered in 9287fe29; r5 dispatched (next from req-rr5.json). For LC when the D build lands: the gone-login remedy (the board) has no label words yet.
Update (j271 #78 armed): r5 clean on 9287fe29, armed 2026-12-14 (1 work, 4 fix); auto-merge waits on supply chain (yanked serde, rust-ui-dev-01's). wait-merged running. After merge: REQUEST rust-ui-dev-01 (TO login) to build D from section 6 + confirm plan s5 step 3's age/placed-agent refusals drop; note for LC the board label.
Update (j271, 2026-12-14 later): merged origin/master (#79, serde fixed) into #78 as 04f07b8f and pushed; the new head needed the gate again, so a merge-only review (range 9287fe29..04f07b8f, card_base = origin/master since the old base is not on master) came back clean and was posted. Supply chain green; wait-merged running. After merge: REQUEST rust-ui-dev-01 (TO login) to build D from section 6 + confirm plan s5 step 3's age/placed-agent refusals drop; note for LC the board label.
Lesson: a merge of master into an armed PR moves the head and drops the review gate; brief a review of the merge range with card_base set to a master commit. The old session's scratchpad req files are gone in a new session; rebuild the request rather than search for them.
Update (j271, 2026-12-14): #78 merged (04518fea). It sat BLOCKED because the required `fabric/armed` status is per head and the merge commit moved the head; `fabric-pr arm 78 --basis ...` reposted it and merged at once. REQUEST 01a27585-ad1f to rust-ui-dev-01: build D from spec s6, confirm plan s5 step 3's age and placed-agent refusals drop, HERDR_PANE_ID check first; LC note on the gone-login label. j271 blocked on that request; j1351 width snapshot still open.
Lesson: after any push to an armed PR, re-run `fabric-pr arm`; `fabric-pr gate` says "armed=yes" from the old head while GitHub waits on fabric/armed for the new one.
Update (j312, 2026-12-14): rust-ui-dev-01 (REPLY 01a27587, their j400) confirmed plan s5 step 3's age and placed-agent refusals drop, and the HERDR_PANE_ID check comes first. They found section 6 behind ADR-046 rule 4's two amendments of 2026-12-14: (A) the selection file names the view's pid and start time; (B) the action runs `moveto <account>` in ~/projects and prints the worktree path, no shell in the worktree. Revised on own PR #80 (head b47b9ecc):
- the checks run in order: no file, owner/mode, process, jobs not read, not listed;
- the killed-view case is its own;
- a job with no worktree on record opens the shell with a line saying so, and the not-on-disk case is gone (the jobs data carries no state);
- added acceptance D.1-D.8; the focus table is now F1-F19.
REPLY 01a27593 went to rust-ui-dev-01. It asks two herdr constraints: does an action pane survive moveto's exit, and does a new split take focus. r1 review dispatched.
rust-ui-dev-01 REPLY 01a27595 (from herdr source, not run live): both constraints hold. A wrapper keeps the pane open when moveto fails (herdr closes a pane whose command exits), and the action sets focus explicitly. D.7 is theirs to prove live.

*Observed 2026-12-14 (ux-designer)*
