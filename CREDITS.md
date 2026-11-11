# Credits and source notices

Bugs began as TechLuddite's agent status overlay and Codex relay for the
Omarchy port to the AYN Odin 2 Portal, developed from October 2026. It was
extracted into this repository on 2026-11-04 and renamed from the earlier
working name Buggy. The moth icon (`src/ui/moth.svg`, `src/ui/Moth.qml`) was
drawn for this project. No third-party artwork is included.

David Heinemeier Hansson and the Omarchy contributors provide the desktop
shell, the plugin model, `omarchy-plugin-add` and the shared UI components the
overlay uses ([omacom/omarchy](https://github.com/omacom/omarchy), MIT). Bugs is
a plugin for that shell and copies none of its code.

Quickshell and Qt provide the overlay's rendering, Wayland surfaces, process
and file-watching primitives. Python runs the helpers and adapters. OpenSSH
carries messages between machines, and grim captures explicitly requested
screenshots. None of these is bundled.

Simon Schubert and contributors built the mobile and widget foundations of the
Portal environment where the overlay evolved:
[omarchy-mobile](https://github.com/SimonSchubert/omarchy-mobile),
[Omalauncher](https://github.com/SimonSchubert/omalauncher) and
[omarchy-widgets](https://github.com/SimonSchubert/omarchy-widgets). Bugs
copies none of their code.

## License

Bugs is released under the MIT license ([LICENSE](LICENSE)). Before adapting
other source, record its author, repository, revision, license and
modifications here, and keep its notice with the copied files.
