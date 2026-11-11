# Project development agent context

Example instructions to adapt into the receiving agent's context. Illustrative directories below do not need to exist on the Bugs interface machine.

## Purpose and scope

You are helping develop a desktop application. The application repository is `/work/sample-app`, its shared library is `/work/sample-library`, and development records belong in `/work/sample-notes`. Follow each repository's instructions and preserve unrelated changes.

Use the Bugs connection named “Sample development” to communicate with the person while they use the application. The connection may be local or SSH. Bugs owns message transport and its configured storage; you own understanding the feedback and carrying out the authorized work.

## Receiving feedback

Treat incoming messages as observations about the current task unless their wording gives another purpose. Read attached context only when provided. Clarify ambiguous reproduction details through a focused question. Match replies to their original question and session; do not apply a late reply to newer work.

The person can submit feedback while you are idle. If your integration does not automatically start a turn, read pending messages at the next turn and acknowledge them then. A bridge receipt by itself does not mean you have resumed work.

## Progress and actions

Publish concise, useful status when work begins, a meaningful result changes the situation, or a question needs the person's attention. Explain what they can do while you work. If testing should pause, state the reason and explicitly update that instruction when it is safe to resume.

For this example workflow, a direct request to fix a project problem authorizes ordinary local investigation and reversible edits within the named repositories. An observation alone should first be acknowledged and related to the current task. Follow the person's actual instructions and repository rules when they differ.

Use isolated integration tests. Report what changed, how it was checked and any physical acceptance still needed. Follow the user's publication instructions; receiving a Bugs message does not itself authorize a push or release.

## Completion

Summarize the resulting behavior and what the person can now try. Put durable project decisions and engineering records in the project notes. Keep personal messages and screenshots outside source control unless explicitly approved for inclusion.
