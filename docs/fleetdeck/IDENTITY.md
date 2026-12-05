# FleetDeck's identity

What FleetDeck renamed when it stopped being "a herdr fork", what it kept
from Herdr on purpose, and how an existing installation moves over. The
versioning policy and the fork's provenance are in
[UPSTREAM.md](UPSTREAM.md).

## What is FleetDeck's

| | Herdr (and this fork before 0.10.0) | FleetDeck |
|---|---|---|
| Product | Herdr | Agent Fabric FleetDeck |
| Package, executable | `herdr` | `agent-fabric-fleetdeck` |
| Version | 0.9.3 (inherited) | 0.10.0, its own line |
| Config, sessions, sockets, logs (`$XDG_CONFIG_HOME` or `~/.config`, `$XDG_STATE_HOME`) | `herdr/`, `herdr-dev/` | `agent-fabric-fleetdeck/`, `agent-fabric-fleetdeck-dev/` |
| Default worktree directory | `~/.herdr/worktrees` | `~/.agent-fabric-fleetdeck/worktrees` |
| Update manifests | `herdr.dev/latest.json`, `/preview.json` | `distribution/latest.json`, `distribution/preview.json` on this repository's `master`, read through `raw.githubusercontent.com` |
| Agent-detection catalog | `herdr.dev/agent-detection/` | `distribution/agent-detection/` on this repository's `master` |
| Platforms released | Linux, macOS, Windows | Linux only: Debian and Fedora (the owner, 2026-10-11) |
| Release assets | `herdr-<os>-<arch>`, `herdr-windows-x86_64.zip` (holding `herdr.exe`) | `agent-fabric-fleetdeck-linux-x86_64`, `agent-fabric-fleetdeck-linux-aarch64` |
| Release tags | Herdr's `v*`, `preview-*` (kept, never released here) | `v<version>` and `preview-<date>-<sha>` whose source is the `agent-fabric-fleetdeck` package |
| Installer variables | `HERDR_INSTALL_DIR`, `HERDR_HOME`, `HERDR_CHANNEL`, `HERDR_MANIFEST_URL`, `HERDR_EXPECTED_BUILD_ID`, `HERDR_INSTALLER_URL` (install.cmd) | `AGENT_FABRIC_FLEETDECK_INSTALL_DIR` (`install.sh`) |
| Remote (`--remote`) binary | `herdr`, installed to `~/.local/bin/herdr` | `agent-fabric-fleetdeck`, installed to `~/.local/bin/agent-fabric-fleetdeck` |
| Nix flake output | `herdr` | `agent-fabric-fleetdeck` |
| Log target (`HERDR_LOG` filter) | `herdr=debug` | `agent_fabric_fleetdeck=debug` (the crate's name; the default is `=info`) |

Herdr's macOS and Windows code is kept, compile-gated, so upstream
imports stay small; it is renamed the same way (the Windows install
directory is `%LOCALAPPDATA%\Programs\FleetDeck`, the notification
identity `AgentFabric.FleetDeck`, and the Windows installers
`install.ps1` and `install.cmd` read `AGENT_FABRIC_FLEETDECK_HOME`,
`…_CHANNEL`, `…_MANIFEST_URL`, `…_EXPECTED_BUILD_ID` and
`…_INSTALLER_URL`). No FleetDeck build for either is published, and no
FleetDeck document links those installers. `install.sh` refuses macOS
before it downloads anything. `--remote` refuses a Windows host that has
no FleetDeck installed and no `HERDR_REMOTE_BINARY`, and a macOS host
likewise unless the client can copy itself there: a macOS build of the
host's architecture that Homebrew, mise or Nix did not install. Both
refusals come before it offers an install.

Help, usage lines, errors and notices name the command
`agent-fabric-fleetdeck` and the product FleetDeck. `--version` prints
`agent-fabric-fleetdeck <version>`. `--skill` prints Herdr's skill file
with every command spelled `agent-fabric-fleetdeck`.

## FleetDeck never talks to a Herdr installation

- **Separate directories.** FleetDeck reads no Herdr config, writes no
  Herdr session, and binds or connects to no Herdr socket by default. Both
  products can run side by side.
- **A Herdr pane's context is dropped.** Every process a FleetDeck server
  starts (pane, popup, plugin) carries `AGENT_FABRIC_FLEETDECK=1` next to
  the inherited `HERDR_ENV=1`. If FleetDeck starts with `HERDR_ENV=1` but
  without that marker, it is inside a pane that Herdr, or this fork before
  0.10.0, started. It then removes every `HERDR_*` variable before doing
  anything (`src/identity.rs`, `drop_foreign_pane_context`). So it does not
  attach to that server, report into its panes, or load the config file it
  names. Outside any pane, a `HERDR_*` variable you set yourself, such as
  `HERDR_SOCKET_PATH`, still applies. The fleet deck follows the same rule
  (`fleet-deck/fabric_deck.py`, `fleetdeck_env`).
- **No Herdr binaries.** The updater, the installers and `--remote` fetch
  only FleetDeck's manifests and assets. The release tooling refuses to
  publish Herdr's source (UPSTREAM.md, "What keeps Herdr's tags out").
- **No `herdr` alias.** FleetDeck installs no `herdr` command. On a host
  that also has Herdr, an alias would hide one product behind the other's
  name.
- **One exception, asked for by name.** `fleet-deck/install --from-herdr`
  hands the panes of a running server of *this fork's* pre-rename `herdr`
  build to FleetDeck ("Moving an existing installation"). It first checks
  that `herdr` is the fork's build, without contacting any server: the
  fork's default config template carries `socket_access`, and upstream
  Herdr's does not. An upstream Herdr is refused before anything is built.
  Without the flag, the installer only names a `herdr` it finds on PATH.

## Kept from Herdr on purpose

| Kept | Why |
|---|---|
| `HERDR_*` variables in panes, popups, plugins and hooks (`HERDR_ENV`, `HERDR_SOCKET_PATH`, `HERDR_PANE_ID`, `HERDR_BIN_PATH`, `HERDR_PLUGIN_*`, …) and the user-set overrides (`HERDR_CONFIG_PATH`, `HERDR_SESSION`, `HERDR_LOG`, …) | They are the interface that integration hooks, plugins and scripts written for Herdr read. FleetDeck tells its own panes apart with `AGENT_FABRIC_FLEETDECK`, and does not rename the 90-odd variables. |
| Plugin manifests `herdr-plugin.toml`, `min_herdr_version` | The plugin format. A plugin written for Herdr installs unchanged. `min_herdr_version` is compared with FleetDeck's version, so it is only a rough guide (known limit below). |
| Integration hook files (`herdr-agent-state.*`), `HERDR_INTEGRATION_VERSION`, report sources like `herdr:devin`, and what install writes into an agent's own config (Kimi's `# >>> herdr kimi integration` block, MastraCode's hook description) | The hook protocol. Each hook calls back through `HERDR_BIN_PATH` and `HERDR_SOCKET_PATH`, so it reaches the server that started the pane, whichever product that is. `agent-fabric-fleetdeck integration install <agent>` writes to the same file names Herdr uses. It is an explicit command, and it replaces a Herdr-installed hook with an equivalent one. |
| File names inside FleetDeck's own directories: `herdr.sock`, `herdr-client.sock`, `herdr-server.log`, `herdr-client.log` | They are already separated by the directory. Renaming them would break nothing and would gain nothing. |
| Config keys and values (`[ui.toast.herdr]`, right-click target `herdr`) | Config compatibility. A Herdr `config.toml` is valid FleetDeck config. |
| Build-time `HERDR_BUILD_CHANNEL`, `HERDR_BUILD_ID`, `HERDR_BUILD_COMMIT`; test and debug variables | Internal to the build and the tests. No person sets them. |
| `skills/herdr/SKILL.md`, `docs/next/`, `docs/preview/`, `docs/versions/`, `CHANGELOG.md`, `README.zh-CN.md`, `AGENTS.md`, `CONTRIBUTING.md` | Herdr's documentation and history. They describe Herdr, with its macOS and Windows installs, Homebrew and `herdr.dev` links, which is why the command is rewritten at print time and this file exists. Keeping them verbatim keeps upstream imports small. FleetDeck has no website and publishes none of them: its documentation is `README.md`, `docs/fleetdeck/`, `fleet-deck/README.md`, `--help` and `--skill`. |
| The Homebrew and mise detection in `src/update.rs` | It only matches a binary named `herdr` in a Homebrew Cellar or a mise install. FleetDeck has no formula or mise backend, so a FleetDeck binary never matches and the code is inert. No FleetDeck formula is implied. |
| `vendor/`, `crates/ghostty-vt`, copyright and licence notices | Third-party and upstream attribution. |
| `CLAUDE.md`, a symlink to `AGENTS.md`, which upstream removed in b796ca60 | Claude Code reads its project instructions from `CLAUDE.md`, not `AGENTS.md`, and the fleet's sessions run Claude Code; without it they would miss `AGENTS.md`, its endpoint contract and its fork section. Restored at each import that removes it. |
| `distribution/agent-guide.md` | Herdr's setup guide for agents, which Herdr publishes. It is no longer linked from FleetDeck's help. |
| `.github/workflows/pr-gate.yml`, `label-next-release-issues.yml`, `website-deploy.yml`, `stale-close.yml` (with `.github/scripts/stale-close.cjs`) | Herdr's contributor gate, issue bot, website deploy and stale-issue closer. They run only in `herdrdev/herdr` and are inert here; FleetDeck has none of the four. |

## Moving an existing installation

The fork ran as `herdr`, and it still does until FleetDeck is installed.
Nothing is moved until you ask.

**On the fleet's operator login, one command does the steps below.** Run
`<checkout>/fleet-deck/install --from-herdr` from an ordinary terminal
(`--dry-run` first). It builds and installs the binary, copies the herdr
config when FleetDeck has none, and links `fleet-deck`. Then, once it has
checked that `herdr` is this fork's build, it asks the running `herdr`
server, through `herdr`'s own CLI, to hand its panes to
`agent-fabric-fleetdeck` by live handoff, so no agent is stopped
(`fleet-deck/README.md`).

The agents keep running, but each one's integration hooks still report to
herdr's socket through `herdr` (a pane's environment is fixed when it
starts). Their state falls back to screen detection until each agent is
restarted under FleetDeck. Keep `herdr` installed until then.

