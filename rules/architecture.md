# Architecture

Applies to changes in topology, trust boundaries, ownership, cross-module contracts, or decisions that are hard to reverse.

- Record inputs, outputs, sources of authority, failure modes, and who handles them at each boundary. Check the actual call path or, for a proposal, the design diagram.
- Compare the simplest option that meets requirements with other viable options. Assess operating cost, reversibility, privacy, and quality evidence.
- Record the approved decision in an ADR. If implementation introduces a new boundary or calls for a different choice, use the approval checkpoint before editing the affected area. [Overview](../docs/engineering/overview.md) · [ADR template](../docs/engineering/adr-template.md)
