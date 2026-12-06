All 5 stress test scenarios, 3 catalogs, 40 logged datasets per scenario, catalog and size from the default logging policy. Near targets: same as logging, slightly different, more personalized. Far targets: pushes sponsored, much greedier. Rewards only. Truth from 100,000 sessions per policy, catalog and world (its standard error is at most 0.39% of the true value). A large error is one above 10% of the true value.

± is a standard error from 200 bootstrap resamples of the logged datasets (each dataset keeps all its targets). It doesn't include the variation between catalogs, and with 3 catalogs that variation is not well measured.

## How often each estimator's error is large

| Estimator | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| IPS | 2% of 1800 | 0% of 1800 | 96% of 1200 | 94% of 1200 |
| SNIPS | 1% of 1800 | 0% of 1800 | 94% of 1200 | 90% of 1200 |
| PDIS | 0% of 1800 | 0% of 1800 | 81% of 1200 | 71% of 1200 |
| SNPDIS | 0% of 1800 | 0% of 1800 | 73% of 1200 | 61% of 1200 |
| Direct | 1% of 1800 | 0% of 1800 | 33% of 1200 | 30% of 1200 |
| DR | 0% of 1800 | 0% of 1800 | 63% of 1200 | 52% of 1200 |

## AUC of each signal

0.5 means the signal is no better than a coin; 1 means it ranks every large error above every other case. n/a means the estimator's error was never or always large in that group.

### SNPDIS

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | 0.69 ± 0.14 | n/a | 0.78 ± 0.02 | 0.76 ± 0.02 |
| spread of weighted estimators and DR | 0.64 ± 0.12 | n/a | 0.49 ± 0.02 | 0.52 ± 0.02 |
| mean session weight (low warns) | 0.28 ± 0.11 | n/a | 0.43 ± 0.02 | 0.46 ± 0.02 |
| lowest step mean weight (low warns) | 0.43 ± 0.11 | n/a | 0.42 ± 0.02 | 0.47 ± 0.02 |
| ESS share of n (low warns) | 0.66 ± 0.13 | n/a | 0.58 ± 0.02 | 0.57 ± 0.02 |
| largest weight's share | 0.65 ± 0.14 | n/a | 0.57 ± 0.02 | 0.56 ± 0.02 |
| score test statistic | 0.40 ± 0.16 | n/a | 0.50 ± 0.02 | 0.48 ± 0.02 |

### DR

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | 0.56 ± 0.13 | n/a | 0.62 ± 0.01 | 0.63 ± 0.02 |
| spread of weighted estimators and DR | 0.55 ± 0.08 | n/a | 0.47 ± 0.02 | 0.52 ± 0.02 |
| mean session weight (low warns) | 0.34 ± 0.10 | n/a | 0.32 ± 0.02 | 0.31 ± 0.01 |
| lowest step mean weight (low warns) | 0.47 ± 0.13 | n/a | 0.34 ± 0.02 | 0.34 ± 0.02 |
| ESS share of n (low warns) | 0.60 ± 0.13 | n/a | 0.66 ± 0.02 | 0.67 ± 0.02 |
| largest weight's share | 0.60 ± 0.13 | n/a | 0.65 ± 0.02 | 0.67 ± 0.02 |
| score test statistic | 0.31 ± 0.15 | n/a | 0.52 ± 0.02 | 0.49 ± 0.02 |

### Direct

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | 0.69 ± 0.09 | n/a | 0.49 ± 0.02 | 0.56 ± 0.02 |
| spread of weighted estimators and DR | 0.64 ± 0.05 | n/a | 0.41 ± 0.02 | 0.39 ± 0.02 |
| mean session weight (low warns) | 0.32 ± 0.08 | n/a | 0.43 ± 0.02 | 0.40 ± 0.02 |
| lowest step mean weight (low warns) | 0.52 ± 0.10 | n/a | 0.41 ± 0.02 | 0.37 ± 0.02 |
| ESS share of n (low warns) | 0.65 ± 0.06 | n/a | 0.44 ± 0.02 | 0.45 ± 0.02 |
| largest weight's share | 0.65 ± 0.07 | n/a | 0.46 ± 0.02 | 0.46 ± 0.02 |
| score test statistic | 0.36 ± 0.08 | n/a | 0.53 ± 0.02 | 0.50 ± 0.02 |

