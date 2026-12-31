# Independent IPS's reward bias in one-step sessions (issue #38)

Default world with one-step sessions: catalog of 50 items, one catalog (seed 0), logging policy at temperature 1. For each slate size, 1,000,000 simulated users in 20 batches, and one slate per user from the logging policy and from each target, for the same users. No importance weights are used to find the bias: independent IPS's expected value is the sum over slots j and items i of the target's chance of item i in slot j times the logging policy's mean reward in slot j given item i there, and the truth uses the target's own mean. See the module docstring for the formulas.

Bias, truth and CascadePDIS's gap are shares of the true value, with standard errors from the spread across batches. CascadePDIS's gap should be zero, since it is unbiased here, so it checks the code. The per-session standard deviations average over looks and clicks, but still depend on the users and slates drawn; their standard errors are from a jackknife over the batches. The RMSE columns combine them with the bias for that many logged sessions, and are as uncertain. "Sessions where it falls behind" is the number of logged sessions above which independent IPS's RMSE is larger than CascadePDIS's, i.e. where its bias outweighs the variance it saves. It is a range of 2 jackknife standard errors either way, rounded outward to two digits, or only its lower end when the bias isn't resolved (under 3 standard errors). "Too close to tell" means that the two standard deviations are within 2 standard errors of each other.

"From 10 sessions" marks a CascadePDIS standard deviation where the 10 largest of the 1,000,000 sessions give over 10% of the second moment. Sessions with even larger weights are then likely missing from the draw, so its standard error and the range can both be too small.

