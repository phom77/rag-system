# Frontend

Applies to user-facing surfaces and client state.

- Define applicable loading, empty, error, and access-denied states. When switching users, sources, or tenants, verify that stale results do not appear in the new context.
- Render model or document text according to the content safety policy. Check unexpected content and source links through the actual user flow.
- Run the affected flow in the agreed environments. For asynchronous results, check out-of-order responses and how stale results are canceled or ignored.
