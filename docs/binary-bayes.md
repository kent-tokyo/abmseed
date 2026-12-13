# Bayesian analysis of binary outcomes

`abmseed.binary_bayes.BinaryPosterior` analyzes an exchangeable series of
success/failure outcomes with a beta prior and Bernoulli likelihood. For example,
a success may mean an agent cooperated or a simulation met a specified target.
The implementation has no extra dependencies and is included in the Python wheel.

```python
from abmseed.binary_bayes import BinaryPosterior

prior = BinaryPosterior(1, 1)
posterior = prior.update(successes=8, failures=2)
print(posterior.mean())                 # 0.75
print(posterior.credible_interval())    # 95% equal-tailed interval
print(posterior.probability_above(.5))
print(posterior.predictive_interval(10))
```

Each update returns a new immutable value; `update_outcomes` takes actual bools,
not numbers. `combine` pools *disjoint* counts under identical priors, counting
the prior once. A caller must establish that samples do not overlap. `alpha`,
`beta`, `observations`, `successes` and `failures` expose the accumulated state.

## Available analyses

Posterior `mean`, `variance`, `standard_deviation`, `mode`, `density`,
`log_density`, `cdf`, `survival`, `quantile`, `credible_interval`,
`probability_above` and `probability_between` describe uncertainty about the
underlying probability. The mode is `None` if it is not unique. Equal-tailed
credible intervals are conditional on the model and prior; they are not frequentist
confidence intervals. `survival(x)` and `probability_above(x)` mean P(p > x).

`log_sequence_evidence` is the marginal probability of the observed particular
ordered sequence, on the log scale. `log_count_evidence` includes the binomial
coefficient and is the probability of the count in any order. Comparing evidence
across models only makes sense for the same observed data and sampling scheme.

The beta-binomial posterior predictive distribution describes a **future count**
of successes, integrating over uncertainty in the shared success probability.
Use `predictive_mean`, `predictive_variance`, `predictive_standard_deviation`,
`predictive_log_pmf`, `predictive_pmf`, `predictive_cdf`,
`predictive_survival`, `predictive_quantile` and `predictive_interval`.
The predictive CDF is P(K ≤ k), while its survival is P(K > k). Quantiles use
the smallest count whose CDF reaches the requested probability; endpoints map
to 0 and the number of trials. Discrete equal-tailed intervals generally have
coverage greater than their nominal probability. The posterior probability of
success and predictive mean are not causal effects or evidence of significance.

The model assumes conditionally independent Bernoulli outcomes with the same
latent probability. Observations from agents in a common simulation or across
time can be dependent; treating them as independent may make intervals too
narrow. Define the experimental unit and model dependence before using these
summaries. Prior choice also affects inference.

Prior parameters must be finite, positive and at least `1e-6`; their sum plus
observations may not exceed 100,000. Predictive distributions allow at most
1,000 trials. These bounds limit numerical work; they do not guarantee precision
in every extreme tail. Density may be infinite at endpoints for shape below one.
Values are computed in double precision. Incomplete-beta iteration raises
`ArithmeticError` if it fails to converge; very small probabilities may
underflow. No randomness or third-party library is required.
