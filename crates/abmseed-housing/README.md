# abmseed-housing

A sample housing-market agent-based model built on
[abmseed-market](https://crates.io/crates/abmseed-market): regions,
households with income and savings, investors, developers, mortgages under
payment and loan-to-value limits, owner resales, bargaining, price
expectations and rate, demand and income scenarios.

```rust
use abmseed_housing::{ANNUAL_RATE, HousingConfig, HousingMarket};
use abmseed_market::scenario::{Path, Scenario};

let shock = Scenario::new("rate rise").with(ANNUAL_RATE, Path::constant(150).step(24, 250));
let mut model = HousingMarket::new(HousingConfig::default(), shock, 1).unwrap();
model.run(60).unwrap();
let last = model.observations().last().unwrap();
println!("centre index: {}", last.regions[0].index);
```

The `calibration` module maps named parameters onto the configuration,
produces per-period series in the shape of public statistics, and imports
Japan's MLIT transaction-price CSV, for use with `abmseed-calibration`.
The defaults are illustrative, not a calibrated forecast of any real market.
The model is also available from Python as `abmseed.housing`. Documentation:
[docs/housing-model.md](https://github.com/kent-tokyo/abmseed/blob/main/docs/housing-model.md).
Licensed under MIT or Apache-2.0.
