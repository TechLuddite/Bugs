# Bugs decisions

## Agreed requirements

These requirements come from the October 16, 2026 design conversation.

| Decision | Consequence |
| --- | --- |
| Bugs is the bridge between a person and their AI agent | Reasoning, work policy and execution belong in the connected agent's context |
| Support local or SSH use | Transport is configurable and separated from the interface |
| Support project-specific and general testing use | Neither workflow is hard-coded into the bridge |
| Support more than one configurable directory | Do not assume a single project root or one storage location |
| Colors are configurable | The Portal palette is a possible preset, not a fixed product rule |
| Aim for an Omarchy plugin release if it fits | Validate packaging and host lifecycle before committing to entry points |
| Use a moth-inspired icon and desktop presence | Explore the visual identity and flight interaction during muse |
| Include at least two example agent contexts | Supply project development and general desktop testing examples |

## Proposals to validate

The architecture's helper/adapter split, versioned messages, XDG defaults and first complete exchange are design proposals. The concepts address known Portal constraints; their exact implementation and public API remain open.

“Context” should refer to the connected agent's instructions. Use “connection,” “endpoint” or “route” for Bugs' communication configuration so the product does not acquire responsibility for agent workflows.

## Decisions for v0.1, 2026-11-10

The maintainer chose these on 2026-11-10 when the release scope was set.

| Question | Options considered | Choice | Reason and consequence |
| --- | --- | --- | --- |
| Agent tools | Claude Code and Codex, a tool-neutral CLI only, Codex only | Claude Code and Codex | The maintainer uses both. The Codex relay stays, and a Claude Code adapter is added. Both sit on one tool-neutral message store and CLI, so the adapters differ only in how replies reach the agent. |
| Simultaneous connections | Several with a visible destination, one at a time | Several, with the destination chosen and shown | Agents run on the desktop and the Portal at the same time. Each connection has a name and color, and the composer shows where a reply goes. Supersedes the single `thread` and `host` in the relay configuration. |
| Moth behavior | Static and dragged, short flight on events, free flight | Static icon, dragged into place | No autonomous movement or looping animation in v0.1, which also avoids the compositor cost seen on the Portal. Movement and fullscreen rules stay open for a later release. |
| Project license | MIT, GPL-3.0, Apache-2.0 | MIT | Matches Omarchy and the existing MIT notice on `src/ui/`. |

## Decisions after v0.1

| Date | Question | Options considered | Choice | Reason and consequence |
| --- | --- | --- | --- | --- |
| 2026-11-12 | Claude Code connection between turns | Accept queueing after the watcher expires (O1), wake the session with a keepalive turn every 55 minutes (O2), a native push channel into the session (O3) | O1, with a presence service | The maintainer keeps one Claude Code and one Codex session open on the desktop and opens the overlay on the Portal when needed. `bugs-claude-presence` keeps the connection shown as connected while the Claude Code process runs, and the overlay says when a message waits for the next prompt. O2 spends a model turn per hour and O3 is unverified, so both wait. Test: an idle session past 3300 s stays connected and shows the waiting state, and closing it shows offline. |
| 2026-12-09 | Antigravity (`agy`) adapter | Lifecycle hooks (`SessionStart`, `PreInvocation`, `Stop`) plus `bugs-agy-presence` tailing visible `PLANNER_RESPONSE` replies (O1), transcript-only polling without hooks (O2) | O1, with explicit `--event attach` | Antigravity hooks run synchronously (`injectSteps` and `Stop` `decision: "continue"`) with no async idle watcher. Pairing hooks with `bugs-agy-presence` gives live delivery during turns, automatic continuation on stop, live presence and reply streaming for already-running sessions via `--event attach`, and `next-turn` queuing while idle without leaking thinking or tool output. |

## Open decisions

- Movement beyond drag, and treatment of fullscreen applications (after v0.1).
- Notifications for a new message.
- Message kinds, status vocabulary and delivery acknowledgment contract.
- Directory roles, routing, retention, defaults and configuration precedence.
- Global versus connection-specific appearance overrides.
- Minimum supported Omarchy, Quickshell and Qt versions.

## Recording a later decision

Add the date, question, options considered, chosen behavior and reason. Identify which proposal it supersedes and what should be tested. Keep the agreed requirements above current rather than accumulating contradictory instructions.
