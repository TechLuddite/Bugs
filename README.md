<h1 align="center">Bugs</h1>

<p align="center">
  A movable Omarchy overlay for messages, questions and progress between you
  and your AI coding agents.
</p>

<p align="center">
  <img alt="Version 0.1.0" src="https://img.shields.io/badge/version-0.1.0-blue">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="Omarchy plugin" src="https://img.shields.io/badge/Omarchy-plugin-7aa2f7">
  <img alt="Hyprland on Wayland" src="https://img.shields.io/badge/Hyprland-Wayland-58e1ff">
  <img alt="QML" src="https://img.shields.io/badge/QML-Qt%206-41cd52?logo=qt&logoColor=white">
  <img alt="Python 3" src="https://img.shields.io/badge/Python-3-3776ab?logo=python&logoColor=white">
  <img alt="Agents: Antigravity, Claude Code and Codex" src="https://img.shields.io/badge/agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex-d97a4a">
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#what-works">Features</a> ·
  <a href="#connections">Connections</a> ·
  <a href="#claude-code">Claude Code</a> ·
  <a href="#checks">Checks</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

![The Bugs overlay expanded over an Omarchy desktop, showing three topic cards from a connected agent](docs/media/feed.webp)

Bugs carries messages, questions and progress between a person and an AI agent
working with them. The agent keeps its own reasoning, project policy, tool
execution and authorization. Bugs owns the communication: what the person
sees, what they send back, and whether the agent has received it.

Version 0.1.0 is the first release. See [the changelog](CHANGELOG.md) for the
tested environment and known limits.

| A question with reply choices | The message composer |
| --- | --- |
| ![The overlay in its attention state with three reply buttons](docs/media/question.webp) | ![The composer with a destination picker, message kinds and submit buttons](docs/media/composer.webp) |

| Collapsed to the moth bubble | Catppuccin Latte | Everforest |
| --- | --- | --- |
| ![The collapsed bubble in the corner of the desktop](docs/media/bubble.webp) | ![The overlay in the Catppuccin Latte theme](docs/media/feed-catppuccin-latte.webp) | ![The overlay in the Everforest theme](docs/media/feed-everforest.webp) |

The screenshots are from an AYN Odin 2 Portal running Omarchy with a glassy
bar, with demonstration messages. Colors follow the active Omarchy theme.

## Where it comes from

Bugs was built and used as the status overlay and desktop relay of the Omarchy
port to the AYN Odin 2 Portal from October 2026. It was extracted into this
repository on 2026-11-04. [CREDITS.md](CREDITS.md) lists the projects it builds
on.

## What works

These features run on an Odin 2 Portal with Codex and Claude Code sessions on
a desktop, and pass the fixtures listed under Checks.

- A status bubble that expands into the agent's progress and instructions, with
  ready, working, attention and pause states shown by text as well as color.
- A composer for typed or dictated replies, with drafts that survive
  interruption and an explicit screenshot attachment.
- Questions with up to eight reply choices and matching question identifiers.
- A private report queue the agent reads (`bugs-inbox`), with receipts that
  separate "saved" from "received by the agent".
- A relay to one Codex conversation over SSH, with delivery receipts, compact
  replies, freshness and heartbeat tracking, and replies grouped by the
  originating request through Codex `turnId`.
- An explicit, verified attachment of the relay to the current conversation,
  so transport health is never mistaken for attachment to the active work.
- Position and view state that survive reopening, and a launcher to reopen
  the overlay.

## v0.1 scope

Decided on 2026-11-10 ([decisions](docs/decisions.md)):

- Claude Code and Codex adapters on one tool-neutral message store and CLI.
- Several simultaneous connections, each named and colored, with the reply
  destination chosen and shown in the composer.
- A static moth icon that the person drags into place.
- MIT license.

Open work is in [the status](docs/handoff.md).

## Connections

The overlay's machine lists its connections in `~/.config/bugs/connections.json`
(up to eight). Without the file there is one connection, `default`.

```json
{"version": 1, "connections": [
  {"id": "agy", "name": "Desktop Antigravity", "color": "#58a6ff", "agent": "antigravity"},
  {"id": "claude", "name": "Desktop Claude", "color": "#d97a4a", "agent": "claude-code"},
  {"id": "default", "name": "Desktop Codex", "color": "#4a90d9", "agent": "codex"}]}
```

