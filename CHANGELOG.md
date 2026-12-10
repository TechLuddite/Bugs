# Changelog

## 0.1.0, unreleased

First release.

- Movable overlay with a status bubble, the moth icon, a corner status glyph
  and ready, working, attention and pause states shown by text as well as
  color.
- Composer for typed or dictated replies, with retained drafts and an explicit
  screenshot attachment.
- Questions with up to eight reply choices, matched by question identifier.
- Up to eight named connections, a connection selector, and the reply
  destination named in the composer.
- Claude Code adapter through command hooks, including an `asyncRewake` watcher
  for idle sessions.
- Codex relay to one conversation per connection over the Codex app-server
  control socket, with delivery receipts and replies grouped by turn.
- Antigravity (`agy`) harness adapter (`antigravity` agent type) with session
  hooks (`hooks/antigravity/`), presence service, and compact alphabetical
  harness switcher (`Antigravity`, `Claude`, `Codex`) in `Dashboard.qml`.
- Optional topic rules in `~/.config/bugs/topics.json` for grouping the feed.
- Collapse sits beside End in the header and also works while a message is
  open, keeping its text. The End confirmation replaces the two buttons in
  place, so nothing below the header moves.
- Colors follow the Omarchy theme with a light tint for the current state.
  With a glassy Omarchy bar the surfaces are see-through, and blurred once
  the Hyprland layer rule from the README is set.
- Topic cards show the topic and ACK on one row, with reply choices under the
  text they answer.
- Local and SSH transport for the agent-side commands `bugs-status` and
  `bugs-inbox`.
- Omarchy plugin package with `install.py` for install, update, recover,
  disable, enable and status.

Recovery: `install.py recover` returns to the commit before the last update.
`install.py disable` stops Bugs and keeps all messages.

### Tested environment

| Role | Architecture | Versions |
| --- | --- | --- |
| Overlay | aarch64 (AYN Odin 2 Portal) | omarchy-dev 4.0.0.r7634, Quickshell 0.3.2.r7, Qt 6.12.0, Python 3.14.9 |
| Agents, fixtures, lifecycle check | x86_64 | Omarchy 4.5.0, Quickshell 0.3.2.r7, Qt 6.12.0, Python 3.14.8, OpenSSH 10.6p1, sway 1.12 with wlroots 0.20 for the headless checks |

Known limits: `asyncRewake` waking a fully idle Claude Code session has not been
observed yet. The Codex relay needs a running Codex app or CLI, because the
control socket exists only while one runs.
