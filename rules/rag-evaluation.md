# RAG evaluation

Applies to changes in the corpus, retrieval, prompts, models, or any stage that can affect RAG quality.

- Run baseline and candidate evaluations with the same versioned queries, snapshot, access scope, and protocol. Record pipeline versions, configuration, and intentional corpus changes. If the corpus changes, record the snapshots and use comparable queries and labels or explain the limits on comparison.
- Report Recall@k and nDCG for ranked retrieval. For generation, report groundedness, citation validity, answer quality, and no-answer quality. Document denominators, exclusions, and slices that regressed.
- Record unauthorized disclosure as a security finding even if aggregate metrics improve. Use approved thresholds and report metrics that were not measured. [Evaluation plan](../docs/rag/evaluation-plan.md)
