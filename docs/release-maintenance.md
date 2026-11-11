# Release and maintenance

Bugs is distributed as an Omarchy plugin repository. `omarchy plugin add`
clones it and `install.py` sets up each machine. Agent-specific instructions
stay in the documented examples.

## Packaging

The repository root holds `manifest.json` (id `io.github.techluddite.bugs`,
service entry point `src/ui/Service.qml`) and `install.py`. The Omarchy plugin
installer runs no install hooks and no sudo, so `install.py` does the user-level
setup: links into `~/.local/bin`, systemd user units, the launcher and icon.
Portal profile switching, controller services, boot setup and account
configuration are not part of the package.

The shell keeps compiled QML per file path for its whole run. `install.py`
copies each version's overlay QML to `build/ui-<commit>/`, and the stable loader
`Service.qml` follows `build/current.json`.

## Preparing a release

1. Pick the version and update `manifest.json` and [the changelog](../CHANGELOG.md).
2. Run the pure fixtures, the QML fixture and the lifecycle check from the
   README on the release revision.
3. Review every tracked file for personal messages, screenshots, credentials,
   local endpoints and unrelated history. Ignore rules keep runtime data out
   but do not replace the review.
4. Record the tested environment in the changelog: Omarchy, Quickshell, Qt,
   Python and OpenSSH versions and the architectures actually exercised.
5. Tag the release revision. Pushes, tags, hosted releases and visibility
   changes need the maintainer's explicit instruction.

## Updates and recovery

`install.py update` records the previous commit. `install.py recover` returns
to it and refuses while the checkout has local changes. A Git rollback cannot
undo a data migration, so a release that changes stored messages, protocol or
configuration must back up the affected files first and say whether rollback
needs both old code and old state. Unsupported versions should give an
understandable error and keep recoverable user data.

`install.py disable` stops the overlay and keeps conversations and
attachments. Deleting data is a separate, explicit action. When troubleshooting,
restore only Bugs-owned files, never a desktop theme, plugin collection or
agent configuration.

## Maintenance

Keep the compatibility record in the changelog current. Refresh the Omarchy
plugin contract before a release that depends on host changes. Do not claim an
architecture that was not exercised.

Ask reporters for the smallest useful reproduction, the connection type and
versions. Personal messages and screenshots stay private unless the person
chooses to share them, so reproduce publicly with synthetic content.

Adapter failures, stale status, lost or duplicated messages, focus problems and
performance regressions are Bugs bugs. Problems in an agent's reasoning or
execution belong to that agent's context or integration. If an example caused
confusion, improve the example instead of building its workflow into Bugs.
