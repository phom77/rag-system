# RAG retrieval

Applies to changes in candidate selection, filtering, ranking, reranking, caching, or context selection.

- Apply [security and privacy](security-privacy.md) before retrieval. For restricted data, verify that unauthorized candidates cannot reach rerankers, models, or shared caches.
- Compare options using representative queries and corpora. For ranked retrieval, record the unit of relevance, deduplication rules, k, filters, and snapshot. Measure Recall@k and nDCG according to the [evaluation plan](../docs/rag/evaluation-plan.md).
- Verify empty results, stale versions, access revocation, and dependency failures against the approved policy. Preserve source, version, and chunk lineage for selected results. [Retrieval and citations](../docs/rag/retrieval-citations.md)
