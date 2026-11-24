# Status

Current state of Bugs 0.1.0, written 2026-11-10. Agent-written and not
separately human reviewed.

## Done for v0.1

- Several named connections (`src/bugs_connections.py`,
  `~/.config/bugs/connections.json`) with per-connection status, feed,
  acknowledgments and answers. `default` keeps the original single-connection
  paths.
- The overlay shows a connection selector, follows the chosen connection, and
  names the reply destination in the composer with a picker. A question
  waiting on another connection marks the bubble and that connection's name
  with `?`.
- The Claude Code adapter `src/bridge/bugs_claude_hook.py`, with example hooks
  in `packaging/claude-code/`. The Codex relay `src/bridge/bugs_bridge.py`.
- The moth in the collapsed bubble, with the status ring and a corner status
  glyph.
- The repository root is an Omarchy plugin, and `install.py` handles the
  overlay and agent roles, update, recover, disable, enable and status.

## Verification

- 71 pure fixtures pass (command in the README).
- The isolated QML fixture `tests/check_dashboard.py` and the plugin lifecycle
  check `tests/check_lifecycle.py` pass on a private headless sway, the latter
  with the real Omarchy shell.
- The maintainer has used the overlay on an AYN Odin 2 Portal since
  2026-11-10, with a Codex CLI session and a Claude Code session on a desktop
  over SSH. The Claude Code prompt, turn-end and session-start hooks and Codex
  delivery were observed working there.

Not yet observed: `asyncRewake` waking a fully idle Claude Code session, and an
install from the public repository with `omarchy plugin add`.

## Since v0.1

- 2026-11-12: `bugs-claude-presence` keeps an open Claude Code session shown as
  connected, and the overlay says when a message waits for the next prompt.
  75 pure fixtures and the QML fixture pass. Not yet observed on the Portal.

- 2026-11-22: the expanded panel places its Collapse button on the bubble's
  stored place, and Collapse or Back to status moves that place to the press,
  so the next control is under the pointer. The End confirmation is
  right-aligned below End. 75 pure fixtures and the QML fixture pass,
  including new placement checks. Deployed to the Portal, not yet assessed
  there by the maintainer.

- 2026-11-23: Collapse sits just left of End and is always shown in the
  expanded panel. While a message is open it collapses to the bubble and keeps
  the composer and its text, and the bubble reopens the composer with the
  editor focused. The composer's Back button returns to the status view, which
  the old Back to status label used to do. The QML fixture passes with new
  checks for the position and the retained text. Deployed to the Portal the
  same day, last into `io.github.techluddite.bugs.local-20261123b` with a
  separate Back to status button restored in the header, with the previous
  directory kept under `~/.local/state/bugs-deploy/20261124T003341Z/`. Not yet
  assessed on the device.

## Open work

1. Observe an idle Claude Code session woken by the watcher.
2. Install from the public repository on a clean machine and record the
   result.
3. Decide the open items in [decisions](decisions.md): movement beyond drag,
   notifications, the message and acknowledgment contract, directory roles and
   per-connection appearance.
