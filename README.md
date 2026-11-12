# RAG repository foundation

This repository supports product discovery and development through approved RAG changes. Read [AGENTS.md](AGENTS.md) for the shared contract and task-specific rules. See [coding agent compatibility](docs/agent-compatibility.md) to check how your client loads the instructions.

## Start discovery

1. Use the [discovery prompt](prompts/discover-product.md) to identify use cases, corpora you have permission to use, and expected behavior when evidence is missing.
2. Record findings in the [PRD](docs/product/prd.md), [user journeys](docs/product/user-journeys.md), [acceptance criteria](docs/product/acceptance-criteria.md), and [quality attributes](docs/product/quality-attributes.md).
3. Use the [engineering overview](docs/engineering/overview.md) to present open decisions. Follow the [OpenSpec workflow](docs/engineering/openspec-workflow.md) for approved changes.

## Reusable prompts

- [Check the foundation](prompts/check-bootstrap.md)
- [Discover the product](prompts/discover-product.md)
- [Implement an approved change](prompts/implement-approved-change.md)
- [Review a change independently](prompts/independent-review.md)
- [Resume a session](prompts/resume-session.md)
