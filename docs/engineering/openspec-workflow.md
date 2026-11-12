# OpenSpec workflow

[AGENTS.md](../../AGENTS.md) defines the approval checkpoints. Use OpenSpec Markdown artifacts to hand work between agents. The project configuration selects the [spec-driven schema](../../openspec/config.yaml). Workflows and generated integrations can differ by version. [Official CLI reference](https://github.com/Fission-AI/OpenSpec/blob/main/docs/cli.md) · [Spec-driven schema](https://github.com/Fission-AI/OpenSpec/blob/main/schemas/spec-driven/schema.yaml)

## Change lifecycle

| Step | Outcome before proceeding |
| --- | --- |
| Discover | Record the repository state, sources of evidence, users, permitted corpora, and the problem to solve. |
| Requirements | Describe observable behavior, scope, non-goals, acceptance criteria, and open facts marked TBD. |
| Alternatives | Compare feasible options against requirements and evidence. Record tradeoffs, cost, risk, reversibility, and decisions that need approval. |
| Approval | Record the approval, date, approver, scope, and versions of the requirements and chosen option. Confirm applicable checkpoints before using real data, integrating services, or choosing technology. |
| Bounded spec and plan | Complete the proposal, delta specs for behavior changes, design, and tasks. Confirm that each task fits the approved scope and has a verification method. |
| Implement | Carry out approved tasks and update progress based on evidence. Return to the relevant checkpoint if the scope changes materially. |
| Verify in practice | Run checks through the actual entry points and validate the schema and specs if the CLI is available. Record commands, environment, results, and gaps. |
| Review | Compare the diff, scenarios, rules, and evidence. Resolve blockers before proceeding. |
| Archive | After meeting the [Definition of Done](definition-of-done.md) and confirming archive is authorized, sync the delta specs, archive the change, and verify the result. |

Approval records which work and side effects are authorized. If an assumption in the proposal or design affects acceptance criteria, security, or approved scope, return to the relevant step before implementing that part.

## Artifacts

- `openspec/specs/` holds current specs. `openspec/changes/<id>/` holds an active change.
- `proposal.md` records the rationale, scope, capabilities, and approval. For behavior changes, `specs/<capability>/spec.md` inside the change records the delta requirements and scenarios.
- `design.md` describes the chosen option, trust boundaries, tradeoffs, and recovery where applicable. `tasks.md` lists implementation steps, acceptance criteria, and corresponding checks. For documentation or tooling changes, consult the installed CLI documentation for changes without spec deltas.
- When the CLI is available, check `openspec status --change <id>` and validate with `openspec validate <id> --strict`. Record spec validation and product behavior checks separately. When archiving with the CLI is authorized, run `openspec archive <id>` and inspect the current specs and archive location.
- If the planning directories are missing after a clone, create them through the workflow when starting a real change.

## Optional initialization by the user

If the CLI is needed, the user can install it if necessary and initialize from the repository root. Check the Node.js requirement for the selected version. Review the diff after initialization and choose only authorized integrations, since the CLI can generate files. [OpenSpec Quick Start](https://github.com/Fission-AI/OpenSpec#quick-start)

```sh
npm install -g @fission-ai/openspec@latest
openspec init
```