`agent` is `antigravity`, `claude-code`, `codex` or `other`. Reports share one store and each
records its connection. Every connection has its own conversation feed,
acknowledgments, topic answers, status file and answer file. The id `default`
keeps the original single-connection paths, so an existing installation needs
no migration. Agents pick their connection with `--connection` or
`$BUGS_CONNECTION` on `bugs-status` and `bugs-inbox`, and the Codex relay
with `"connection"` in its configuration.

With more than one connection the overlay shows a selector with each name, and
the composer shows its destination ("Message Portal Claude") with a picker. The
selection is remembered. A question or pause waiting on a connection that is not
on screen marks the collapsed bubble with `?` and adds `?` to that connection's
name. The configured color is kept in the file but not drawn, at the operator's
request on 2026-11-10.

### Topics

The overlay feed groups messages and replies into topic cards. By default each
message keeps its own subject and general replies go to "Desktop progress".
Optional rules in `~/.config/bugs/topics.json`, on the machine that runs the
Codex relay or the Claude Code hooks, group related messages by regular
expression. A `strong` topic wins over other matches, and a `weak` one applies
only when nothing else matches. An invalid file is ignored with one line on
stderr, and the file is reread when it changes. See
[packaging/topics.example.json](packaging/topics.example.json).

## Appearance

The overlay takes its colors from the active Omarchy theme and tints its
surface with the current state. With a glassy Omarchy bar
(`"background": "glassy"` under `bar` in `~/.config/omarchy/shell.json`) the
overlay draws its surfaces see-through.
Hyprland blurs what is behind them once this rule is in the user's Hyprland
configuration:

```lua
hl.layer_rule({ match = { namespace = "^bugs-agent-dashboard$" }, blur = true, ignore_alpha = 0.3 })
```

Without the rule the overlay is see-through but not blurred.

## Claude Code

`src/bridge/bugs_claude_hook.py` connects a Claude Code session through command
hooks. [packaging/claude-code/settings.example.json](packaging/claude-code/settings.example.json)
is the hook block for `~/.claude/settings.json` or a project's
`.claude/settings.json`. Add `--host <ssh alias>` when the overlay runs on
another machine.

| Hook | What it does |
| --- | --- |
| `SessionStart` | Starts the delivery window on first use, so older messages are not replayed, and adds waiting messages as context |
| `UserPromptSubmit` | Adds waiting messages as context and marks the connection working |
| `Stop` | A waiting message keeps the turn going. Otherwise the last reply goes to the overlay feed and the connection shows idle |
| `Stop`, `asyncRewake` | A background watcher checks the inbox every 5 s, keeps the overlay's heartbeat fresh, and exits 2 with the message text when one arrives, which wakes an idle session. A newer watcher replaces an older one. It stops after 3300 s, inside the 3600 s hook timeout, and the next turn starts another |

Each message and question answer is recorded as delivered under a lock before
it is handed to Claude, so a message reaches the session once even when the
watcher and the turn-end hook race.

The hooks also record the Claude Code process that ran them. The
`bugs-claude-presence` user service, installed by `install.py agent`, keeps the
heartbeat of each connection whose Claude Code process is still running, and
stops when that process exits, so an open session stays connected while it
works and after its watcher expires. It never claims or delivers a message.
Each published conversation says whether a message is taken now (a running
turn or a waiting watcher) or waits for the next prompt, and the overlay shows
"connected · idle, delivers on next prompt" for the second case.

The agent posts progress and questions with
`bugs-status --connection <id>`. The record is
`~/.local/state/bugs-claude/<connection>.json`. A hook failure prints one line
on stderr and exits 0, so it never stops the session.

## Antigravity (`agy`)

`src/bridge/bugs_agy_hook.py` connects Antigravity CLI sessions through
lifecycle hooks (`~/.gemini/config/hooks.json`, example in
[packaging/antigravity/hooks.example.json](packaging/antigravity/hooks.example.json)),
explicit session attachment (`--event attach`), and the `bugs-agy-presence`
service:

| Event | What it does |
| --- | --- |
| `SessionStart` | Starts the delivery window on first use, records the `agy` process and transcript path, and injects waiting messages via `injectSteps` |
| `PreInvocation` | Marks the connection working and injects waiting messages or answers before the next model call |
| `Stop` | Keeps the turn going (`decision: "continue"`) when a message is waiting; otherwise posts the latest visible `PLANNER_RESPONSE` reply from `transcript.jsonl` and marks the connection idle |
| `presence` | `bugs-agy-presence.service` keeps the heartbeat fresh while the recorded `agy` process is alive and tails new visible replies from `transcript.jsonl` without claiming messages |

