# Example agent contexts

These examples are instructions for an AI or agent connected through Bugs. They show two uses of the bridge while leaving responsibility for the work with that agent.

- [Project development](project-development.md) covers feedback on work spanning multiple repositories.
- [General desktop testing](desktop-testing.md) covers observations across applications without requiring a project.

Adapt one into your agent's existing context or session instructions. Replace illustrative directory and endpoint labels with your own. Choose local or SSH transport in Bugs' eventual connection settings; the examples do not define that settings schema or supply runnable commands.

The work directories in an agent's context are distinct from Bugs' configured message, attachment and runtime directories. Neither example causes Bugs to inspect project source or grants an agent additional permissions.

Any instructions about starting an investigation, asking before a change, testing or publishing apply to the receiving agent. Bugs carries the messages and reports delivery state.
