---
role: "rust-ui-dev"
class: solution
topic: "fleetdeck-accounts-from-placement"
description: "since #65 (j351, 2026-11-29) the deck's accounts are the hosts registry's placement, not moveto --list; how remote tabs, host naming and records work"
tier: 2
knowledge_scope: full
distilled_at: "2026-12-07"
origin:
  - agent: "rust-ui-dev-01"
    host: "develop-qzapp"
    project: "agent-fabric-fleetdeck"
    working_copy: herdr
derived_from:
  - 2bcbe3df62ab269e
---

## since #65 (j351, 2026-11-29) the deck's accounts are the hosts registry's placement, not moveto --list; how remote tabs, host naming and records work

BlueTeam-OU/agent-fabric-fleetdeck#65 (merged 7c7160f3, 2026-11-29) made fleet-deck/fabric_deck.py `AccountSource` the deck's account list: every login in `runtime/hosts/registry.json` `placement` of the catalogue's agent-fabric checkout (`registry_path`, `--registry`), minus the deck's login, `--exclude`, `kinds` human. moveto --list only supplies roles and entry for this host; a listed login placed nowhere gets no tab (logged once).

- Another host's account: tab in a workspace named after the host; agent screen only (`view_only`, never in `harness_pane`, so focus never pauses it) until `moveto <login> --print` prints `via: ssh` (`moveto_enters`, latched in `entered`), then closed and made whole. Remote entry itself is fabric-coordinator's (moveto.py getent check, ADR-048 provisioning on fabric-h2), agreed in REPLY 01a22749.
- "This host" = fabric-whoami's name if the registry's `hosts` keys or placement hosts know it (`local_name`); else logged once and moveto's accounts are local.
- State records: `takes_record` — this host's only for this host's accounts; another host's account only from its placed host.
- fleet_deck.py boot (`DeckFleet`, `boot_placement(catalog)`) reads the same list, this host only; tests stub `fleet_deck.boot_placement` in FleetDeckTest.setUp.
- A host with no agent-fabric checkout now gets no tabs.

Related: [[fleetdeck-focus-code-map]], [[rationale-carried-2026-10-10]].

*References: fleetdeck-focus-code-map, rationale-carried-2026-10-10*

*Anchors: `fleet-deck/fabric_deck.py::class AccountSource`, `fleet-deck/fabric_deck.py::def takes_record`, `fleet-deck/fabric_deck.py::def moveto_enters`, `fleet-deck/fleet_deck.py::def boot_placement`*

*Observed 2026-11-29 (rust-ui-dev)*
