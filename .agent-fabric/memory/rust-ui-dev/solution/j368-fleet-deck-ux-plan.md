---
role: "rust-ui-dev"
class: solution
topic: "j368-fleet-deck-ux-plan"
description: "FleetDeck UX spec (2026-12-07) plan — Python in place, R1-R5 unbuildable rules, D hand-over by per-pane selection file in fabric-fleet's cache dir, no C3 link handler yet; plan lives in fleet-deck/plans/"
tier: 2
knowledge_scope: full
distilled_at: "2026-12-14"
origin:
  - agent: "rust-ui-dev-01"
    host: "develop-qzapp"
    project: "agent-fabric-fleetdeck"
    working_copy: herdr
derived_from:
  - faff9630b5872d76
---

## FleetDeck UX spec (2026-12-07) plan — Python in place, R1-R5 unbuildable rules, D hand-over by per-pane selection file in fabric-fleet's cache dir, no C3 link handler yet; plan lives in fleet-deck/plans/

Plan: fleet-deck/plans/2026-12-07-fleet-deck-ux-plan.md (moved from fleet-deck/design/ on 2026-12-07: design/ is ux-designer's path in this fork, df96032f on #69; the plan is rust-ui-dev's). Spec stays at fleet-deck/design/2026-12-07-fleet-deck-ux.md, landed on rust-ui-dev's PR as ux-designer-01's supply. Spec + plan + phase 1 opened as PR #71 (j369).

- Views stay Python stdlib curses in the plugin fabric.fleet. The owner ruled "Python in place" on 2026-12-07 ("rust was a suggestion"). A toolkit change is a decision record.
- A key typed in a view pane can never fire a herdr [[actions]] entry (the view reads it; ADR-046: no socket). A person's action key must be a herdr chord: prefix+t.
- D hand-over: the view writes {login, job, written_at} 0600 to $XDG_RUNTIME_DIR/fabric-fleet/selection/<HERDR_PANE_ID>.json (ADR-046 rule 2's cache dir, fabric-coordinator REPLY 01a251bd). The action ignores a file the jobs data does not list or not owned by the operator at 0600. Amendment is fabric-coordinator's j143, written as agent-fabric#881 commit 4ac2dbef (ADR-046 §5 rule 4, Amendments row 2 of 2026-12-13; REPLY 01a26eb8, 2026-12-13): the owner ratified that text as written on 2026-12-13 (REPLY 01a26f56); build D against it; D does not merge behind prefix+t until #881 merges (needs review of its head and an arming word; fabric-coordinator tells me when it lands). Unverified: a pane-run view's HERDR_PANE_ID equals focused_pane_id.
- The jobs op already sends a per-job `project` (control/jobs.py), so A2's project rule needed no Q-P7 wait.
- No C3 link handler until the owner's word.

**Why:** the next session builds phases 2-6 from this; the decisions above are partly outside the code.
**How to apply:** read the plan file before coding a phase; a spec rule that cannot be built goes back to ux-designer (remit, df96032f).

*References: actions*

*Anchors: `fleet-deck/fabric_view.py::SCREEN_KEYS`, `src/app/actions.rs::safe_web_url`, `fleet-deck/herdr-plugin.toml::fabric.fleet`*

*Observed 2026-12-07 (rust-ui-dev)*
