# Bugs testing and acceptance

Verify the bridge's behavior independently of any particular agent's ability to solve a task. A synthetic endpoint can publish status, ask questions and acknowledge messages without invoking a model or modifying a user's projects.

## Test layers

| Layer | Meaningful checks |
| --- | --- |
| Pure protocol | Schema/version handling, Unicode, limits, stale questions, identity, retries and deduplication |
| Storage | Atomic writes, permissions, retained drafts, failure recovery, configured paths and restart lifetimes |
| Adapter | Equivalent local/SSH payloads, errors, ordering, reconnect and supported acknowledgments |
| Desktop integration | Focus, placement, size, keyboard/touch/mouse behavior, themes and plugin lifecycle |
| Human acceptance | Readability, unobtrusiveness, moth identity, motion comfort and confidence about message destination |

Keep pure checks in temporary directories. Use an isolated SSH server/account and synthetic data for remote transport checks. Do not substitute a real working agent for a deterministic fixture when testing delivery.

## First complete exchange

A candidate acceptance scenario for the first build is:

1. A fixture endpoint publishes status and a uniquely identified question.
2. The person can open Bugs and answer without losing an unrelated draft or changing destination.
3. Bugs confirms local saving, then endpoint receipt only when supported and observed.
4. The fixture explicitly publishes resumed work; only then does the interface show that activity.
5. Disconnecting or restarting either side leaves messages recoverable and stale activity recognizable.

Run the scenario through both adapters before calling both supported.

## Failure and configuration coverage

Check malformed and oversized payloads, unavailable or read-only storage, symlinks/ownership where relevant, connection loss during submission, attachment transfer failure, duplicate delivery and late replies. Test configured directories with spaces and Unicode on their declared machines. Keep messages on separate routes from crossing between destinations.

For screenshots, confirm that only an explicit attachment action captures one image, the interface is absent from that capture, and failed capture or transfer retains the draft and reports the failure accurately. No partial attachment should be presented as a successful submission.

For appearance, test light and dark themes, user color overrides, text/glyph cues, scaling and a changed monitor layout. Check collapsed, expanded and composing views. A progress update should not steal focus, dismiss the composer or reposition the moth.

## Desktop isolation

The Portal investigation showed that virtual input can reach unrelated host applications even when a tested program advertises dry-run behavior. Audio fixtures also coincided with an interruption on the interactive host. Do not run live input injection, gamepad/uinput, ALSA/PipeWire or capture fixtures on a person's working desktop.

Use a disposable graphical session or environment whose input and audio cannot reach the user's applications. Establish that boundary before integration. Read-only source checks and pure storage fixtures can run locally. Bugs' message bridge should not require an input/audio subsystem to test its core behavior.

## Performance and evidence

Measure hidden, stationary, expanded and any animated states with the same workload. Include compositor CPU, helper wakeups and responsiveness, not just the plugin process. The Portal's continuous pulse caused large compositor load; its bounded timer reduced that load, but those historical measurements are not a Bugs performance budget.

Set a budget from an actual baseline before accepting animation. Provide reduced motion if movement is implemented and verify that inactive/hidden states stop unnecessary animation and polling.

Record source revision, relevant versions, environment/isolation, commands or procedure, observed outcome and limits. Keep raw screenshots, logs and messages outside source control; use synthetic examples in distributable evidence. Run tests appropriate to changed behavior, then stop when acceptance is resolved unless a new concern justifies broader testing.

## Current results

On 2026-11-10, 71 pure fixtures, the isolated QML fixture and the plugin lifecycle check passed. The commands and environment are in the README and [the changelog](../CHANGELOG.md). Observed use on a Portal is recorded in [the status](handoff.md).
