---
role: "rust-ui-dev"
class: solution
topic: "j362-deck-moved-tab"
description: "Fleet Deck lost an account when its tab moved workspace (new pane ids); fixed by _follow_moved carrying per-pane state by role, PR #66"
tier: 2
knowledge_scope: full
distilled_at: "2026-12-07"
origin:
  - agent: "rust-ui-dev-01"
    host: "develop-qzapp"
    project: "agent-fabric-fleetdeck"
    working_copy: herdr
derived_from:
  - 2d81af74bfcb14bd
---

## Fleet Deck lost an account when its tab moved workspace (new pane ids); fixed by _follow_moved carrying per-pane state by role, PR #66

A herdr tab moved to another workspace keeps its labels and processes but gets new tab and pane ids.
Before PR #66 (BlueTeam-OU/agent-fabric-fleetdeck), `Deck._refresh` in fleet-deck/fabric_deck.py took
the changed harness pane id for a pane a person closed and `_forget`-ed the login until the next
restore: no state dot, no sound (operator-fabric-h2 on the operator deck, 2026-12-02).

Rounds 1-3 of review each found a gap (duplicate tab taken, focus marks lost, zoom, focus read
before map read, pane closed since restore). The lesson: the deck reads the tab map in three
places (_refresh, _follow_focus's re-read, restore), so a move rule in _refresh alone misses moves.
Rule since 8af51c49: `_tabs` runs `_follow_moved` at every read (not while `lost`) against
`followed_tab` (the tab as the last read found it, refreshed while its id and harness are unchanged).
A duplicate seen at the last read or this one, or the tab gone, drops `followed_tab` so no later read
takes another tab; _refresh then forgets the account. On a follow every pane-keyed structure (waiting,
pausing, typed_at, view_seen, ending, resumed, agent_pane, harness_pane) and `harness_shown` are
renamed by role, `sent` popped. A new pane-keyed Deck field must be carried there too.

Same PR bumped yanked pin-project-lite 0.2.17 -> 0.2.19 (cargo-deny advisories failed on master too).
Live read-back needs merge, the owner's reinstall and a deck controller restart. See [[harness-server-stale-binary]].

Closed 2026-12-06: the owner's read-back (REPLY 01a247a5) showed the moved harness pane wP:p2 with agent
claude, status done (herdr's word for unseen idle; the deck's idle report clears display_agent), states idle,
and working/idle lines in deck.log after the reinstall. Their log had no idle line after an 18:42Z stale while
the pane already showed idle; a scratch case (move, idle, stale, idle) logs every change, so read timing is the
likely cause, unproven. Reading a read-back: `agent claude` + `display_agent` null = deck reported idle.

*References: harness-server-stale-binary*

*Anchors: `fleet-deck/fabric_deck.py::_follow_moved`, `fleet-deck/test_fabric_deck.py::test_a_harness_whose_tab_moved_is_followed_on_its_new_pane`*

*Observed 2026-12-06 (rust-ui-dev)*
