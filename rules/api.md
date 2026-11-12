# API

Applies to new or changed contracts between producers and consumers.

- Document inputs, outputs, errors, permissions, and compatibility with existing consumers. For pagination, specify ordering and behavior when data changes between pages.
- For retryable or streaming contracts, define idempotency, timeouts, cancellation, and the meaning of partial responses. Check that consumers handle failures and disconnections according to the spec.
- Verify the contract through the actual entry point. Breaking changes require approval evidence and a migration plan for affected consumers.
