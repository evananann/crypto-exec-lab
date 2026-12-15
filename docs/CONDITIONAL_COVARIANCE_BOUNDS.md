# Conditional inference and evidence budget

The [five-comparison bootstrap diagnostic](FIVE_CONTRAST_BOOTSTRAP_DIAGNOSTIC.md)
showed substantial undercoverage under persistent synthetic shocks. This separate
method-development experiment asks whether explicit covariance bounds give a
conservative alternative, and how much evidence that alternative requires.

The result is a **conditional mathematical guarantee**, with a fixed synthetic
check. It does not establish these assumptions for real market data. Existing
bootstrap engines, case plans, private-case row limits and historical decisions
remain unchanged. The new method is not attached retrospectively to any case.

## Mathematical contract

For each of the five comparisons, let X_t be its paired net utility in bps on the
fixed full opportunity calendar. Assume, uniformly over that calendar:

- Var(X_t) <= v.
- |Cov(X_t, X_(t+k))| <= v rho^k for every positive lag k, with 0 <= rho < 1.
- The target is the calendar-average expectation, not necessarily a constant
  stationary mean. Cross-comparison independence is unnecessary.

For n opportunities the exact covariance expansion gives

```
Var(mean X) <= v/n^2 * [n + 2 sum_{k=1}^{n-1} (n-k) rho^k]
            <= V_n = min(v, v*(1+rho)/((1-rho)*n)).
```

Chebyshev's inequality and a union bound over m=5 comparisons give simultaneous
coverage at least 1-alpha using radius `r = sqrt(m*V_n/alpha)`. Each interval is
centered on its own observed paired mean. One unknown mean withholds the whole
family. Numerical radii and endpoints round outward.

For a design calculation only, additionally assume every target average exceeds
the fixed hurdle h by at least a declared gap g. A second union bound gives

```
P(all five lower bounds > h) >= 1 - m*V_n/(g-r)^2, provided g > r.
```

Consequently the sufficient design condition for joint detection at least power
is `g >= sqrt(m*V_n/alpha) + sqrt(m*V_n/(1-power))`. This is a conservative
finite-sample bound, conditional on population assumptions and a future effect.
The design calculation uses exact rational arithmetic, including the radical
inequality and the smallest satisfying integer n; it does not estimate variance
or dependence from outcomes. The theorem uses the mathematical radius; displayed
intervals additionally include outward numerical rounding.

The geometric factor `(1+rho)/(1-rho)` is an upper variance inflation, **not**
measured effective sample size. Rho is specified per opportunity-grid step.
Changing the grid does not establish a new valid covariance assumption.

## Fixed design example

Run from the repository root:

```bash
.venv/bin/python -m research.bot.dependence_bound \
  --request research/bot/examples/covariance-bound-plan.json
```

The illustrative assumptions are v=0.5 bps squared, rho=0.8, a 0.25 bps gap above
h=0, family alpha=0.05 and joint detection power=0.80. All three fixed variance
stresses are reported; none is selected based on a favorable result.

| Variance multiplier | Required opportunities | Opportunity hours on a 10-second grid |
|---|---:|---:|
| 1 | 16,200 | 45 |
| 2 | 32,400 | 90 |
| 4 | 64,800 | 180 |

This is not a promise that 45 hours of market data will suffice. Training,
warm-up, outages, clock qualification and final label completion add requirements.
The private-case 1,000-row protocol limit remains in force; these theoretical
budgets cannot be enrolled through that protocol. A future larger experiment
requires its own reviewed protocol and qualified acquisition. No outcome-based
extension, optional-stopping rule, enrollment or deployment is authorized here.

## Fixed known-truth experiment

The [recipe](../research/bot/examples/covariance-bound-experiment.json) is hashed
in the generator. It fixes 100 trials in each of 12 conditions: three truth
scenarios, actual persistence 0 or 0.8, and n=120 or 16,200. The covariance bound
supplied to the method stays at rho=0.8 in every condition. This is new method
development after the inspected bootstrap failure, not a financial holdout.

Each utility has common and individual stationary Rademacher shocks, each scaled
by one half. All five utility contrasts have variance 0.5 and lag-k covariance
0.5*rho_actual^k by construction. Transition flips preserve the stationary
initial law and prefix causality. The five claims share shocks and linear
identities; the procedure does not assume independence across them. A fresh seed
stream is checked against the earlier diagnostic. Prefix lengths and scenarios
share streams, so cells must not be pooled as independent experiments.

[Results and complete trial trace](../reports/covariance_bound_method_v1/README.md):
all 12 conditions have 100/100 joint coverage and no false positive claims. For
the positive family, n=120 has 0/100 full-family detections; n=16,200 has 100/100.
False-positive frequency is N/A when every null is false. Zero observed errors
retain a nonzero Monte Carlo uncertainty interval. The experiment verifies
behavior in its chosen simulator; the mathematical argument supplies the
conditional guarantee. Neither proves the assumptions hold in markets.

```bash
.venv/bin/python -m research.bot.covariance_bound_experiment verify \
  --out reports/covariance_bound_method_v1
.venv/bin/python -m unittest tests.test_dependence_bound \
  tests.test_covariance_bound_experiment -v
```

Verification recomputes all 1,200 rows, aggregate rates, Markdown and HTML, and
checks source/recipe/runtime bindings. Replacing checksums alone cannot validate
edited results. The published numerical runtime is recorded in result.json; a
different NumPy runtime blocks exact publication verification. Export a complete
new version-labelled bundle outside the publication to compare runtimes.

## Research decision and next evidence gate

**DO_NOT_DEPLOY.** This closes the conditional mathematics and fixed method-test
step, not the economic hypothesis. Do not claim a positive market result, proved
population covariance bounds, qualified power or validated target fills.

Before using this method for a formal economic decision, justify uniform variance
and covariance bounds independently of the test outcomes, register a feasible
fixed calendar and effect target, obtain fresh qualified measurements, and
validate execution on the intended instrument. If defensible bounds cannot be
provided, this method cannot issue an unconditional conclusion. Host qualification
and target execution remain separate gates; additional synthetic reports cannot
replace them.
