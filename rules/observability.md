# Observability

Applies to new or changed logs, metrics, traces, or audit events.

- For each signal, record its purpose, origin, allowed fields, access, and retention. Choose correlation IDs that avoid personal data.
- Use allowed fields and inspect success and failure payloads. Collect raw queries, prompts, chunks, or answers only under a specific data policy and approval.
- Check cardinality limits and failure paths. If tracing is in use, verify that it connects the relevant stages without exposing corpus content. [Telemetry](../docs/operations/telemetry.md)
