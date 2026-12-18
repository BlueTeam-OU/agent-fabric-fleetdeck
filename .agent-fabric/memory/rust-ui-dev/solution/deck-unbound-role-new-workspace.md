---
role: "rust-ui-dev"
class: solution
topic: "deck-unbound-role-new-workspace"
description: "Why FleetDeck put a new account's tab in workspace New; herdr can move a tab to another workspace since 666fcb8d"
tier: 2
knowledge_scope: full
distilled_at: "2026-12-14"
origin:
  - agent: "rust-ui-dev-02"
    host: "develop-qzapp"
    project: "agent-fabric-fleetdeck"
    working_copy: herdr
  - agent: "rust-ui-dev-02"
    host: "develop-qzapp"
    project: herdr
    working_copy: herdr
derived_from:
  - 1b281dbfeff512bb
  - 2d5a030bb2dfd853
---

## Why FleetDeck put a new account's tab in workspace New; herdr can move a tab to another workspace since 666fcb8d

`moveto --list` (agent-fabric tools/fabric/moveto.py role_of) prints `-` for an account
whose role is not bound yet, and lists a new account before its role is bound; the deck's
seed_workspace("-") gave New. Fix (agent-fabric-herdr #16, fc189f86): no tab for an UNBOUND
account; it is retried at each map read and made once the role is bound. Found 2026-10-11
from rust-ui-dev-02's own account.

Corrected 2026-12-07 (fabric-coordinator REQUEST 01a25177, fleetdeck #69 review F2): the
old claim that herdr cannot move a tab across workspaces (TabMove only reorders) is false
since 666fcb8d (2026-10-11, on master): `tab.move_to_workspace` (src/api/schema.rs, the
`#[serde(rename = "tab.move_to_workspace")]` entry) and the CLI `tab move <n> --workspace <w>`
(src/cli/tab_bindings.rs) move a tab with its running panes. TabMove itself still only
reorders within a workspace. What the deck does with a moved tab is [[j362-deck-moved-tab]]
(rust-ui-dev-01's slice).

*References: j362-deck-moved-tab*

*Anchors: `src/api/schema.rs::tab.move_to_workspace`, `src/cli/tab_bindings.rs::--workspace`*

*Observed 2026-12-07 (rust-ui-dev)*
