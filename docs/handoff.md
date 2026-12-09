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

- 2026-11-23: header controls reworked in four commits. Collapse sits just
  left of End and is always shown in the expanded panel. While a message is
  open it collapses to the bubble and keeps the composer and its text, and the
  bubble reopens the composer with the editor focused. A separate Back to
  status button is shown at the left of the header while a message is open.
  The End confirmation replaces Collapse and End in the header, with Cancel
  where End was, so nothing below the header moves. End also works while a
  message is open and saves the draft first. Both QML fixtures pass with new
  checks for each change. Deployed to the Portal as
  `io.github.techluddite.bugs.local-20261123c`, with the previous directory
  under `~/.local/state/bugs-deploy/20261124T003639Z/`. All four header
  controls were confirmed working on the device the same day.

- 2026-11-23, later: the composer sits below the system bar and only covers
  it when it is too tall to fit below. The left status rail is removed, and
  the whole expanded panel carries the status hue as a 10% tint over the
  theme's popup background. The QML fixture passes with a new placement
  check. Deployed to the Portal as
  `io.github.techluddite.bugs.local-20261123d`, previous directory under
  `~/.local/state/bugs-deploy/20261124T022119Z/`. How the tint looks is not yet
  assessed on the device.

- 2026-11-23, glass: with a glassy Omarchy bar the panel, cards and badge are
  drawn see-through (panel 35%, cards and the message editor 45% on top of
  it) and Hyprland blurs behind them. The placeholder text is drawn from the
  text color at 70%, since the theme's muted color had a worst-case contrast
  near 1:1 on glass in all 23 stock themes. The setting is
  read from `bar.background` in the shell configuration. On the Portal the
  blur rule is in `~/.config/hypr/bugs-glass.lua`, required from
  `hyprland.lua`, and `hyprctl configerrors` is empty. Deployed as
  `io.github.techluddite.bugs.local-20261123f`, previous directories and both
  configuration files under `~/.local/state/bugs-deploy/20261124T022427Z/` and `20261124T022833Z/`. A
  screen capture shows the blur applied. The device owner reported on
  2026-11-23 that it looks great.

- 2026-11-23, topic cards and screenshots: a topic card now has its topic and
  ACK on one row and its reply choices under the text, which removes an empty
  row from cards without choices. The QML check passes. Deployed as
  `io.github.techluddite.bugs.local-20261123g`, previous directory under
  `~/.local/state/bugs-deploy/20261124T054126Z/`. The card layout is seen in
  screen captures and is not yet assessed on the device. The README
  screenshots in `docs/media/` were captured on the Portal with two temporary
  demonstration connections and the themes Tokyo Night, Catppuccin Latte and
  Everforest. The Portal's connection files were restored and match their
  earlier hashes (`~/.local/state/bugs-shoot/20261124T054030Z/`), and the theme
  is Tokyo Night again.

- 2026-12-09, Antigravity (`agy`) adapter: added `antigravity` to
  `src/bugs_connections.py`, added `src/bridge/bugs_agy_hook.py` (`SessionStart`,
  `PreInvocation`, `Stop`, explicit `--event attach`, and `presence` tailing
  visible `PLANNER_RESPONSE` replies from `transcript.jsonl`), added
  `packaging/bugs-agy-presence.service`, `packaging/antigravity/hooks.example.json`,
  and `--agy-hooks` support in `install.py`, with unit fixtures in
  `tests/test_agy_hook.py`.

## Open work

1. Observe an idle Claude Code session woken by the watcher.
2. Install from the public repository on a clean machine and record the
   result.
3. Decide the open items in [decisions](decisions.md): movement beyond drag,
   notifications, the message and acknowledgment contract, directory roles and
   per-connection appearance.
