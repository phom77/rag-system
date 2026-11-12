# RAG ingestion

Applies to changes in sources, connectors, parsing, chunking, or the index lifecycle.

- Trace retrievable records to their source ID, source version, chunk ID and location, and processing configuration. If using embeddings, record the model and version and the compatible index version.
- Verify replay of the same version, content and permission updates, source deletion, and partial reindex failure. Serve only eligible versions and ensure rollback respects the current deletion and access policies.
- Verify source permissions before collecting data. For untrusted documents, define input limits and how to isolate invalid documents. [Corpus and ingestion](../docs/rag/corpus-ingestion.md)