### PDIS

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | 0.69 ± 0.14 | n/a | 0.65 ± 0.02 | 0.68 ± 0.02 |
| spread of weighted estimators and DR | 0.65 ± 0.11 | n/a | 0.58 ± 0.02 | 0.56 ± 0.02 |
| mean session weight (low warns) | 0.28 ± 0.11 | n/a | 0.57 ± 0.02 | 0.56 ± 0.02 |
| lowest step mean weight (low warns) | 0.39 ± 0.10 | n/a | 0.59 ± 0.02 | 0.57 ± 0.02 |
| ESS share of n (low warns) | 0.66 ± 0.16 | n/a | 0.49 ± 0.02 | 0.49 ± 0.02 |
| largest weight's share | 0.65 ± 0.16 | n/a | 0.49 ± 0.02 | 0.49 ± 0.02 |
| score test statistic | 0.44 ± 0.15 | n/a | 0.48 ± 0.02 | 0.51 ± 0.02 |

## Fixed thresholds

Caught: share of large errors the signal warns about. False alarms: share of the other cases it warns about. Each cell is caught / false alarms.

### SNPDIS

| Warn when | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap above 0.05 | 33% ± 23 / 1% ± 0 | n/a / 0% ± 0 | 92% ± 1 / 70% ± 2 | 92% ± 1 / 71% ± 2 |
| Direct vs SNPDIS gap above 0.1 | 11% ± 15 / 0% ± 0 | n/a / 0% ± 0 | 83% ± 1 / 44% ± 3 | 81% ± 1 / 44% ± 2 |
| Direct vs SNPDIS gap above 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 60% ± 2 / 20% ± 2 | 46% ± 2 / 17% ± 2 |
| spread of weighted estimators and DR above 0.1 | 11% ± 14 / 1% ± 0 | n/a / 0% ± 0 | 100% ± 0 / 99% ± 1 | 99% ± 0 / 99% ± 0 |
| spread of weighted estimators and DR above 0.25 | 11% ± 15 / 0% ± 0 | n/a / 0% ± 0 | 96% ± 1 / 95% ± 1 | 91% ± 1 / 91% ± 1 |
| spread of weighted estimators and DR above 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 81% ± 1 / 84% ± 2 | 69% ± 2 / 69% ± 2 |
| mean session weight below 0.9 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 76% ± 2 / 84% ± 2 | 71% ± 2 / 76% ± 2 |
| mean session weight below 0.7 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 55% ± 2 / 66% ± 3 | 41% ± 2 / 43% ± 2 |
| mean session weight below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 25% ± 1 / 28% ± 3 | 7% ± 1 / 8% ± 1 |
| lowest step mean weight below 0.9 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 88% ± 1 / 92% ± 1 | 83% ± 1 / 88% ± 2 |
| lowest step mean weight below 0.7 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 62% ± 2 / 75% ± 3 | 47% ± 2 / 49% ± 2 |
| lowest step mean weight below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 27% ± 1 / 32% ± 3 | 8% ± 1 / 9% ± 1 |
| ESS share of n below 0.5 | 22% ± 19 / 0% ± 0 | n/a / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.2 | 11% ± 15 / 0% ± 0 | n/a / 0% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.05 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 92% ± 1 / 89% ± 2 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.01 | 33% ± 24 / 7% ± 1 | n/a / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.05 | 11% ± 16 / 0% ± 0 | n/a / 0% ± 0 | 98% ± 1 / 95% ± 1 | 91% ± 1 / 86% ± 2 |
| largest weight's share above 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 44% ± 2 / 34% ± 3 | 30% ± 2 / 22% ± 2 |
| score test statistic above 7.81473 | 0% ± 0 / 4% ± 1 | n/a / 6% ± 1 | 3% ± 1 / 5% ± 1 | 7% ± 1 / 5% ± 1 |

### DR

