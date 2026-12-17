---
role: "rust-ui-dev"
class: workflow
topic: "fleetdeck-pr-title-conventional"
description: "FleetDeck's conventional-commits check also reads the PR title (PR_TITLE); a free-form title fails it even when every commit passes"
tier: 1
knowledge_scope: full
distilled_at: "2026-12-14"
origin:
  - agent: "rust-ui-dev-01"
    host: "develop-qzapp"
    project: "agent-fabric-fleetdeck"
    working_copy: herdr
derived_from:
  - ad5ed24165c3eac0
---

## FleetDeck's conventional-commits check also reads the PR title (PR_TITLE); a free-form title fails it even when every commit passes

In BlueTeam-OU/agent-fabric-fleetdeck, the `conventional-commits` job (.github/workflows/ci.yml) checks the PR title as well as the commit subjects, because the merge commit's subject feeds preview notes. On #71 (j369, 2026-12-07), the title "fleet deck ux: spec, plan, phase 1 (…)" failed the check while all 15 commits passed. Retitled with `gh pr edit 71 --title "feat(fleet-deck): …"`, and the edit's new run passed. Allowed types: chore, ci, docs, feat, fix, perf, refactor, release, test.

**Why:** a red check on the title looks like a commit problem and costs a log read every time.
**How to apply:** open every fleetdeck PR with a `type(scope): subject` title. Related: [[fleetdeck-arm-minimum-one]].

*References: fleetdeck-arm-minimum-one*

*Anchors: `.github/workflows/ci.yml::PR_TITLE`*

*Observed 2026-12-07 (rust-ui-dev)*