By hand, as the login that runs it:

1. **Install `agent-fabric-fleetdeck`.** Before FleetDeck's first release,
   build it (`cargo build --release`) and put
   `target/release/agent-fabric-fleetdeck` on `PATH`. After the first
   release, the installer does it
   (`distribution/install.sh`).
2. **Carry the config over, if you want it:**

   ```sh
   mkdir -p ~/.config/agent-fabric-fleetdeck
   cp ~/.config/herdr/config.toml ~/.config/agent-fabric-fleetdeck/config.toml
   ```

   To keep worktrees where they were, add `directory = "~/.herdr/worktrees"`
   under `[worktrees]`.
3. **Link plugins again.** For example, for the fleet views:
   `agent-fabric-fleetdeck plugin link <checkout>/fleet-deck`.
4. **Start FleetDeck.** `fleet-deck` starts `agent-fabric-fleetdeck`'s
   server and rebuilds the agent tabs. A `herdr` server that is still
   running keeps its panes until you stop it with `herdr server stop`.
   The two do not see each other; only `--from-herdr` above moves panes
   from one to the other.
5. **Rename the variables in your own scripts.** Installer variables are
   `AGENT_FABRIC_FLEETDECK_*` (table above). A script that runs `herdr …`
   against the fork now runs `agent-fabric-fleetdeck …`.