| Warn when | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap above 0.05 | 12% ± 20 / 1% ± 0 | n/a / 0% ± 0 | 87% ± 1 / 84% ± 2 | 85% ± 1 / 83% ± 2 |
| Direct vs SNPDIS gap above 0.1 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 76% ± 2 / 67% ± 2 | 71% ± 2 / 61% ± 2 |
| Direct vs SNPDIS gap above 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 57% ± 2 / 35% ± 2 | 47% ± 2 / 22% ± 2 |
| spread of weighted estimators and DR above 0.1 | 0% ± 0 / 1% ± 0 | n/a / 0% ± 0 | 99% ± 0 / 100% ± 0 | 98% ± 1 / 99% ± 0 |
| spread of weighted estimators and DR above 0.25 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 95% ± 1 / 97% ± 1 | 89% ± 1 / 93% ± 1 |
| spread of weighted estimators and DR above 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 80% ± 1 / 87% ± 2 | 67% ± 2 / 72% ± 2 |
| mean session weight below 0.9 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 70% ± 2 / 93% ± 1 | 60% ± 2 / 87% ± 1 |
| mean session weight below 0.7 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 49% ± 2 / 74% ± 2 | 31% ± 2 / 53% ± 2 |
| mean session weight below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 20% ± 1 / 36% ± 2 | 6% ± 1 / 9% ± 1 |
| lowest step mean weight below 0.9 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 85% ± 1 / 97% ± 1 | 76% ± 2 / 94% ± 1 |
| lowest step mean weight below 0.7 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 58% ± 2 / 79% ± 2 | 37% ± 2 / 58% ± 2 |
| lowest step mean weight below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 22% ± 2 / 39% ± 2 | 7% ± 1 / 11% ± 1 |
| ESS share of n below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.05 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 93% ± 1 / 89% ± 2 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.01 | 12% ± 18 / 7% ± 1 | n/a / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.05 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 97% ± 1 / 97% ± 1 | 91% ± 1 / 86% ± 1 |
| largest weight's share above 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 49% ± 2 / 29% ± 2 | 40% ± 2 / 14% ± 1 |
| score test statistic above 7.81473 | 0% ± 0 / 4% ± 1 | n/a / 6% ± 1 | 4% ± 1 / 5% ± 1 | 7% ± 1 / 6% ± 1 |

### Direct

| Warn when | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap above 0.05 | 0% ± 0 / 1% ± 0 | n/a / 0% ± 0 | 85% ± 2 / 86% ± 1 | 84% ± 2 / 84% ± 1 |
| Direct vs SNPDIS gap above 0.1 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 69% ± 2 / 74% ± 2 | 66% ± 3 / 67% ± 2 |
| Direct vs SNPDIS gap above 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 47% ± 2 / 50% ± 2 | 43% ± 2 / 31% ± 2 |
| spread of weighted estimators and DR above 0.1 | 0% ± 0 / 1% ± 0 | n/a / 0% ± 0 | 100% ± 0 / 99% ± 0 | 98% ± 1 / 99% ± 0 |
| spread of weighted estimators and DR above 0.25 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 95% ± 1 / 96% ± 1 | 88% ± 2 / 93% ± 1 |
| spread of weighted estimators and DR above 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 79% ± 2 / 84% ± 1 | 62% ± 2 / 72% ± 1 |
| mean session weight below 0.9 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 78% ± 2 / 78% ± 1 | 66% ± 2 / 75% ± 1 |
| mean session weight below 0.7 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 53% ± 3 / 61% ± 2 | 30% ± 2 / 46% ± 2 |
| mean session weight below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 16% ± 2 / 31% ± 2 | 2% ± 1 / 10% ± 1 |
| lowest step mean weight below 0.9 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 89% ± 2 / 89% ± 1 | 79% ± 2 / 87% ± 1 |
| lowest step mean weight below 0.7 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 59% ± 2 / 69% ± 2 | 36% ± 3 / 53% ± 2 |
| lowest step mean weight below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 17% ± 2 / 34% ± 2 | 2% ± 1 / 12% ± 1 |
| ESS share of n below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.05 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 86% ± 2 / 94% ± 1 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.01 | 17% ± 10 / 7% ± 1 | n/a / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.05 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 95% ± 1 / 98% ± 0 | 88% ± 2 / 89% ± 1 |
| largest weight's share above 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 39% ± 2 / 42% ± 2 | 24% ± 2 / 28% ± 2 |
| score test statistic above 7.81473 | 0% ± 0 / 4% ± 1 | n/a / 6% ± 1 | 4% ± 1 / 4% ± 1 | 5% ± 2 / 7% ± 1 |

## Score test on exact probabilities

The logged probabilities are exact here, so the score test should fire on about 5% of datasets. It fired on 5.1% of 1200 datasets.

Finished in 3194 s with seed 4004.

Run on GitHub Actions (ubuntu-latest, Python 3.12.16, numpy 2.5.5) from commit a660f13 (tag `warning-signs-run-1`, [run 46834465520](https://github.com/anveshachuri/recarena/actions/runs/46834465520)) with seed 4004 (the default): `python -u -m recarena.warning_signs --catalogs 3 --sizes 1000 5000 --repeats 40 --truth 100000 --workers 4 --output out/warning_signs.md`
