# abmseed-calibration

Model-independent calibration and sensitivity analysis for
[abmseed](https://github.com/kent-tokyo/abmseed) and any other simulation.

- `morris`: Morris elementary-effects screening.
- `sobol`, `SobolDesign`, `sobol_from_outputs`: first-order and total Sobol
  indices with bootstrap intervals; matches `scipy.stats.sobol_indices`.
- `abc_smc`: approximate Bayesian computation with sequential Monte Carlo.
- `calibrate`: Latin hypercube search followed by compass pattern search.
- `TargetSet`: observed time series (long CSV) and a scale-free loss.

```rust
use abmseed_calibration::{Parameter, ParameterSpace, sobol};

let space = ParameterSpace::new(vec![
    Parameter::new("a", 0.0, 1.0),
    Parameter::new("b", 0.0, 1.0),
]).unwrap();
let indices = sobol(&space, 1024, 0, 7, |x| vec![x[0] + 2.0 * x[1]]).unwrap();
assert!(indices[1].first > indices[0].first);
```

Evaluations run through `abmseed_core::sweep`; the `parallel` feature runs them on
Rayon threads with identical results. The same functions are available from
Python as `abmseed.calibration`. `ols`, `logit` and `partial_correlation`
summarize experiment results (`abmseed.regression` in Python). Documentation:
[docs/calibration.md](https://github.com/kent-tokyo/abmseed/blob/main/docs/calibration.md).
Licensed under MIT or Apache-2.0.
