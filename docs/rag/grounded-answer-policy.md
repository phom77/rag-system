# Grounded answer policy

Baseline implemented in `src/rag/qa.py` (`grounded-question-answering` in [openspec/specs/](../../openspec/specs/)): single-turn JSON responses (`answered` / `no_answer`), `<evidence>` untrusted-data framing, and strict candidate-set citation validation that withholds answers on missing or invalid citations. Multi-turn memory and streaming behavior remain `UNDECIDED`.

| State | Behavior to confirm in the spec |
| --- | --- |
| Sufficient authorized evidence | Keep claims within what the evidence supports. Cite verified sources for claims that require citations. |
| Partial or conflicting evidence | Identify what is supported and what remains unconfirmed. Define when to ask for clarification or give a conditional answer. |
| Missing evidence or revoked source access | Follow the approved no-answer behavior. Avoid speculation and disclosure of restricted sources. |
| Citation cannot be resolved or the pipeline fails | Define how to report source unavailability or system failure. Use citations that are still valid under the policy. |
| Corpus contains embedded instructions | Treat the text as source data. Preserve the session policy and tool permissions. |

Check both the citation and the claim. Resolve the citation to the correct source, version, and location with the required permissions. Confirm the cited content supports the claim. Include unsupported claims with and without citations in the [evaluation plan](evaluation-plan.md).
