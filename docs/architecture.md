# Bugs architecture

The proposed structure separates the Omarchy interface from communication and storage. It allows local and SSH connections to present the same interaction without putting agent reasoning inside Bugs.

## Responsibilities

| Component | Owns |
| --- | --- |
| Desktop plugin | Moth presence, expansion, composing, reply controls, theme and placement |
| Communication helper | Message validation, routing, delivery records and configured storage |
| Local or SSH adapter | Moving the same bounded messages to a configured endpoint |
| Connected AI or agent | Reading messages, reasoning, project instructions, actions and progress |

An endpoint is a configured communication destination. It is not an agent definition or an authorization policy. Any wake-up integration belongs to an explicit adapter contract and the connected agent's setup; saving a file alone does not start an agent turn.

## Communication contract

Before implementation, specify a small versioned envelope carrying message identity, sender/session identity, destination, kind, timestamp and payload. Questions need their own identifier, and replies must reference it. Session identity must distinguish a restarted agent from stale activity.

Distinguish these events in the interface and protocol:

1. The bridge saved the message locally.
2. The configured endpoint acknowledged receipt, if it supports acknowledgment.
3. The agent explicitly reported that work resumed.

Never claim a later event from evidence of an earlier one. A transport acknowledgment is not proof that an agent read or understood a message. Retries should preserve identity so receivers can deduplicate, while late answers remain attached to their original questions. Define retention and acknowledgment rules before replacing the Portal's single-answer file.

Treat user text and attachment metadata as data. Bound message sizes, preserve Unicode and multiline text, and reject malformed frames and unknown operations. Define ordering and reconnection behavior for each adapter without promising exactly-once delivery.

## Local and SSH connections

The local adapter should work without networking. The SSH adapter should use the user's existing OpenSSH configuration and host verification, with a configured alias rather than bundled credentials. Credentials and machine-specific values stay outside the repository.

Separate the interface machine from the endpoint machine. Resolve each path on its declared machine; do not assume that a local absolute path exists remotely. A user's screenshot starts on the interface machine, and transfer to an endpoint must be part of the explicit submission flow. SSH failure should retain a recoverable local message and show its actual delivery state.

Use bounded structured input and fixed operations rather than inserting message text into shell commands. The Portal scripts are a transport reference with hard-coded aliases and UID assumptions to remove, not the final adapter API.

## Configurable locations

Provide distinct roles for runtime communication, durable message storage, attachments and interface preferences. Allow multiple directories or routes where the user's setup needs them. Agent context may independently describe one or many project directories; Bugs does not need to scan or manage those source trees.

Draft defaults can follow XDG runtime, state and cache conventions, with plugin settings following the target Omarchy shell's own configuration contract. Define precedence, migration, path validation and ownership before publishing a schema. v0.1 defines connections in `~/.config/bugs/connections.json`. Directory roles are still open.

Runtime delivery state and durable user preferences have different lifetimes. Use atomic writes or transactions for durable state, restrictive permissions for private content, and explicit ownership checks. The exact store and queue implementation remain open.

## Omarchy packaging

The preserved shell documentation describes repository-root manifests, declared entry points and installation into the user's plugin directory. Its installer clones and validates files without running install hooks. A plausible Bugs package therefore contains QML and any companion helper together, with dependencies documented and startup owned by plugin lifecycle.

Validate whether a panel, a service, or a combination best supports the persistent moth. The Portal uses a service hosting a panel window, while the reference docs describe services as headless; do not assume that choice is the release contract. v0.1 uses a service hosting a panel window, entry point `src/ui/Service.qml`, plugin id `io.github.techluddite.bugs`.

Disabling or removing Bugs should stop its owned helper and interface resources without deleting user messages. Installation must not depend on Portal controls, GPIO, mapper services, a particular SSH alias, or copied Omarchy UI-kit implementation. Refresh the plugin API against the actual target release before building or releasing.

## Boundaries inherited from the Portal

Reuse explicit screenshot intent, retained drafts, question matching and independent view persistence. Remove the Touch/Desktop switch from the generic bridge. Existing dictation can provide text through the OS; Bugs does not need its own microphone or input-injection subsystem.

The initial target is Omarchy's desktop session. Support for other shells or platforms is a separate decision.
