# Retrieval and citations

Baseline implemented with `corpus_id` + `is_current=true` scoped OpenSearch kNN retrieval and verified `[C1]` source/revision/page/line citations; see `vector-retrieval` and `grounded-question-answering` in [openspec/specs/](../../openspec/specs/). Hybrid lexical+kNN retrieval, reranking, and multi-user ACL filtering remain `UNDECIDED`.

- Establish access scope before retrieval using an authenticated identity or an approved public-source policy. Document where filtering is enforced and test the path through the index, reranker, cache, and resolver. Preserve lineage throughout.
- Record the query flow, unit of relevance, deduplication, freshness, authorization, and fallback behavior. Compare retrieval strategies on representative corpora and queries using the [evaluation plan](evaluation-plan.md).
- When citing sources, map each claim to the source ID, version, and location or excerpt. The resolver checks permissions when a citation is opened. Handle unavailable citations according to the source update and deletion policy. Avoid substituting different evidence for the original citation.
- Check empty results, conflicting evidence, ACL changes, stale sources, and dependency failures. For generation, specify observable behavior using the [grounded answer policy](grounded-answer-policy.md).
