# Dependencies and skills

Applies when selecting or proposing a package, SDK, agent skill, tool, or vendor.

## Skill selection

- Prefer applicable repository-local skills, including the OpenSpec workflows for relevant changes. Use the repository rules, prompts, and documentation when they already cover the task.
- A global skill is any user-wide, system-wide, or plugin-provided skill outside this repository. Use one only after the repository owner explicitly approves it for this repository or requests it for the current task. Record standing approvals in this file.
- Use approved skills only when they fit the task and their activation requirements are met.
- Read a skill and the files it would execute before using it. Record which task used it and the repository workflow that another agent can follow if the skill is unavailable.

### Approved global skills

- `ponytail`
- `humanizer`
- `i-have-adhd`
- `web-search`
- `deep-research`
- `review-agent`
- `skill-installer`
- `openai-docs`

## Packages, tools, and vendors

- Check what the repository already provides and whether built-in options meet the requirements. Record the version, official source, license, runtime permissions, data scope, and applicable cost.
- Check existing authorization before installing or running tools with side effects. Follow the approval checkpoints for vendors and spending commitments. See the [provider comparison](../docs/rag/provider-comparison.md) when applicable.
