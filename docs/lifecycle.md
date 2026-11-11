# Bugs project lifecycle

Use six phases to keep intent, implementation and acceptance aligned. Small changes can move through these phases in one session; larger work can revisit muse after testing exposes a design question.

## Muse

Begin with a person's interaction and the message the connected agent needs to send or receive. Read the design and decisions before adding responsibilities. Keep workflow decisions in agent context and bridge decisions in Bugs.

Describe the intended behavior in a short scenario, identify unresolved choices that affect it, and compare it with the reference behavior. Explore the moth visually when identity becomes the active task. Record an agreed decision or a bounded experiment before treating a proposal as a requirement.

Output: an interaction scenario, scope, acceptance conditions and any open questions.

## Build

Implement the smallest complete exchange that meets the agreed scenario. A useful first candidate is agent status → visible moth → question → human reply → endpoint receipt, with honest delivery states. Confirm this candidate during muse; it is not a committed feature sequence.

Keep the plugin, helper and adapter boundaries explicit. Generalize configured paths and transport rather than copying the Portal's device assumptions. Adapt only needed reference code, retain its notice, and record the source and modifications. Use Omarchy's actual UI controls.

Output: a reviewable local change, a way to exercise it in isolation, and meaningful verification. A packaging experiment should establish plugin startup, disable and update behavior before much UI depends on it.

## Test

Choose checks according to the behavior changed using the [testing framework](testing.md). Establish protocol and storage behavior with pure fixtures before desktop integration. Check the complete user exchange in an isolated session, including failure and restart paths.

Record which revision, platform and scenario were exercised. Separate automated results from the person's assessment of touch, mouse, keyboard and readability. A prior Portal result establishes precedent, not Bugs acceptance.

Output: evidence against acceptance conditions, failures and remaining limits. Return to build or muse when the evidence changes the implementation or interaction.

## Iterate and fix

For each failure, record the symptom, expected behavior, reproduction steps, affected revision and evidence. Distinguish a suspected cause from a reproduced cause. Preserve the original observation; keep personal attachments outside Git.

Make a focused fix, add a regression check when it tests meaningful behavior, and repeat the failed scenario. Recheck neighboring behavior only where the change can affect it. If the fix changes the communication contract or product boundary, update the design or decision record first.

Output: a verified change, a clear account of what it fixes, and a recovery path for deployed changes.

## Release

Package and verify the agreed plugin version using [release and maintenance](release-maintenance.md). Review the exact files, dependency requirements, credits, compatibility and install/update/remove behavior. Include both example agent contexts with instructions for adapting them.

Publication follows an explicit user instruction covering that action. Prepare a concrete reviewed candidate first; do not interpret the lifecycle framework as permission to push, publish, change repository visibility or install on the user's desktop.

Output: when authorized, a versioned plugin release with supported environments, changes, validation and recovery instructions.

## Maintain

Reproduce reported problems against supported versions, preserve message compatibility, and refresh Omarchy API assumptions as its plugin host changes. Keep adapter behavior equivalent where their capabilities match, and expose differences where they do not.

Handle configuration and stored-message migrations as user-data changes. Retain recovery information, check dependencies and licenses when updating them, and improve examples when confusion comes from the receiving agent's context rather than the bridge.

Output: fixes or planned releases, updated compatibility and clear records of unresolved limitations.

## Working records

For a change, record: scenario, scope, approach, acceptance, checks, result and remaining work. For a decision, record: question, options, choice, reason and consequences. For a session handoff, record: current phase, repository state, completed work, evidence and next useful action.

Use lightweight records appropriate to the change; avoid creating duplicate status documents for the same fact. This lifecycle guides work and does not add routine approval requests to already-authorized local tasks.
