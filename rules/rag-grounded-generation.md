# RAG grounded generation and citations

Applies when the product generates content from source material.

- Separate system instructions from retrieved evidence. Verify that instructions embedded in documents cannot change permissions, policy, tool use, or data boundaries.
- For claims that require evidence, verify that citations resolve to the correct source, version, and span, that the user can access the source, and that the excerpt supports the claim.
- Test missing, partial, or conflicting evidence, invalidated citations, and system failures. Evaluate hallucinations and no-answer behavior against the [grounded answer policy](../docs/rag/grounded-answer-policy.md).
