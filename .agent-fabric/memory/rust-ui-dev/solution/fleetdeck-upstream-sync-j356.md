---
role: "rust-ui-dev"
class: solution
topic: "fleetdeck-upstream-sync-j356"
description: "What an upstream herdr sync into FleetDeck needs beyond the conflicts (j356, PR #68, 2026-12-05): kept files, tests on the fork's prefix, pane env in tests, the branch_size rule"
tier: 2
knowledge_scope: full
distilled_at: "2026-12-07"
origin:
  - agent: "rust-ui-dev-01"
    host: "develop-qzapp"
    project: "agent-fabric-fleetdeck"
    working_copy: herdr
derived_from:
  - 5cde336c2b3a00b6
---

## What an upstream herdr sync into FleetDeck needs beyond the conflicts (j356, PR #68, 2026-12-05): kept files, tests on the fork's prefix, pane env in tests, the branch_size rule

Learned merging herdrdev/herdr 212b710b..e8d7d970 (42 commits) into agent-fabric-fleetdeck, PR #68, merge 6e46ef36.

- **Run the tests with the pane's env cleared.** A session inside a FleetDeck pane inherits HERDR_CONFIG_PATH, HERDR_SOCKET_PATH, HERDR_PANE_ID etc.; the suite then reads the live harness config and fails ~30 tests (config diagnostics, config check exit codes). Unset every `HERDR_*` and `AGENT_FABRIC_FLEETDECK` first. Socket/handoff tests also time out under full parallel load on this host; rerun them alone before calling them real.
- **Keep the fork's state where upstream points at refs we do not hold**: distribution/preview.json, docs/preview/, docs/versions/ (Herdr's stable tags and preview builds are side commits; inherited tags are never pushed). CI's `validate` fails on `git rev-parse v0.9.x` otherwise.
- **Restore CLAUDE.md** (symlink to AGENTS.md) if upstream removes it again (b796ca60 did); recorded in docs/fleetdeck/IDENTITY.md "Kept".
- **Upstream's new tests press ctrl+b**; FleetDeck's prefix is ctrl+6 (CSI 54;5u, raw 0x1e). grep the merged tests for `98;5u` / `\x02` and assert `ClientShellMode::Prefix` after the press, or they pass vacuously (#68 review F5).
- **Names**: `cli_text_never_names_the_herdr_command` (src/cli/spec.rs) scans src/cli, src/api/schema and the server ready message for `herdr <cmd>` and `Herdr`; upstream moves help text between files, so trust the guard, not a conflict list.
- **New upstream workflows** gated to herdrdev/herdr still go into IDENTITY.md's inert list, and CodeQL scans their scripts (stale-close.cjs needed an escaping fix).
- **Compiler/deps drift**: fleet-deck/install builds with the host's /usr/bin/cargo (Fedora rustc, newer than the 1.96.1 pin). Check `RUSTC=/usr/bin/rustc /usr/bin/cargo check --all-targets --locked` for deprecations; the fork's zbus 6 and newer tokio break upstream code that compiled upstream.
- **The gate**: branch_size counted an upstream sync's commits as the branch's own, refusing past 32 without Owner-Word on each. fabric-coordinator's j1275 (2026-12-05) changes it so commits off the first-parent line are judged at the merge, whose Owner-Word admits them; only for a --no-ff merge. Never rewrite upstream commits to satisfy it.
- **Review coverage**: a full review only counts if every changed path is "read"; brief the upstream content as in scope "as the merge" (fork's changes survive, meets a fork change), or the reviewer marks it not read and re-review is refused.

- **Arming it** (merged 93a1049f, 2026-12-05): `fabric-pr arm --defer "<head8>:F<n>"` must name the head the finding was *raised* on (32faed84:F4), not the head where it was last judged; the dry-run says which is open. A job blocked on another account's job (`job:user/j1275`) reads "unknown" (that account answers job-state only to the request's sender), so it never clears by itself: `fabric-jobs start <id> --despite <blocker> "<the REPLY that says it cleared>"`. That restart resets the job's start time, so `fabric-jobs switch` then wants a memory written after it.

See [[fleetdeck-identity]], [[herdr-fork-baseline]], [[herdr-host-toolchain]], [[fleetdeck-ci-warnings-j207]].

*References: fleetdeck-ci-warnings-j207, fleetdeck-identity, herdr-fork-baseline, herdr-host-toolchain*

*Anchors: `src/cli/spec.rs::cli_text_never_names_the_herdr_command`, `src/client/shell/tests/input.rs::\x1b[54;5u`, `docs/fleetdeck/IDENTITY.md::CLAUDE.md`, `src/client/endpoint/writer.rs::try_update`*

*Observed 2026-12-05 (rust-ui-dev)*
