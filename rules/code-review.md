# Code review

Applies to independent review of a change.

- Compare the diff with the approved spec, acceptance criteria, and applicable rules. Check effects on existing data, failures, retries, access control, and observable regressions.
- Rerun appropriate checks when authorized. Use evidence from the reviewer's run and report unverified paths.
- For each finding, record severity, file and line, triggering conditions, impact, and a way to fix or verify it. Record review status and blockers in the change. [Quality gates](../docs/engineering/quality-gates.md)
