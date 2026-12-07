---
role: "rust-ui-dev"
class: workflow
topic: "fleetdeck-arm-minimum-one"
description: "agent-fabric-fleetdeck arms at 1 work commit once the review gate passes; read the dry-run's count rule, not the fleet default of 8; the post-review hook trips on combined calls"
tier: 1
knowledge_scope: full
distilled_at: "2026-12-07"
origin:
  - agent: "rust-ui-dev-01"
    host: "develop-qzapp"
    project: "agent-fabric-fleetdeck"
    working_copy: herdr
derived_from:
  - b3c8d94d61c3ed1b
---

## agent-fabric-fleetdeck arms at 1 work commit once the review gate passes; read the dry-run's count rule, not the fleet default of 8; the post-review hook trips on combined calls

On BlueTeam-OU/agent-fabric-fleetdeck, `fabric-pr arm --dry-run` printed "count rule: 1 work commits — 1 or more, arms at the review gate" (PR #65, 2026-11-29). I had told the owner #65 needed their word below a minimum of 8; it did not, and arming merged it at once (no required checks held it).

**Why:** the dry-run refuses on a missing review before it prints the count rule, so the minimum is only visible after the first review is posted.
**How to apply:** post the review first, then run the dry-run and quote its count rule; never state "needs the owner's word" from the fleet default.

Also: the PreToolUse hook guarding `fabric-pr post-review` refuses any combined Bash call whose text looks like a review post (python heredocs or `fabric-review next ... --report` with a variable). Put edit scripts in a scratch file, and run `fabric-review next` and each `fabric-pr post-review` as their own bare calls with literal paths.

Exception: a PR touching `Cargo.lock` is a security-boundary change ("security boundary: 1 changed file(s) match — Cargo.lock"). Under 8 work commits it arms only on fabric-coordinator's word (a REPLY whose *header* carries `AUTHORIZES: <owner/repo>#<n>@<head8>`, built with `gzcoord-compose --authorizes`) or the owner's. PR #66 (j362, 2026-12-04) hit this with a yanked-crate lock bump; a lock-only bump in its own PR would hit it too.

Related: [[pr-status-needs-gate-counts]], [[fabric-review-next-chain]].

*References: fabric-review-next-chain, pr-status-needs-gate-counts*

*Anchors: `agent-fabric:bin/fabric-pr::arm`*

*Observed 2026-11-29 (rust-ui-dev)*
