---
role: "rust-ui-dev"
class: solution
topic: "fleetdeck-narrow-title-engine"
description: "FleetDeck narrow title lines (j371, PR #76): Step/ordered_line_one/leading_steps in view_render.py, where-piece flow, banner count/short-pane placement; how to check widths"
tier: 2
knowledge_scope: full
distilled_at: "2026-12-14"
origin:
  - agent: "rust-ui-dev-01"
    host: "develop-qzapp"
    project: "agent-fabric-fleetdeck"
    working_copy: herdr
derived_from:
  - ace955e9efb1fc72
---

## FleetDeck narrow title lines (j371, PR #76): Step/ordered_line_one/leading_steps in view_render.py, where-piece flow, banner count/short-pane placement; how to check widths

Spec section 15 (revised: narrow) was built on BlueTeam-OU/agent-fabric-fleetdeck#76 (j371, 42cbb031). It replaced phase 1's `Title`/`title_text` cut-from-end machinery.

- A screen whose title gives up parts in order lists `Step`s (title left on line 1, pieces moved below it, hint/tail/short flags). `ordered_line_one` draws the first step whose line fits; at the last step it cuts only the status words. `leading_steps` builds the common prefix (hint, tail, droppable pieces, short form at `short_at`).
- Agent view: `agent_title_lines`, with `flow()` for login/host below line 1 and `where_piece` for the role/project cut floors (3 cells). Job detail: `report_render.job_title_lines`; the title continues after the moved parts.
- `cut_name` makes the middle cut (last 3 cells kept). `status_words(st, j, short)` holds C2's table.
- Banners: `blocked_forms` counts sections only where the count is shorter (my addition; I asked ux-designer to confirm on #76). `placed_banners(causes, width, height, around, where)` returns (above, in-body, limit). The agent view and the board use it. Hosts and job detail are snapshot-only (height None).
- `wrap_cells` breaks an over-wide word after its last `/` everywhere, not only in banners.
- The spec's widths are exact cell arithmetic. I got 5 test expectations wrong by 1-3 cells (`ux-designer-01 · j40` is 20 and fits at 20). Render through a scratch script printing `|line|` and cell counts before writing expected strings.
- Real check as a non-operator: `./fleet-deck snapshot agent ux-designer-01 --width N` and `snapshot job ux-designer-01 j273 --width N` from the worktree's fleet-deck/ dir.

- j372 (spec 16) on #76 7def2748: a cause is `Cause=(host|None, text)` from `cause_key()`; `hostexec: <prog> on <host>[ as <login>]: ` is stripped, the host kept as identity. `banner_lines/placed_banners(named=)` take the hosts the title names (board/Hosts none, agent view {a.host}, job detail only while `@ host` is on line 1). `SECTION_WORDS`/`BOARD_WORDS`/`section_words()` replace source ids in every why. Footer and compare share `failure_groups()`/`failure_text()`: one `?` line per (section, cause).
- Board after ux rulings R1.1-R1.4 (REPLY 01a252a4, spec on #77): banners only above the header (two/one/none by BODY_LEAST), `see top` only with a banner on screen, else SEE_AGENT; `pointer_lines` and `tail_lines` never cut; the pointer `?` line gives way last; the last-resort footer keeps each host whole or drops it (`footer_lines(room=)`). `placed_banners` now serves only the agent view. Open with ux: Q1 (5-line board drops the host pointer for a row), Q2 (fabric/accounts/disk words), Q3 (stale/plans host forms).
- Reviews r5-r7 posted/saved (r7 clean on 7def2748). A brief over ~30 KB went to the reviewer as the brief file's path plus the verbatim dispatch block; the report is pulled out of the agent's transcript jsonl by a script matching its `Judgement:` lines, not retyped.
- #76 waits for ux-designer-01's review of 15+16 on the head before arming (j371 blocked on REPLY 01a252ce).

**Why:** the next narrow-width change edits these steps, not a cut. **How to apply:** add a step to the screen's list; keep each width to one result. Related: [[j368-fleet-deck-ux-plan]]

### 2026-12-08 short board (Q1, F13, F14)
- Q1 landed as df66cacb; round 8 found F13/F14, fixed at 14996d50; rounds 9-10 clean; #76 MERGED 2026-12-08 at 3c583b17 (3 work, 11 fix). REPLY 01a2541c to ux-designer-01 asks whether section 10 should restore an earlier-dropped part when a later larger one frees room (40x7 second row, 12x12 tail).
- `failure_lines` now keeps the pointer and the `? also not read` tail whole past `limit`; a line of one cause never takes their place (F13). `pointing_only=True` returns only the pointing line.
- board_lines' short-pane steps are whole footer forms `(qs, host_count, notice, header)`, not limits. Past step 8 (no line points) `one_row` caps the body at 1 row and the spare line holds the header or stays blank (spec 10 step 8 as merged in #77 56659ba3).
- Live board at a height: there is no `snapshot --height`. Use a scratch script that patches `vr.board_lines` to pass H, then calls `fv.snapshot_lines(fv.import_fleet(fv.fabric_root(env)), "board", None, W)`.
- `fabric-pr post-review N < file` must be the bare command (no cd, no 2>&1), or the hook refuses it.
- Later build, not #76: #77's A1 age, K `? keys`, A2 where-piece, full eight steps, Hosts/job-detail banners in the body.

*References: j368-fleet-deck-ux-plan*

*Anchors: `fleet-deck/view_render.py::ordered_line_one`, `fleet-deck/view_render.py::placed_banners`, `fleet-deck/report_render.py::job_title_lines`*

*Observed 2026-12-07 (rust-ui-dev)*
