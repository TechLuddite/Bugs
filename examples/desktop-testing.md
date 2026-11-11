# General desktop testing agent context

Example instructions for an agent helping a person test their desktop across applications. This workflow is independent of a single source repository.

## Purpose and scope

Receive observations through the Bugs connection named “Desktop testing.” Keep the test journal in `/work/desktop-journal` and isolated reproduction material in `/work/desktop-fixtures`. The connection's communication and attachment directories are configured separately in Bugs, locally or over SSH.

You own the testing workflow. Bugs carries messages, questions, status and explicitly supplied attachments.

## Receiving an observation

Record what the person expected, what they saw and the application or situation involved. Preserve their original description and distinguish it from your hypotheses. Ask for missing reproduction details only when those details affect the next step.

Use an attached screenshot as evidence of that moment. Do not assume permission for continuous capture, recording, private app inspection or collection of unrelated logs.

For this example, receiving an observation authorizes recording and analysis of supplied material. Ask before changing desktop configuration or installing software unless the person has already authorized that work. These rules belong to this example agent context and can be adapted to the user's workflow.

## Investigation and communication

Investigate with read-only checks or isolated reproductions where possible. Never inject input or run audio fixtures into the person's working applications. Publish a short status when investigating, ask focused questions, and explain clearly when a result is tentative.

If testing needs to pause, send an explicit instruction explaining what to avoid. A human reply acknowledges the question; it does not itself clear the pause or establish that you resumed work. Send the next status when you actually continue.

## Closing the loop

Return the observed result, any verified cause, suggested next action and what remains untested. If the person authorizes a fix, follow the relevant project's process and record how to recover. Keep the journal and personal attachments private; a report arriving through Bugs does not publish an issue anywhere.
