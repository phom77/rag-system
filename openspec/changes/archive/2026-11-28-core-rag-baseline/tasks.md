# Tasks

Use the [ingestion spec](specs/document-ingestion/spec.md), [question-answering spec](specs/grounded-question-answering/spec.md), and [design](design.md). Record commands, inputs, and observed results at each checkpoint. If a required check fails, resolve it before starting dependent work. Return a material scope change or a new decision to the approver.

## Checkpoint 0 — Approve the baseline

Before implementing, record the approved change revision, scope, and side effects in the [proposal](proposal.md). Confirm the entry point, initial file format and limits, allowed corpus, application stack, and persistence and access boundary. For the operator-managed Kaggle and ngrok setup, agree on the embedding and LLM model IDs and revisions, expected vector dimension, API contracts, HTTPS routes, authentication, synthetic data transfer, and spending limit. Record how to supply secrets at runtime. Link the approval evidence and rationale. Until this checkpoint is approved, the plan remains a draft.

## 1. Establish the development baseline

- [ ] 1.1 Record the approved decisions and fixture manifest. Verify that the manifest identifies document revisions, permitted scope, questions, expected evidence, and answerability labels, including a separate out-of-scope fixture.
- [ ] 1.2 Add the minimal approved runtime and verification entry points. Verify that a clean development environment can run the documented setup and start commands.
- [ ] 1.3 Add independent runtime configuration for the embedding and LLM routes. Verify HTTPS URL and credential validation, bounded timeouts, and that configuration errors redact credentials and payloads.
- [ ] 1.4 Run an authorized smoke test against the operator-provided ngrok routes with synthetic inputs. Verify that the embedding route returns a finite vector of the expected dimension, the LLM route returns a response in the agreed format, and both routes reject unauthenticated requests. Document how the operator can replace a stale endpoint URL.

## 2. Ingest and publish passages

- [ ] 2.1 Validate and extract text from the first supported format. Verify one accepted file and rejection of unsupported, invalid, oversized, and textless input.
- [ ] 2.2 Split extracted text into passages and carry document ID, revision, and source location. Verify that a passage from a multi-passage file resolves to the exact submitted revision and location.
- [ ] 2.3 Embed authorized passages through the configured route and record the approved model revision and dimension. Verify response validation and that a timeout or invalid vector fails ingestion.
- [ ] 2.4 Publish passages and vectors in the approved index. Verify that replaying a revision produces no duplicate searchable passages and that a forced mid-ingestion failure exposes no partial result.
- [ ] 2.5 Wire file submission and its outcome into the approved entry point. Run the documented submission path and verify the success and failure outcomes presented to the operator.

**Checkpoint 1 — Ingestion ready.** Both authenticated inference routes pass the smoke check. A supported file reaches the index through the real entry point. Rejected files, failed embedding, and partial writes contribute no searchable passages. Replay and source resolution checks pass.

## 3. Retrieve evidence within scope

- [ ] 3.1 Establish the allowed corpus at the retrieval boundary. Verify that an unresolved or denied scope stops before any query embedding or retrieval and that a stronger out-of-scope match is excluded.
- [ ] 3.2 Embed allowed questions through the configured route. Verify compatibility with the indexed embedding model revision and dimensions and that timeout or mismatch stops ranking with an error.
- [ ] 3.3 Implement vector ranking within the authorized corpus. Run labeled questions against the indexed fixtures and verify that the expected passage appears in the retrieved set with its lineage intact.
- [ ] 3.4 Record the retrieval baseline. Verify that the report lists corpus and query revisions, scope, k, ranking settings, embedding model revision and dimension, Recall@k and nDCG@k, denominators, and treatment of queries with no relevant labels.

**Checkpoint 2 — Retrieval ready.** Labeled evidence is retrievable, the isolation checks pass, and retrieval measurements can be repeated on the same snapshot.

## 4. Generate and verify grounded answers

- [ ] 4.1 Connect the LLM route and pass only the question and selected evidence as untrusted context. Verify a representative response through the actual Kaggle and ngrok path and a fixture where a passage attempts to change instructions or scope.
- [ ] 4.2 Implement answer and no-answer handling for supported, missing, partial, and conflicting evidence. Verify each outcome with labeled fixtures, including that unsupported facts are omitted.
- [ ] 4.3 Validate citation references and resolve their document, revision, and location. Verify valid references, missing or fabricated references, and denial of references outside the allowed corpus.
- [ ] 4.4 Expose question answering at the approved entry point. Run the documented question path and verify that answer, no-answer, access error, and dependency failure are distinguishable. Include an unavailable or timed-out tunnel case.

**Checkpoint 3 — End-to-end answer ready.** An operator can submit a file, ask a supported question, and inspect its citation. Insufficient evidence, invalid citations, embedded instructions, and dependency errors pass their checks.

## 5. Reproduce the baseline and complete review

- [ ] 5.1 Run the documented flow on a clean synthetic verification corpus using both actual inference routes. Verify setup, submission, retrieval, answer, citation resolution, scoped reset, and repeat execution. Record model revisions, retrieval scores, human-scored answer correctness, groundedness, citation validity, abstention, and any checks that could not run.
- [ ] 5.2 Obtain an independent review of the diff and evidence against the two specs. Verify that required checks passed or have documented approval for exceptions, and that review blockers are resolved.

**Checkpoint 4 — Ready for closeout.** The end-to-end evidence and review are recorded. Release thresholds remain outside the baseline scope. Follow the [Definition of Done](../../../docs/engineering/definition-of-done.md) for closeout and obtain archive authorization where required.

## Workflow follow-up

- After the change meets the Definition of Done and archive is authorized, sync the approved delta specs and archive the change.
- Verify the current capability specs and the archived change location.
