# Independent IPS's reward bias in one-step sessions (issue #38)

Default world with one-step sessions: catalog of 50 items, one catalog (seed 0), logging policy at temperature 1. For each slate size, 1,000,000 simulated users in 20 batches, and one slate per user from the logging policy and from each target, for the same users. No importance weights are used to find the bias: independent IPS's expected value is the sum over slots j and items i of the target's chance of item i in slot j times the logging policy's mean reward in slot j given item i there, and the truth uses the target's own mean. See the module docstring for the formulas.

Bias, truth and CascadePDIS's gap are shares of the true value, with standard errors from the spread across batches. CascadePDIS's gap should be zero, since it is unbiased here, so it checks the code. The per-session standard deviations are exact given the users and slates drawn (they average over looks and clicks), and the RMSE columns combine them with the bias for that many logged sessions. "Sessions where it falls behind" is the number of logged sessions above which independent IPS's RMSE is larger than CascadePDIS's, i.e. where its bias outweighs the variance it saves. When the bias isn't resolved (under 3 standard errors) it is a lower bound, computed with the bias plus 2 standard errors.

Costs need no table: a slot adds cost only if its own item is sponsored, so the logging policy's mean cost in slot j given item i there is the same as the target's, and the bias is exactly zero (#37 and the tests check this by simulation).

The targets are the logging policy at temperatures 0.25, 0.1, 0.05 (issue #57). The share of each one's probability held by its slate size minus one most likely items, in the same order: slates of 2: 8.2%, 22.2%, 41.4%; slates of 3: 16.0%, 41.8%, 73.7%; slates of 5: 27.6%, 60.3%, 88.3%.

## Slates of 2

| Target policy | True value | IndependentIPS bias | CascadePDIS gap (check) | sd per session, IndependentIPS / CascadePDIS | RMSE at 1,000, IIPS / Cascade | RMSE at 5,000, IIPS / Cascade | Sessions where it falls behind |
|---|---:|---:|---:|---:|---:|---:|---:|
| temperature 0.25 | 0.1604 ± 0.0001 | -0.05% ± 0.05 | -0.15% ± 0.09 | 2.63 / 2.88 | 8.3% / 9.1% | 3.7% / 4.1% | over 544,942 |
| temperature 0.1 | 0.1939 ± 0.0001 | -0.20% ± 0.07 | -0.27% ± 0.20 | 4.18 / 6.35 | 13.2% / 20.1% | 5.9% / 9.0% | over 2,082,276 |
| temperature 0.05 | 0.2095 ± 0.0001 | -0.37% ± 0.09 | +0.05% ± 0.46 | 6.12 / 14.58 | 19.4% / 46.1% | 8.7% / 20.6% | 12,866,186 |

## Slates of 3

| Target policy | True value | IndependentIPS bias | CascadePDIS gap (check) | sd per session, IndependentIPS / CascadePDIS | RMSE at 1,000, IIPS / Cascade | RMSE at 5,000, IIPS / Cascade | Sessions where it falls behind |
|---|---:|---:|---:|---:|---:|---:|---:|
| temperature 0.25 | 0.1972 ± 0.0001 | -0.16% ± 0.04 | -0.23% ± 0.08 | 2.32 / 2.76 | 7.3% / 8.7% | 3.3% / 3.9% | 876,721 |
| temperature 0.1 | 0.2380 ± 0.0001 | -0.36% ± 0.05 | -0.48% ± 0.22 | 3.67 / 8.28 | 11.6% / 26.2% | 5.2% / 11.7% | 4,345,687 |
| temperature 0.05 | 0.2566 ± 0.0000 | -0.62% ± 0.06 | -0.95% ± 0.58 | 5.27 / 25.38 | 16.7% / 80.3% | 7.5% / 35.9% | 15,812,913 |

## Slates of 5

| Target policy | True value | IndependentIPS bias | CascadePDIS gap (check) | sd per session, IndependentIPS / CascadePDIS | RMSE at 1,000, IIPS / Cascade | RMSE at 5,000, IIPS / Cascade | Sessions where it falls behind |
|---|---:|---:|---:|---:|---:|---:|---:|
| temperature 0.25 | 0.2364 ± 0.0001 | -0.14% ± 0.03 | -0.05% ± 0.12 | 2.07 / 2.85 | 6.5% / 9.0% | 2.9% / 4.0% | 1,962,979 |
| temperature 0.1 | 0.2846 ± 0.0000 | -0.44% ± 0.05 | +0.15% ± 0.40 | 3.24 / 16.63 | 10.2% / 52.6% | 4.6% / 23.5% | 13,582,208 |
| temperature 0.05 | 0.3051 ± 0.0000 | -0.74% ± 0.08 | +1.11% ± 1.42 | 4.62 / 88.40 | 14.6% / 279.5% | 6.6% / 125.0% | 143,055,837 |

Command: `python -m recarena.independent_ips_bias --slate-sizes 2 3 5 --users 1000000 --batches 20 --seed 4004 --temperatures 0.25 0.1 0.05 --output results/independent_ips_peaked.md`

Seed 4004. Run time 63 s.