Only visible `PLANNER_RESPONSE` content reaches the overlay; thinking blocks,
tool calls and tool outputs are omitted. Run `./install.py agent --host <alias>
--connection agy --agy-hooks ~/.gemini/config/hooks.json` to install hooks and
the presence service. To attach an already-running session immediately, run
`bugs_agy_hook.py --event attach --host <alias> --connection agy`.

## Install

The repository root is an Omarchy plugin (`manifest.json`, entry point
`src/ui/Service.qml`). On the machine that shows the overlay:

```sh
omarchy plugin add https://github.com/TechLuddite/Bugs.git --yes
~/.config/omarchy/plugins/io.github.techluddite.bugs/install.py overlay
```

`overlay` links the helpers into `~/.local/bin`, installs `bugs-overlay.service`,
the Bugs launcher and the moth icon, enables the plugin and starts the service.
On each machine where an agent runs, from any checkout:

```sh
./install.py agent --host <overlay ssh alias> --connection <id> --claude-settings <settings.json>
```

`agent` links `bugs-status`, `bugs-inbox` and the relay, installs
`bugs-relay.service` (started once `~/.config/bugs-relay.json` exists) and
merges the Claude Code hooks into the settings file, replacing earlier Bugs
hooks and keeping everything else. Without `--claude-settings` it prints them.

| Command | Effect |
| --- | --- |
| `install.py update` | `omarchy plugin update`, then loads the new overlay. Prints the commit to return to |
| `install.py recover` | Returns the checkout to the commit before the last update and loads it. Run again to undo |
| `install.py disable` / `enable` | Stops or starts the overlay service and the plugin. Data is kept |
| `install.py status` | Checkout, recorded versions, links and services |

The shell keeps compiled QML per file path for its whole run. `Service.qml` is
therefore a small loader that stays the same: `install.py` copies each
version's overlay QML to `build/ui-<commit>/` and names it in
`build/current.json`, and the loader follows that file. A change to
`Service.qml` itself needs a shell restart. Files in the way of a link are moved
to `~/.local/state/bugs-install/backup/`. Messages, answers and connections are
never removed.

## Layout

| Path | Contents |
| --- | --- |
| `manifest.json`, `install.py` | The Omarchy plugin manifest and the installer |
| `src/ui/` | The overlay: stable loader `Service.qml`, `Bugs.qml`, dashboard, composer, label and the moth (`moth.svg`, `Moth.qml`) |
| `src/bridge/` | The Codex relay, the Claude Code hook adapter and the verified-attachment helper |
| `src/bugs-status`, `src/bugs-inbox` | Agent-side commands: post status or a question, read replies and reports |
| `src/bugs-report`, `src/bugs-ui-state`, `src/bugs-overlay` | Overlay-side helpers for reports, view state and startup |
| `src/bugs_connections.py` | Connection configuration and per-connection storage names |
| `packaging/` | Service candidates, an example relay configuration and example Claude Code hooks |
| `tests/` | Pure fixtures, an isolated Dashboard/Report QML fixture and a plugin lifecycle check |
| `examples/` | Example agent contexts for project development and desktop testing |
| `docs/` | Design, decisions, architecture, lifecycle, testing, release and status |

## Checks

```sh
PYTHONPATH=src/bridge python3 -m unittest tests/test_status.py tests/test_reports.py tests/test_bridge.py tests/test_attachment.py tests/test_connections.py tests/test_claude_hook.py tests/test_agy_hook.py tests/test_install.py
```

75 pure fixtures pass as of 2026-11-23. The QML fixture runs the real overlay on
a private headless sway with a fake home, runtime and helper:

```sh
TMPDIR=<short directory> python3 tests/check_dashboard.py --compositor <sway> --compositor-library-path <its lib dir>
```

Keep `TMPDIR` short, or Quickshell's IPC socket path exceeds the Unix limit.
On 2026-11-10 it passed twice with sway 1.12 and wlroots 0.20 extracted from
signature-verified packages into a scratch directory, without installing them.

The lifecycle check runs the real Omarchy shell (`/usr/share/omarchy/shell`) on
the same private compositor with a temporary home and a logging `systemctl`
stub, adds Bugs from a temporary bare clone with `omarchy-plugin-add`, and runs
`overlay`, `update` (to a commit whose code reports a marker), `recover`,
`disable` and `enable`:

```sh
TMPDIR=<short directory> python3 tests/check_lifecycle.py --compositor <sway> --compositor-library-path <its lib dir>
```

It passed on 2026-11-10. The shell it starts also tries to register a polkit
agent on the system bus, which fails while the session's own agent runs.

## License

MIT, see [LICENSE](LICENSE). [CREDITS.md](CREDITS.md) records the sources.
