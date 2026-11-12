# Engineering overview

The repository is at the foundation stage. Product behavior depends on [discovery](../product/prd.md). Use the flow below to discuss boundaries. Implement each step only when the use case and spec require it.

- Ingest permitted corpora and preserve source, version, and chunk lineage for retrievable records.
- Use the request and access scope to retrieve authorized evidence. If the product generates answers, verify grounding and citations according to the spec.
- Evaluate with versioned queries, labels, and snapshots. Align telemetry with the implemented flow and data policy.

## Open decisions

| Decision | Status | Evidence needed |
| --- | --- | --- |
| Output and interaction surface | UNDECIDED | User journey, task, and useful output format |
| Stack and runtime environment | UNDECIDED | Operational capacity, integrations, constraints, and the simplest feasible option |
| Module boundaries and topology | UNDECIDED | Ownership, data flow, isolation, and recovery needs |
| ACLs, identity, and tenancy | UNDECIDED | Permission matrix, identity source, and revocation lifecycle |
| Storage, personal data, retention, and deletion | UNDECIDED | Data inventory, usage rights, purpose, copies, and handling policy |
| Retrieval and generation strategy | UNDECIDED | Baseline on an approved corpus and comparative evaluation results |
| Vendors and budget | UNDECIDED | Quality, data terms, processing region, cost, and exit options |
| Baselines, thresholds, and SLOs | TBD | Workload, evaluation dataset, and confirmed criteria |

Compare options against established requirements. Options may include returning evidence directly or synthesizing answers, using lexical, semantic, or hybrid retrieval, and processing within one process or splitting components at justified boundaries. If proposing a chatbot, vector-only retrieval, agentic RAG, microservices, or event sourcing, document the evidence for that choice.

See the [ADR template](adr-template.md), [provider comparison](../rag/provider-comparison.md), and [threat model](../security/threat-model.md).
