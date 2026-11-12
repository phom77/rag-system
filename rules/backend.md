# Backend

Applies to server-side processing, background jobs, or side effects.

- Validate inputs at trust boundaries. When access control applies, derive identity from authenticated context. Check normal flows, invalid inputs, and dependency failures that affect the contract.
- For operations that can be retried or run concurrently, define idempotency, concurrent update behavior, and the result of partial failure. Verify with replay or controlled failures in an authorized environment.
- For external calls, specify timeouts, safe retry conditions, and error reporting. Verify that retries do not duplicate side effects.