By hand, sessions are not migrated. Copying `session.json` across is
possible while no server runs, but the fleet deck rebuilds its tabs anyway.
The installer's `--from-herdr` handoff is the one path that moves a running
session.

## Known limits

- **Plugin version gates** (`min_herdr_version`) compare against
  FleetDeck's version. A plugin that needs a Herdr feature FleetDeck has not
  imported can pass the gate.
- **macOS and Windows** are neither built nor tested by CI, which runs on
  Linux only. Nothing checks that the kept code still builds there; a
  build from source on either is untested.
- **Herdr's documentation** in `docs/` still says `herdr`, and teaches
  installs FleetDeck does not offer.

## Setup that is not in the repository

- **Rename the hosted repository** from `BlueTeam-OU/agent-fabric-herdr`
  to `BlueTeam-OU/agent-fabric-fleetdeck`. Until then:
  - the update checks and installers point at a repository name that does
    not exist yet, and fail (the updater logs it and carries on);
  - the release and preview workflows, which are guarded to the new name,
    do not run.

  After the rename, update each clone's remote with
  `git remote set-url origin git@github.com:BlueTeam-OU/agent-fabric-fleetdeck.git`.
- **Secrets**:
  - `FLEETDECK_PUBLISH_TOKEN` lets the preview workflow push
    `distribution/preview.json` and `docs/preview` to `master`.
  - `RELEASE_DEPLOY_KEY` is a deploy key with write access, which lets the
    release workflow push `distribution/latest.json`.
- **Repository settings**:
  - a tag ruleset that lets only admins create, move or delete `v*` and
    `preview-*` tags. It is also what stops Herdr's inherited v0.1.0–v0.8.2
    tags being re-created: those tags carry an ungated release workflow of
    their own (UPSTREAM.md). Set the ruleset before adding
    `RELEASE_DEPLOY_KEY`, or move the inherited tags to
    `refs/tags/upstream/*` on the hosted repository;
  - immutable releases (`scripts/release.py` refuses a preview release
    that is not immutable);
  - admin permission for whoever pushes a release tag.
- **Nothing is published yet.** No tag was pushed, no release created, and
  nothing deployed.
