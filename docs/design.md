# Bugs design

Bugs connects a person using their desktop with an AI or agent working with them. It should make that exchange easy to reach without requiring the person to keep a terminal or chat window in front of their work.

## Agreed scope

The interface is a movable, moth-inspired desktop presence. It carries agent progress and questions to the person, and carries replies, observations and explicitly shared context back to the connected endpoint. Local and SSH connections are supported design targets. Connection locations, multiple directories and colors must be configurable.

Project development and general desktop testing are example uses. Their instructions belong in the receiving agent's context. Bugs must not impose an issue triage process, choose projects, decide to investigate, select a model or grant execution authority.

## Interaction baseline

The Portal overlay provides a useful starting point:

- A small bubble expands into readable progress, instructions and reply controls.
- Tap and hold/drag are distinct; position and view survive reopening.
- A composer accepts typed text or text from the system's existing dictation tools.
- Drafts survive interrupted work. A screenshot is an explicit attachment action.
- Questions and answers carry matching identifiers. An answer being saved does not imply that an agent received it or resumed work.

Bugs 0.1 implements these. “Issue” and “Feature request” are Portal workflow labels. Bugs' general message vocabulary remains open.

Opening status should preserve the current application's keyboard focus. Composing or explicitly choosing a keyboard interaction may request focus. Incoming progress should preserve the user's open draft, chosen view and position.

## Status and appearance

The existing ready, working, attention and pause states are a starting vocabulary. The Portal's green, blue, amber and red palette can become a preset. Bugs' colors are configurable; the Portal's fixed-color rule does not carry over as a requirement.

Use text and glyphs alongside color. Keep connection health separate from agent activity: a disconnected endpoint must not look like a verified working agent. Preserve explicit pause status after a reply until the agent updates it. The words explaining a pause come from the connected agent's context; they need not always concern software testing.

Omarchy should supply surfaces, typography, spacing and ordinary control states. User status colors should remain legible against both light and dark themes. Whether preferences are global, per connection, or optionally overridden per connection is unresolved.

## Moth identity

Explore a simple silhouette with recognizable wings and antennae that survives at small sizes. The user specified a moth-inspired icon and a presence that “flies around the desktop.” v0.1 uses dragged placement only. Purposeful transitions or autonomous movement need a later decision.

Provide a stationary or reduced-motion experience if motion is added. Avoid continuous wing or glow animation as a default assumption; the Portal already exposed compositor costs from a small looping indicator. The v0.1 moth is a static delta-wing silhouette with feathered antennae, drawn in the theme's text color.

## Questions for the next muse

1. What should the smallest useful exchange look like from observation through reply?
2. Can several endpoints be connected at once, and how does the person see the destination of a message?
3. How should an endpoint expose a newly received message to its agent? Which integrations can actually acknowledge receipt?
4. Which status meanings and labels are stable, and which can the user customize?
5. How should Bugs move, appear, hide and respect fullscreen applications?
6. Which directories does each connection need, on which machine, and who owns retention?

Resolve only the questions needed for the next useful build slice. Keep agent workflow choices in the example contexts.
