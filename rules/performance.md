# Performance

Applies to changes that can affect latency, throughput, resource use, or cost.

- Measure the baseline and candidate on the same approved representative workload and snapshot. Record corpus size, concurrency, settings, cache state, and run count.
- Report units, relevant percentiles or distributions, differences, and quality effects. If reducing context or top-k or adding a cache, check for regressions in quality, freshness, and authorization.
- Compare with approved budgets where available. Mark unknown thresholds as `TBD` and list unrun measurements. [Quality attributes](../docs/product/quality-attributes.md)
