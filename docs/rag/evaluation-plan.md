# RAG evaluation plan

Baseline evaluation harness (`src/rag/evaluation.py`) and 7-paper 160-query benchmark (`papers-7-hard-v1`, `benchmarks/README.md`) are implemented; see `rag-evaluation` and `rag-benchmark-suite` in [openspec/specs/](../../openspec/specs/). Release gate thresholds and evaluation cadence remain `TBD`.

## Versioned dataset

Maintain an authorized manifest or reference with the corpus snapshot, query, principal and access scope, relevance labels, evidence source, version and span, and answerability label. Record annotation rules, splits, data provenance, usage rights, and version. Keep the release evaluation set separate from the tuning set. Define slices based on the actual corpus and include denied access, revocation, stale sources, conflicting evidence, prompt injection, and missing evidence where applicable.

## Retrieval

- Define the unit of relevance and deduplication rules. Use ground truth valid for the access scope and snapshot. Compute Recall@k as the number of distinct relevant units in the top k divided by the number of units labeled relevant. Specify how to handle queries with zero relevant labels and unlabeled items.
- Compute nDCG@k as DCG@k divided by ideal DCG@k on the same ground truth. Define relevance grades, gain and discount functions, tie-breaking, handling of zero ideal DCG, and aggregation across queries and slices.
- Measure before or after individual stages when diagnosing ranking issues. Record the stage measured. Report unauthorized results separately, including those filtered out downstream.

## Answer quality if generation is used

| Measure | What the rubric must define |
| --- | --- |
| Groundedness | Label each claim that requires evidence as supported, unsupported, or contradicted using authorized evidence. Report coverage and the denominator. |
| Citation validity | For each citation, verify resolution, version and span, permissions, and whether the source supports the claim. Report missing required citations separately so sparse citation does not inflate scores. |
| Answer quality | Check whether the answer addresses the request, is factually correct, covers the necessary points, and is useful for the journey. Define how to score partial answers. |
| No-answer behavior | Compare behavior with answerability labels. Report answers given without sufficient evidence and incorrect abstentions on answerable queries. |

If using an automated judge, record the model, version, prompt, and rubric. Compare its ratings with a human-scored sample. Keep evaluation data within authorized boundaries.

## Reporting

Run the baseline and candidate with the same protocol, data, and access scope where possible. If the corpus changes intentionally, record each snapshot, changes to ground truth, and limits on comparability. Report pipeline versions, settings, sample sizes, metrics by slice, variability where available, authorization failures, and unmeasured metrics. Use approved [quality attributes](../product/quality-attributes.md) as release gates.
