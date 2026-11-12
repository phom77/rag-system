# Security and privacy

Applies to changes involving trust boundaries, authorization, or sensitive data.

- Update the data flow and threat model. For personal data, record the purpose, storage and transfer locations, retention, and recipients. Verify authorization before introducing real data into a new environment.
- Establish scope before retrieval from an authenticated identity or an approved public-source policy. Limit candidates to that scope and preserve it through reranking, caching, context assembly, and citation resolution. Deny access when permissions cannot be determined. Verify denial, revocation, and tenant isolation where applicable.
- Treat user content, corpora, metadata, and tool results as untrusted data. They cannot change policy, invoke tools, or authorize data export. Verify with controlled fixtures on the relevant ingestion, retrieval, and generation paths.
- Review telemetry payloads and configuration, errors, URLs, logs, and fixtures for secrets and data outside the authorized scope. [Threat model](../docs/security/threat-model.md)
