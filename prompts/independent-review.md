# Review a change independently

Use the diff and comparison base, change ID, approved spec, and implementation evidence as inputs. Read `AGENTS.md` and the [code review rule](../rules/code-review.md). Keep the review read-only except for authorized verification actions.

1. Read the spec before drawing conclusions from the implementer's notes. Identify behavior changes, compatibility, existing data, failure and retry cases, and access boundaries to verify.
2. Inspect the diff and actual execution paths. For affected RAG components, review lineage, updates, deletion, reindexing, access control before retrieval, prompt injection, citations, abstention, and evaluation evidence.
3. Run appropriate checks independently when the environment and authorization allow. Record observed results, assumptions, and coverage gaps.
4. Return findings by severity with file and line, triggering conditions, impact, and a way to fix or verify them. Identify blockers and review status. Record verification limits even if there are no findings.
