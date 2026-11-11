# Working on Bugs

Read [README.md](README.md), [design](docs/design.md),
[decisions](docs/decisions.md) and the [status](docs/handoff.md) first. Use the
[lifecycle](docs/lifecycle.md) to choose the next phase of a change.

## Product boundary

Bugs is the bridge between a person and the AI agent working with them. Task
reasoning, project policy, autonomy and execution stay in the connected agent's
own context. Bugs owns communication, delivery state, appearance and routing.
A configured directory does not give Bugs a reason to inspect or change source
trees.

Bugs supports local and SSH connections and several named connections at once.
Text and glyph cues carry every state, so color is never the only signal. The
moth is static and dragged into place in v0.1. Movement is an open decision.

## Changes

- Keep the plugin (`src/ui/`), the overlay-side helpers, the agent-side
  commands (`src/bugs-status`, `src/bugs-inbox`) and the adapters
  (`src/bridge/`) separate.
- `src/ui/Service.qml` is a stable loader. Overlay code goes in `Bugs.qml` and
  the files it loads. A change to `Service.qml` itself needs a shell restart.
- Keep the `default` connection on its original paths, so existing
  installations need no migration. Treat changes to stored messages, protocol
  or configuration as migrations, with a backup and a documented rollback.
- Record a new decision in [decisions](docs/decisions.md) with its date,
  options, choice and reason.

## Checks

Run the pure fixtures listed in the README for every change. They use
temporary directories only. QML and lifecycle checks run on a private headless
compositor with a temporary home, runtime directory and a stub `systemctl`.
Do not run them against a person's live session.

Virtual input reaches unrelated applications even when a program advertises
dry-run behavior, and hiding sound devices does not isolate audio. Bugs needs
neither for its checks. Do not run input injection, uinput, ALSA or PipeWire
fixtures on an interactive desktop.

## Private data

Messages, answers, attachments, screenshots, transcripts, runtime state,
credentials and machine-specific connection settings stay outside the
repository. Use synthetic content in fixtures, examples and bug reports.
Review the exact tree before each release. Preserve original authorship and
license notices when adapting code, and record the source in
[CREDITS.md](CREDITS.md).

## Records

Distinguish requirements, proposals and verified behavior. Say which revision,
platform and scenario a result covers, and keep automated results separate from
a person's assessment. Update [the status](docs/handoff.md) when a change alters
what works or what remains.
