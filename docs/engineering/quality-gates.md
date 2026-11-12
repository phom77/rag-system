# Quality gates

| Gate | Evidence |
| --- | --- |
| Start implementation | Change ID, approved requirements and approach, scope, tasks, and a check for each acceptance criterion. Applicable checkpoints have approval. |
| Start review | Diff, spec validation if applicable, observed verification results, and gaps. Include evidence for security, migration, accessibility, performance, or RAG evaluation when affected. |
| Archive | Completed Definition of Done, review result, deltas to sync, and authorization to archive. |

For each check, record its scope, command or action, environment, data and tool versions where relevant, expected and actual results, and status (`PASS`, `FAIL`, `NOT RUN`, or `N/A`). Give a reason for `NOT RUN` or `N/A`. Keep the change open if a required check has not passed, unless an authorized person approves a documented exception.

Foundation checks cover structure and content. [Bootstrap checklist](../../prompts/check-bootstrap.md)