Costs need no table: a slot adds cost only if its own item is sponsored, so the logging policy's mean cost in slot j given item i there is the same as the target's, and the bias is exactly zero (#37 and the tests check this by simulation).

## Slates of 2

| Target policy | True value | IndependentIPS bias | CascadePDIS gap (check) | sd per session, IndependentIPS / CascadePDIS | RMSE at 1,000, IIPS / Cascade | RMSE at 5,000, IIPS / Cascade | Sessions where it falls behind |
|---|---:|---:|---:|---:|---:|---:|---:|
| same as logging | 0.1240 ± 0.0001 | +0.04% ± 0.05 | +0.02% ± 0.05 | 2.01 ± 0.00 / 2.01 ± 0.00 | 6.3% / 6.3% | 2.8% / 2.8% | too close to tell |
| slightly different | 0.1268 ± 0.0001 | +0.05% ± 0.05 | +0.04% ± 0.05 | 2.04 ± 0.00 / 2.04 ± 0.00 | 6.4% / 6.4% | 2.9% / 2.9% | over 2,900 |
| more personalized | 0.1241 ± 0.0001 | -0.07% ± 0.07 | -0.08% ± 0.06 | 2.00 ± 0.00 / 2.00 ± 0.00 | 6.3% / 6.3% | 2.8% / 2.8% | too close to tell |
| pushes sponsored | 0.1218 ± 0.0001 | +0.11% ± 0.07 | +0.09% ± 0.18 | 2.68 ± 0.00 / 3.04 ± 0.01 | 8.5% / 9.6% | 3.8% / 4.3% | over 350,000 |
| much greedier | 0.1604 ± 0.0001 | -0.01% ± 0.06 | +0.10% ± 0.12 | 2.64 ± 0.00 / 2.89 ± 0.00 | 8.3% / 9.1% | 3.7% / 4.1% | over 760,000 |
| pushes sponsored hard | 0.1194 ± 0.0001 | +0.08% ± 0.09 | +0.08% ± 0.36 | 4.21 ± 0.01 / 6.22 ± 0.03 | 13.3% / 19.7% | 5.9% / 8.8% | over 3,200,000 |
| ignores quality | 0.1094 ± 0.0001 | +0.03% ± 0.07 | +0.00% ± 0.07 | 1.87 ± 0.00 / 1.90 ± 0.00 | 5.9% / 6.0% | 2.7% / 2.7% | over 40,000 |
| prefers low quality | 0.0948 ± 0.0001 | +0.09% ± 0.07 | +0.05% ± 0.08 | 1.81 ± 0.00 / 1.92 ± 0.00 | 5.7% / 6.1% | 2.6% / 2.7% | over 83,000 |
| strongly prefers low quality | 0.0694 ± 0.0001 | +0.07% ± 0.08 | +0.06% ± 0.12 | 1.89 ± 0.00 / 2.33 ± 0.00 | 6.0% / 7.4% | 2.7% / 3.3% | over 320,000 |

## Slates of 3

| Target policy | True value | IndependentIPS bias | CascadePDIS gap (check) | sd per session, IndependentIPS / CascadePDIS | RMSE at 1,000, IIPS / Cascade | RMSE at 5,000, IIPS / Cascade | Sessions where it falls behind |
|---|---:|---:|---:|---:|---:|---:|---:|
| same as logging | 0.1526 ± 0.0000 | +0.08% ± 0.04 | +0.07% ± 0.05 | 1.76 ± 0.00 / 1.76 ± 0.00 | 5.6% / 5.6% | 2.5% / 2.5% | too close to tell |
| slightly different | 0.1563 ± 0.0000 | -0.06% ± 0.04 | -0.06% ± 0.05 | 1.78 ± 0.00 / 1.78 ± 0.00 | 5.6% / 5.6% | 2.5% / 2.5% | over 2,600 |
| more personalized | 0.1526 ± 0.0001 | +0.04% ± 0.04 | +0.03% ± 0.05 | 1.75 ± 0.00 / 1.75 ± 0.00 | 5.5% / 5.5% | 2.5% / 2.5% | too close to tell |
| pushes sponsored | 0.1500 ± 0.0001 | +0.01% ± 0.07 | +0.07% ± 0.11 | 2.35 ± 0.00 / 3.03 ± 0.01 | 7.4% / 9.6% | 3.3% / 4.3% | over 1,500,000 |
| much greedier | 0.1972 ± 0.0001 | -0.05% ± 0.05 | +0.06% ± 0.13 | 2.33 ± 0.00 / 2.77 ± 0.00 | 7.4% / 8.8% | 3.3% / 3.9% | over 920,000 |
| pushes sponsored hard | 0.1466 ± 0.0001 | +0.07% ± 0.09 | +0.20% ± 0.22 | 3.73 ± 0.00 / 8.49 ± 0.06 | 11.8% / 26.9% | 5.3% / 12.0% | over 10,000,000 |
| ignores quality | 0.1348 ± 0.0001 | +0.02% ± 0.06 | -0.01% ± 0.06 | 1.63 ± 0.00 / 1.68 ± 0.00 | 5.2% / 5.3% | 2.3% / 2.4% | over 84,000 |
| prefers low quality | 0.1169 ± 0.0001 | +0.12% ± 0.06 | +0.08% ± 0.06 | 1.57 ± 0.00 / 1.78 ± 0.00 | 5.0% / 5.6% | 2.2% / 2.5% | over 120,000 |
| strongly prefers low quality | 0.0857 ± 0.0001 | +0.16% ± 0.08 | +0.14% ± 0.13 | 1.64 ± 0.00 / 2.51 ± 0.00 | 5.2% / 7.9% | 2.3% / 3.6% | over 340,000 |

## Slates of 5

| Target policy | True value | IndependentIPS bias | CascadePDIS gap (check) | sd per session, IndependentIPS / CascadePDIS | RMSE at 1,000, IIPS / Cascade | RMSE at 5,000, IIPS / Cascade | Sessions where it falls behind |
|---|---:|---:|---:|---:|---:|---:|---:|
| same as logging | 0.1834 ± 0.0001 | +0.00% ± 0.04 | +0.01% ± 0.05 | 1.55 ± 0.00 / 1.55 ± 0.00 | 4.9% / 4.9% | 2.2% / 2.2% | too close to tell |
| slightly different | 0.1874 ± 0.0001 | +0.07% ± 0.04 | +0.09% ± 0.04 | 1.57 ± 0.00 / 1.58 ± 0.00 | 5.0% / 5.0% | 2.2% / 2.2% | over 5,600 |
| more personalized | 0.1834 ± 0.0001 | +0.02% ± 0.04 | +0.02% ± 0.04 | 1.55 ± 0.00 / 1.55 ± 0.00 | 4.9% / 4.9% | 2.2% / 2.2% | too close to tell |
| pushes sponsored | 0.1799 ± 0.0001 | +0.08% ± 0.05 | -0.00% ± 0.12 | 2.08 ± 0.00 / 3.30 ± 0.02 | 6.6% / 10.4% | 2.9% / 4.7% | over 2,100,000 |
| much greedier | 0.2363 ± 0.0001 | -0.05% ± 0.04 | +0.11% ± 0.10 | 2.07 ± 0.00 / 2.85 ± 0.01 | 6.5% / 9.0% | 2.9% / 4.0% | over 2,400,000 |
| pushes sponsored hard | 0.1753 ± 0.0001 | +0.01% ± 0.07 | -0.62% ± 0.50 | 3.31 ± 0.00 / 18.22 ± 0.83 (28% from 10 sessions) | 10.5% / 57.6% | 4.7% / 25.8% | over 120,000,000 |
| ignores quality | 0.1620 ± 0.0001 | +0.07% ± 0.05 | +0.05% ± 0.05 | 1.43 ± 0.00 / 1.51 ± 0.00 | 4.5% / 4.8% | 2.0% / 2.1% | over 86,000 |
| prefers low quality | 0.1408 ± 0.0001 | +0.11% ± 0.05 | +0.05% ± 0.06 | 1.37 ± 0.00 / 1.73 ± 0.00 | 4.3% / 5.5% | 1.9% / 2.4% | over 230,000 |
| strongly prefers low quality | 0.1037 ± 0.0000 | +0.10% ± 0.05 | -0.03% ± 0.14 | 1.44 ± 0.00 / 3.32 ± 0.02 | 4.5% / 10.5% | 2.0% / 4.7% | over 2,300,000 |

Command: `python -m recarena.independent_ips_bias --slate-sizes 2 3 5 --users 1000000 --batches 20 --seed 4004 --output results/independent_ips_bias.md`

Seed 4004. Run time 81 s.
