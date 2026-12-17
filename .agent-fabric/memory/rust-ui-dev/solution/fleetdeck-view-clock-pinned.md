---
role: "rust-ui-dev"
class: solution
topic: "fleetdeck-view-clock-pinned"
description: "fleet-deck view ages read one clock, fabric_view.utc_now(); tests pin it — never assert an age (\"59 d ago\") against the real clock"
tier: 2
knowledge_scope: full
distilled_at: "2026-12-14"
origin:
  - agent: "rust-ui-dev-01"
    host: "develop-qzapp"
    project: "agent-fabric-fleetdeck"
    working_copy: herdr
derived_from:
  - 4e8236671bc96c22
---

## fleet-deck view ages read one clock, fabric_view.utc_now(); tests pin it — never assert an age ("59 d ago") against the real clock

fleet-deck's fabric_view reads the wall clock only through `utc_now()` (PR #79, merged b0be4d36, j396, 2026-12-14). test_snapshot pins it in setUpModule to NOW = 2026-12-07T12:00Z (fixtures are dated 2026-10), and `OneClock` holds the rule: screen tests record each reader of utc_now, attention is derived at NOW, and an AST lint fails on time.time/datetime.now-style calls outside utc_now.

**Why:** test_c6 (j371, #76) asserted "59 d ago" against the real clock; a week later it was red on master and every PR, which surfaced only on #79's fedora-42 check. The review chain then took four rounds over P3s about how much the tests and comments claimed. Write a test's comment to say only what the test catches.

**How to apply:** a new view age goes through `fv.utc_now()`. A test asserting an age lives in a module that pins it, or pins it itself and restores the saved binding. A fixture-dated literal age against the real clock is a time bomb.

Also seen on #79: `check (debian-12)` failed once on `federated_client_starts_without_local_and_survives_its_restart` (tests/client_mode.rs:1111) and passed on rerun of the failed job. Upstream had already tried to deflake it (9ee03e36), so it is a known flake. Rerun once; if it fails twice, treat it as real.

Related: [[fleetdeck-arm-minimum-one]], [[fleetdeck-narrow-title-engine]].

*References: fleetdeck-arm-minimum-one, fleetdeck-narrow-title-engine*

*Anchors: `fleet-deck/fabric_view.py::def utc_now`, `fleet-deck/test_snapshot.py::class OneClock`*

*Observed 2026-12-14 (rust-ui-dev)*
