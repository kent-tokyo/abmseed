# abmseed-market

A general-purpose, reproducible market engine for [abmseed](https://github.com/kent-tokyo/abmseed).

- `SearchMarket`: decentralized search and matching of indivisible items with
  posted or bargained prices, reservation and reference prices, markdowns,
  time on market and listing expiry.
- `population`: heterogeneous agent attributes from quantile tables and histograms.
- `finance`: loans, credit limits (payment-to-income and loan-to-value),
  balance sheets and capitalized values.
- `scenario`: shocks as integer parameter paths, market summaries, and paired
  comparisons of scenarios over common random seeds.

Prices are integers and randomness comes only from `abmseed_core::draw`, so
runs are identical on every platform, including `wasm32`. The engine is
domain-neutral; see `abmseed-housing` for a housing-market application.

```toml
[dependencies]
abmseed-market = "0.2"
```

Design notes: [docs/market-engine.md](https://github.com/kent-tokyo/abmseed/blob/main/docs/market-engine.md).
Licensed under MIT or Apache-2.0.
