All 5 stress test scenarios, 6 catalogs, 30 logged datasets per scenario, catalog and size from the default logging policy. Near targets: same as logging, slightly different, more personalized. Far targets: pushes sponsored, much greedier. Rewards, then costs in the sections below. Truth from 100,000 sessions per policy, catalog and world (its standard error is at most 0.39% of the true value). A large error is one above 10% of the true value.

± is a standard error from 200 bootstrap resamples of the logged datasets (each dataset keeps all its targets). It doesn't include the variation between catalogs, and with 6 catalogs that variation is not well measured.

## How often each estimator's error is large

| Estimator | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| IPS | 2% of 2700 | 0% of 2700 | 96% of 1800 | 95% of 1800 |
| SNIPS | 1% of 2700 | 0% of 2700 | 92% of 1800 | 90% of 1800 |
| PDIS | 0% of 2700 | 0% of 2700 | 82% of 1800 | 70% of 1800 |
| SNPDIS | 0% of 2700 | 0% of 2700 | 73% of 1800 | 59% of 1800 |
| Direct | 0% of 2700 | 0% of 2700 | 30% of 1800 | 25% of 1800 |
| DR | 0% of 2700 | 0% of 2700 | 62% of 1800 | 50% of 1800 |

## AUC of each signal

0.5 means the signal is no better than a coin; 1 means it ranks every large error above every other case. n/a means the estimator's error was never or always large in that group.

### SNPDIS

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | 0.77 ± 0.12 | n/a | 0.82 ± 0.01 | 0.78 ± 0.01 |
| spread of weighted estimators and DR | 0.60 ± 0.09 | n/a | 0.53 ± 0.02 | 0.52 ± 0.01 |
| mean session weight (low warns) | 0.29 ± 0.08 | n/a | 0.48 ± 0.01 | 0.47 ± 0.01 |
| lowest step mean weight (low warns) | 0.55 ± 0.06 | n/a | 0.47 ± 0.01 | 0.47 ± 0.01 |
| ESS share of n (low warns) | 0.58 ± 0.09 | n/a | 0.53 ± 0.02 | 0.57 ± 0.01 |
| largest weight's share | 0.60 ± 0.09 | n/a | 0.52 ± 0.02 | 0.56 ± 0.01 |
| score test statistic | 0.54 ± 0.20 | n/a | 0.50 ± 0.02 | 0.50 ± 0.01 |

### DR

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | 0.75 ± 0.11 | 0.91 ± 0.01 | 0.66 ± 0.01 | 0.63 ± 0.01 |
| spread of weighted estimators and DR | 0.57 ± 0.08 | 1.00 ± 0.00 | 0.48 ± 0.01 | 0.50 ± 0.01 |
| mean session weight (low warns) | 0.38 ± 0.13 | 0.00 ± 0.00 | 0.33 ± 0.01 | 0.33 ± 0.01 |
| lowest step mean weight (low warns) | 0.54 ± 0.12 | 0.25 ± 0.00 | 0.35 ± 0.01 | 0.35 ± 0.01 |
| ESS share of n (low warns) | 0.57 ± 0.10 | 1.00 ± 0.00 | 0.65 ± 0.01 | 0.67 ± 0.01 |
| largest weight's share | 0.57 ± 0.10 | 1.00 ± 0.00 | 0.65 ± 0.01 | 0.66 ± 0.01 |
| score test statistic | 0.57 ± 0.18 | 0.69 ± 0.01 | 0.51 ± 0.01 | 0.53 ± 0.01 |

### Direct

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | 0.78 ± 0.02 | n/a | 0.49 ± 0.02 | 0.58 ± 0.01 |
| spread of weighted estimators and DR | 0.56 ± 0.09 | n/a | 0.43 ± 0.01 | 0.43 ± 0.02 |
| mean session weight (low warns) | 0.22 ± 0.04 | n/a | 0.44 ± 0.01 | 0.42 ± 0.01 |
| lowest step mean weight (low warns) | 0.47 ± 0.18 | n/a | 0.42 ± 0.01 | 0.41 ± 0.01 |
| ESS share of n (low warns) | 0.64 ± 0.11 | n/a | 0.45 ± 0.01 | 0.44 ± 0.02 |
| largest weight's share | 0.59 ± 0.11 | n/a | 0.47 ± 0.01 | 0.46 ± 0.02 |
| score test statistic | 0.47 ± 0.13 | n/a | 0.51 ± 0.02 | 0.50 ± 0.02 |

### PDIS

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | 0.77 ± 0.10 | n/a | 0.69 ± 0.01 | 0.69 ± 0.01 |
| spread of weighted estimators and DR | 0.56 ± 0.08 | n/a | 0.60 ± 0.02 | 0.57 ± 0.01 |
| mean session weight (low warns) | 0.28 ± 0.09 | n/a | 0.59 ± 0.02 | 0.58 ± 0.01 |
| lowest step mean weight (low warns) | 0.47 ± 0.08 | n/a | 0.60 ± 0.02 | 0.59 ± 0.01 |
| ESS share of n (low warns) | 0.57 ± 0.09 | n/a | 0.46 ± 0.02 | 0.50 ± 0.02 |
| largest weight's share | 0.57 ± 0.10 | n/a | 0.46 ± 0.02 | 0.50 ± 0.02 |
| score test statistic | 0.63 ± 0.17 | n/a | 0.49 ± 0.02 | 0.52 ± 0.01 |

## Fixed thresholds

Caught: share of large errors the signal warns about. False alarms: share of the other cases it warns about. Each cell is caught / false alarms.

### SNPDIS

| Warn when | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap above 0.05 | 11% ± 20 / 2% ± 0 | n/a / 0% ± 0 | 94% ± 1 / 69% ± 2 | 93% ± 1 / 67% ± 2 |
| Direct vs SNPDIS gap above 0.1 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 85% ± 1 / 41% ± 2 | 84% ± 1 / 40% ± 2 |
| Direct vs SNPDIS gap above 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 61% ± 1 / 14% ± 2 | 48% ± 2 / 14% ± 1 |
| spread of weighted estimators and DR above 0.1 | 0% ± 0 / 1% ± 0 | n/a / 0% ± 0 | 99% ± 0 / 100% ± 0 | 98% ± 0 / 99% ± 0 |
| spread of weighted estimators and DR above 0.25 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 95% ± 1 / 95% ± 1 | 90% ± 1 / 90% ± 1 |
| spread of weighted estimators and DR above 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 82% ± 1 / 81% ± 2 | 66% ± 1 / 68% ± 2 |
| mean session weight below 0.9 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 76% ± 1 / 80% ± 2 | 70% ± 1 / 74% ± 2 |
| mean session weight below 0.7 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 55% ± 1 / 61% ± 2 | 38% ± 1 / 42% ± 2 |
| mean session weight below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 23% ± 1 / 24% ± 2 | 6% ± 1 / 7% ± 1 |
| lowest step mean weight below 0.9 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 88% ± 1 / 91% ± 1 | 84% ± 1 / 87% ± 1 |
| lowest step mean weight below 0.7 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 63% ± 1 / 68% ± 2 | 42% ± 2 / 46% ± 2 |
| lowest step mean weight below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 25% ± 1 / 28% ± 2 | 7% ± 1 / 9% ± 1 |
| ESS share of n below 0.5 | 11% ± 15 / 1% ± 0 | n/a / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.05 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 91% ± 1 / 92% ± 1 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.01 | 22% ± 17 / 8% ± 1 | n/a / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.05 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 97% ± 0 / 97% ± 1 | 90% ± 1 / 86% ± 1 |
| largest weight's share above 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 43% ± 1 / 38% ± 2 | 30% ± 1 / 24% ± 1 |
| score test statistic above 7.81473 | 11% ± 21 / 4% ± 1 | n/a / 5% ± 1 | 4% ± 1 / 4% ± 1 | 5% ± 1 / 5% ± 1 |

### DR

| Warn when | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap above 0.05 | 10% ± 15 / 2% ± 0 | 0% ± 0 / 0% ± 0 | 88% ± 1 / 85% ± 1 | 84% ± 1 / 81% ± 1 |
| Direct vs SNPDIS gap above 0.1 | 0% ± 0 / 0% ± 0 | 0% ± 0 / 0% ± 0 | 79% ± 1 / 65% ± 2 | 71% ± 2 / 61% ± 2 |
| Direct vs SNPDIS gap above 0.2 | 0% ± 0 / 0% ± 0 | 0% ± 0 / 0% ± 0 | 58% ± 1 / 33% ± 2 | 48% ± 2 / 21% ± 1 |
| spread of weighted estimators and DR above 0.1 | 0% ± 0 / 1% ± 0 | 100% ± 0 / 0% ± 0 | 99% ± 0 / 100% ± 0 | 97% ± 1 / 99% ± 0 |
| spread of weighted estimators and DR above 0.25 | 0% ± 0 / 0% ± 0 | 100% ± 0 / 0% ± 0 | 94% ± 1 / 96% ± 1 | 89% ± 1 / 91% ± 1 |
| spread of weighted estimators and DR above 0.5 | 0% ± 0 / 0% ± 0 | 100% ± 0 / 0% ± 0 | 79% ± 1 / 85% ± 1 | 63% ± 2 / 71% ± 2 |
| mean session weight below 0.9 | 0% ± 0 / 0% ± 0 | 0% ± 0 / 0% ± 0 | 68% ± 1 / 91% ± 1 | 59% ± 2 / 85% ± 1 |
| mean session weight below 0.7 | 0% ± 0 / 0% ± 0 | 0% ± 0 / 0% ± 0 | 47% ± 2 / 73% ± 2 | 30% ± 2 / 49% ± 2 |
| mean session weight below 0.5 | 0% ± 0 / 0% ± 0 | 0% ± 0 / 0% ± 0 | 17% ± 1 / 34% ± 2 | 4% ± 1 / 9% ± 1 |
| lowest step mean weight below 0.9 | 0% ± 0 / 0% ± 0 | 0% ± 0 / 0% ± 0 | 85% ± 1 / 95% ± 1 | 78% ± 1 / 93% ± 1 |
| lowest step mean weight below 0.7 | 0% ± 0 / 0% ± 0 | 0% ± 0 / 0% ± 0 | 56% ± 2 / 78% ± 2 | 36% ± 2 / 53% ± 2 |
| lowest step mean weight below 0.5 | 0% ± 0 / 0% ± 0 | 0% ± 0 / 0% ± 0 | 20% ± 1 / 36% ± 2 | 4% ± 1 / 11% ± 1 |
| ESS share of n below 0.5 | 10% ± 18 / 1% ± 0 | 100% ± 0 / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.2 | 0% ± 0 / 0% ± 0 | 100% ± 0 / 0% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.05 | 0% ± 0 / 0% ± 0 | 100% ± 0 / 0% ± 0 | 92% ± 1 / 89% ± 1 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.01 | 10% ± 16 / 8% ± 1 | 100% ± 0 / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.05 | 0% ± 0 / 0% ± 0 | 100% ± 0 / 0% ± 0 | 98% ± 0 / 97% ± 1 | 92% ± 1 / 85% ± 1 |
| largest weight's share above 0.2 | 0% ± 0 / 0% ± 0 | 0% ± 0 / 0% ± 0 | 51% ± 1 / 28% ± 2 | 39% ± 2 / 16% ± 1 |
| score test statistic above 7.81473 | 20% ± 22 / 4% ± 1 | 0% ± 0 / 5% ± 1 | 4% ± 1 / 4% ± 1 | 5% ± 1 / 5% ± 1 |

### Direct

| Warn when | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap above 0.05 | 0% ± 0 / 2% ± 0 | n/a / 0% ± 0 | 86% ± 1 / 88% ± 1 | 83% ± 2 / 82% ± 1 |
| Direct vs SNPDIS gap above 0.1 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 70% ± 2 / 76% ± 1 | 71% ± 2 / 64% ± 1 |
| Direct vs SNPDIS gap above 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 45% ± 2 / 50% ± 1 | 44% ± 2 / 31% ± 1 |
| spread of weighted estimators and DR above 0.1 | 0% ± 0 / 1% ± 0 | n/a / 0% ± 0 | 99% ± 0 / 100% ± 0 | 98% ± 1 / 98% ± 0 |
| spread of weighted estimators and DR above 0.25 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 93% ± 1 / 95% ± 1 | 87% ± 2 / 91% ± 1 |
| spread of weighted estimators and DR above 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 79% ± 2 / 82% ± 1 | 63% ± 2 / 68% ± 1 |
| mean session weight below 0.9 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 78% ± 2 / 77% ± 1 | 67% ± 2 / 73% ± 1 |
| mean session weight below 0.7 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 52% ± 2 / 59% ± 2 | 31% ± 2 / 42% ± 1 |
| mean session weight below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 14% ± 1 / 27% ± 1 | 1% ± 0 / 8% ± 1 |
| lowest step mean weight below 0.9 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 89% ± 1 / 88% ± 1 | 81% ± 2 / 87% ± 1 |
| lowest step mean weight below 0.7 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 58% ± 2 / 67% ± 1 | 35% ± 2 / 47% ± 2 |
| lowest step mean weight below 0.5 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 17% ± 2 / 30% ± 1 | 1% ± 1 / 10% ± 1 |
| ESS share of n below 0.5 | 0% ± 0 / 1% ± 0 | n/a / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| ESS share of n below 0.05 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 87% ± 1 / 93% ± 1 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.01 | 0% ± 0 / 8% ± 0 | n/a / 1% ± 0 | 100% ± 0 / 100% ± 0 | 100% ± 0 / 100% ± 0 |
| largest weight's share above 0.05 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 97% ± 1 / 97% ± 0 | 85% ± 2 / 89% ± 1 |
| largest weight's share above 0.2 | 0% ± 0 / 0% ± 0 | n/a / 0% ± 0 | 37% ± 2 / 44% ± 1 | 25% ± 2 / 29% ± 1 |
| score test statistic above 7.81473 | 0% ± 0 / 4% ± 1 | n/a / 5% ± 1 | 4% ± 1 / 4% ± 1 | 5% ± 1 / 5% ± 1 |

## Score test on exact probabilities

The logged probabilities are exact here, so the score test should fire on about 5% of datasets. It fired on 4.4% of 1800 datasets.

## Costs

The same datasets, scored on cost. The true cost's standard error is at most 0.25% of the true cost. A large error is one above 10% of the true cost. The gap and spread are computed from the cost estimates; the other signals are the same as for rewards.

### How often each estimator's cost error is large

| Estimator | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| IPS | 0% of 2700 | 0% of 2700 | 95% of 1800 | 94% of 1800 |
| SNIPS | 0% of 2700 | 0% of 2700 | 92% of 1800 | 90% of 1800 |
| PDIS | 0% of 2700 | 0% of 2700 | 86% of 1800 | 79% of 1800 |
| SNPDIS | 0% of 2700 | 0% of 2700 | 80% of 1800 | 68% of 1800 |
| Direct | 0% of 2700 | 0% of 2700 | 41% of 1800 | 33% of 1800 |
| DR | 0% of 2700 | 0% of 2700 | 56% of 1800 | 44% of 1800 |

### AUC for SNPDIS's cost

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | n/a | n/a | 0.75 ± 0.02 | 0.75 ± 0.01 |
| spread of weighted estimators and DR | n/a | n/a | 0.56 ± 0.02 | 0.57 ± 0.01 |
| mean session weight (low warns) | n/a | n/a | 0.61 ± 0.02 | 0.65 ± 0.01 |
| lowest step mean weight (low warns) | n/a | n/a | 0.58 ± 0.02 | 0.62 ± 0.01 |
| ESS share of n (low warns) | n/a | n/a | 0.45 ± 0.02 | 0.43 ± 0.01 |
| largest weight's share | n/a | n/a | 0.44 ± 0.02 | 0.43 ± 0.01 |
| score test statistic | n/a | n/a | 0.48 ± 0.02 | 0.50 ± 0.01 |

### AUC for DR's cost

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | n/a | n/a | 0.55 ± 0.01 | 0.54 ± 0.01 |
| spread of weighted estimators and DR | n/a | n/a | 0.47 ± 0.01 | 0.50 ± 0.01 |
| mean session weight (low warns) | n/a | n/a | 0.37 ± 0.01 | 0.37 ± 0.01 |
| lowest step mean weight (low warns) | n/a | n/a | 0.40 ± 0.01 | 0.40 ± 0.01 |
| ESS share of n (low warns) | n/a | n/a | 0.63 ± 0.01 | 0.65 ± 0.01 |
| largest weight's share | n/a | n/a | 0.63 ± 0.01 | 0.64 ± 0.01 |
| score test statistic | n/a | n/a | 0.49 ± 0.01 | 0.52 ± 0.01 |

### AUC for Direct's cost

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | n/a | n/a | 0.70 ± 0.01 | 0.81 ± 0.01 |
| spread of weighted estimators and DR | n/a | n/a | 0.47 ± 0.01 | 0.40 ± 0.01 |
| mean session weight (low warns) | n/a | n/a | 0.51 ± 0.02 | 0.49 ± 0.01 |
| lowest step mean weight (low warns) | n/a | n/a | 0.51 ± 0.01 | 0.48 ± 0.02 |
| ESS share of n (low warns) | n/a | n/a | 0.50 ± 0.01 | 0.47 ± 0.02 |
| largest weight's share | n/a | n/a | 0.50 ± 0.01 | 0.47 ± 0.01 |
| score test statistic | n/a | n/a | 0.50 ± 0.02 | 0.49 ± 0.02 |

### AUC for PDIS's cost

| Signal | near, 1,000 | near, 5,000 | far, 1,000 | far, 5,000 |
|---|---:|---:|---:|---:|
| Direct vs SNPDIS gap | 0.72 ± 0.26 | 1.00 ± 0.00 | 0.71 ± 0.02 | 0.66 ± 0.02 |
| spread of weighted estimators and DR | 0.97 ± 0.02 | 1.00 ± 0.00 | 0.64 ± 0.02 | 0.68 ± 0.02 |
| mean session weight (low warns) | 0.33 ± 0.30 | 0.00 ± 0.00 | 0.65 ± 0.02 | 0.69 ± 0.01 |
| lowest step mean weight (low warns) | 0.63 ± 0.18 | 0.25 ± 0.01 | 0.66 ± 0.02 | 0.69 ± 0.01 |
| ESS share of n (low warns) | 0.90 ± 0.08 | 1.00 ± 0.00 | 0.42 ± 0.02 | 0.42 ± 0.02 |
| largest weight's share | 0.89 ± 0.09 | 1.00 ± 0.00 | 0.42 ± 0.02 | 0.41 ± 0.02 |
| score test statistic | 0.76 ± 0.18 | 0.69 ± 0.02 | 0.51 ± 0.02 | 0.47 ± 0.02 |

## Held-out worlds (rewards, far targets)

Each world is held out in turn; rules are tuned on the other 3 and scored on it. A rule's threshold is set to catch 80% of the large errors in the training worlds, so a held-out catch rate well below that means the threshold did not carry over. Held-out AUC: single signals are scored inside each world and averaged over worlds; the combined rule's held-out scores are pooled over worlds. The in-sample row fits and scores the combined rule on all worlds at once, which is optimistic and is there only for comparison. With only 4 worlds, a rule can look transferable here and still fail on a fifth. ± is a bootstrap standard error over logged datasets with the tuned rules held fixed, so it leaves out the noise in tuning.

### SNPDIS

| Rule | AUC, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap | 0.83 ± 0.01 | 80% ± 1 / 31% ± 2 | 0.81 ± 0.01 | 79% ± 1 / 33% ± 2 |
| spread of weighted estimators and DR | 0.52 ± 0.01 | 79% ± 1 / 79% ± 2 | 0.51 ± 0.01 | 80% ± 1 / 83% ± 1 |
| mean session weight | 0.46 ± 0.02 | 80% ± 1 / 84% ± 2 | 0.46 ± 0.01 | 80% ± 1 / 85% ± 1 |
| lowest step mean weight | 0.45 ± 0.02 | 79% ± 1 / 84% ± 2 | 0.45 ± 0.01 | 79% ± 1 / 84% ± 1 |
| ESS share of n | 0.52 ± 0.02 | 81% ± 1 / 77% ± 2 | 0.55 ± 0.01 | 82% ± 1 / 73% ± 2 |
| largest weight's share | 0.51 ± 0.02 | 80% ± 1 / 78% ± 2 | 0.55 ± 0.01 | 81% ± 1 / 72% ± 2 |
| score test statistic | 0.50 ± 0.01 | 80% ± 1 / 82% ± 2 | 0.49 ± 0.01 | 81% ± 2 / 83% ± 2 |
| combined, held out | 0.79 ± 0.01 | 80% ± 1 / 33% ± 2 | 0.73 ± 0.01 | 79% ± 1 / 37% ± 2 |
| combined, in-sample | 0.82 ± 0.01 | 80% ± 1 / 31% ± 2 | 0.79 ± 0.01 | 80% ± 1 / 37% ± 2 |

Combined rule, by held-out world:

| Held-out world | AUC, 1,000 | SNPDIS large, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | SNPDIS large, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|---|---|
| appeal 0, annoyance 0 | 0.80 | 76% of 720 | 77% / 32% | 0.78 | 61% of 720 | 78% / 37% |
| appeal 0, annoyance 0.3 | 0.92 | 71% of 360 | 89% / 18% | 0.93 | 55% of 360 | 74% / 7% |
| appeal 1, annoyance 0 | 0.96 | 74% of 360 | 94% / 19% | 0.96 | 67% of 360 | 98% / 28% |
| appeal 1, annoyance 0.3 | 0.63 | 71% of 360 | 67% / 60% | 0.53 | 53% of 360 | 59% / 74% |

### DR

| Rule | AUC, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap | 0.66 ± 0.01 | 80% ± 1 / 67% ± 2 | 0.64 ± 0.01 | 80% ± 1 / 74% ± 1 |
| spread of weighted estimators and DR | 0.47 ± 0.01 | 80% ± 1 / 86% ± 1 | 0.51 ± 0.01 | 81% ± 1 / 87% ± 1 |
| mean session weight | 0.33 ± 0.01 | 80% ± 1 / 96% ± 1 | 0.32 ± 0.01 | 80% ± 1 / 96% ± 1 |
| lowest step mean weight | 0.34 ± 0.01 | 80% ± 1 / 93% ± 1 | 0.34 ± 0.01 | 80% ± 1 / 94% ± 1 |
| ESS share of n | 0.65 ± 0.01 | 80% ± 1 / 69% ± 2 | 0.67 ± 0.01 | 81% ± 2 / 65% ± 2 |
| largest weight's share | 0.64 ± 0.01 | 81% ± 1 / 69% ± 2 | 0.65 ± 0.01 | 81% ± 1 / 66% ± 2 |
| score test statistic | 0.51 ± 0.01 | 80% ± 2 / 81% ± 2 | 0.53 ± 0.01 | 80% ± 2 / 77% ± 2 |
| combined, held out | 0.70 ± 0.01 | 81% ± 1 / 58% ± 2 | 0.71 ± 0.01 | 80% ± 1 / 56% ± 2 |
| combined, in-sample | 0.71 ± 0.01 | 80% ± 1 / 58% ± 2 | 0.71 ± 0.01 | 80% ± 1 / 57% ± 2 |

Combined rule, by held-out world:

| Held-out world | AUC, 1,000 | DR large, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | DR large, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|---|---|
| appeal 0, annoyance 0 | 0.74 | 63% of 720 | 79% / 49% | 0.73 | 52% of 720 | 78% / 51% |
| appeal 0, annoyance 0.3 | 0.71 | 60% of 360 | 83% / 65% | 0.72 | 46% of 360 | 81% / 53% |
| appeal 1, annoyance 0 | 0.69 | 62% of 360 | 77% / 56% | 0.70 | 51% of 360 | 75% / 56% |
| appeal 1, annoyance 0.3 | 0.65 | 61% of 360 | 86% / 71% | 0.66 | 50% of 360 | 86% / 70% |

### Direct

| Rule | AUC, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap | 0.49 ± 0.03 | 79% ± 2 / 83% ± 1 | 0.55 ± 0.10 | 80% ± 2 / 75% ± 1 |
| spread of weighted estimators and DR | 0.49 ± 0.03 | 78% ± 2 / 83% ± 1 | 0.48 ± 0.03 | 79% ± 2 / 86% ± 1 |
| mean session weight | 0.51 ± 0.03 | 79% ± 2 / 80% ± 1 | 0.55 ± 0.04 | 78% ± 2 / 83% ± 1 |
| lowest step mean weight | 0.49 ± 0.03 | 75% ± 2 / 82% ± 1 | 0.54 ± 0.04 | 75% ± 2 / 85% ± 1 |
| ESS share of n | 0.47 ± 0.02 | 78% ± 2 / 86% ± 1 | 0.45 ± 0.04 | 74% ± 2 / 89% ± 1 |
| largest weight's share | 0.48 ± 0.03 | 80% ± 2 / 82% ± 1 | 0.46 ± 0.04 | 77% ± 2 / 87% ± 1 |
| score test statistic | 0.49 ± 0.02 | 78% ± 2 / 80% ± 2 | 0.58 ± 0.03 | 80% ± 2 / 75% ± 1 |
| combined, held out | 0.26 ± 0.01 | 51% ± 2 / 48% ± 2 | 0.27 ± 0.01 | 71% ± 2 / 56% ± 2 |
| combined, in-sample | 0.65 ± 0.01 | 80% ± 2 / 56% ± 1 | 0.66 ± 0.01 | 80% ± 2 / 59% ± 1 |

Combined rule, by held-out world:

| Held-out world | AUC, 1,000 | Direct large, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | Direct large, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|---|---|
| appeal 0, annoyance 0 | 0.57 | 28% of 720 | 23% / 19% | 0.62 | 25% of 720 | 40% / 26% |
| appeal 0, annoyance 0.3 | 0.51 | 8% of 360 | 96% / 95% | 0.39 | 1% of 360 | 100% / 94% |
| appeal 1, annoyance 0 | 0.49 | 4% of 360 | 40% / 39% | n/a | 0% of 360 | n/a / 52% |
| appeal 1, annoyance 0.3 | 0.43 | 81% of 360 | 67% / 78% | 0.49 | 75% of 360 | 91% / 94% |

## Held-out worlds (costs, far targets)

Each world is held out in turn; rules are tuned on the other 3 and scored on it. A rule's threshold is set to catch 80% of the large errors in the training worlds, so a held-out catch rate well below that means the threshold did not carry over. Held-out AUC: single signals are scored inside each world and averaged over worlds; the combined rule's held-out scores are pooled over worlds. The in-sample row fits and scores the combined rule on all worlds at once, which is optimistic and is there only for comparison. With only 4 worlds, a rule can look transferable here and still fail on a fifth. ± is a bootstrap standard error over logged datasets with the tuned rules held fixed, so it leaves out the noise in tuning.

### SNPDIS

| Rule | AUC, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap | 0.77 ± 0.01 | 80% ± 1 / 29% ± 2 | 0.78 ± 0.01 | 80% ± 1 / 29% ± 2 |
| spread of weighted estimators and DR | 0.54 ± 0.02 | 79% ± 1 / 76% ± 2 | 0.55 ± 0.02 | 80% ± 1 / 72% ± 2 |
| mean session weight | 0.60 ± 0.02 | 80% ± 1 / 66% ± 2 | 0.64 ± 0.01 | 80% ± 1 / 62% ± 2 |
| lowest step mean weight | 0.56 ± 0.02 | 79% ± 1 / 72% ± 2 | 0.61 ± 0.02 | 79% ± 1 / 66% ± 2 |
| ESS share of n | 0.42 ± 0.02 | 81% ± 1 / 84% ± 2 | 0.39 ± 0.01 | 81% ± 1 / 84% ± 2 |
| largest weight's share | 0.41 ± 0.02 | 81% ± 1 / 83% ± 2 | 0.40 ± 0.01 | 80% ± 1 / 84% ± 2 |
| score test statistic | 0.48 ± 0.02 | 81% ± 1 / 79% ± 3 | 0.49 ± 0.02 | 81% ± 1 / 79% ± 2 |
| combined, held out | 0.73 ± 0.02 | 80% ± 1 / 33% ± 3 | 0.72 ± 0.01 | 80% ± 1 / 36% ± 2 |
| combined, in-sample | 0.76 ± 0.02 | 80% ± 1 / 31% ± 2 | 0.76 ± 0.01 | 80% ± 1 / 34% ± 2 |

Combined rule, by held-out world:

| Held-out world | AUC, 1,000 | SNPDIS large, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | SNPDIS large, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|---|---|
| appeal 0, annoyance 0 | 0.75 | 82% of 720 | 85% / 40% | 0.70 | 74% of 720 | 82% / 49% |
| appeal 0, annoyance 0.3 | 0.91 | 75% of 360 | 68% / 8% | 0.93 | 58% of 360 | 63% / 4% |
| appeal 1, annoyance 0 | 0.92 | 86% of 360 | 78% / 10% | 0.92 | 74% of 360 | 87% / 20% |
| appeal 1, annoyance 0.3 | 0.49 | 76% of 360 | 81% / 64% | 0.53 | 61% of 360 | 82% / 64% |

### DR

| Rule | AUC, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap | 0.52 ± 0.01 | 80% ± 1 / 79% ± 2 | 0.49 ± 0.01 | 79% ± 1 / 84% ± 1 |
| spread of weighted estimators and DR | 0.46 ± 0.01 | 81% ± 1 / 87% ± 1 | 0.51 ± 0.01 | 80% ± 2 / 85% ± 1 |
| mean session weight | 0.36 ± 0.01 | 80% ± 1 / 96% ± 1 | 0.35 ± 0.01 | 80% ± 1 / 96% ± 1 |
| lowest step mean weight | 0.37 ± 0.01 | 80% ± 1 / 92% ± 1 | 0.37 ± 0.02 | 79% ± 1 / 92% ± 1 |
| ESS share of n | 0.63 ± 0.01 | 81% ± 1 / 72% ± 2 | 0.66 ± 0.01 | 82% ± 1 / 69% ± 2 |
| largest weight's share | 0.62 ± 0.01 | 80% ± 1 / 70% ± 2 | 0.65 ± 0.01 | 81% ± 2 / 69% ± 2 |
| score test statistic | 0.49 ± 0.01 | 80% ± 2 / 81% ± 2 | 0.52 ± 0.02 | 80% ± 2 / 79% ± 2 |
| combined, held out | 0.61 ± 0.01 | 76% ± 1 / 73% ± 2 | 0.62 ± 0.01 | 73% ± 2 / 64% ± 2 |
| combined, in-sample | 0.65 ± 0.01 | 80% ± 1 / 72% ± 2 | 0.66 ± 0.01 | 80% ± 1 / 72% ± 2 |

Combined rule, by held-out world:

| Held-out world | AUC, 1,000 | DR large, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | DR large, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|---|---|
| appeal 0, annoyance 0 | 0.63 | 62% of 720 | 73% / 62% | 0.61 | 48% of 720 | 69% / 61% |
| appeal 0, annoyance 0.3 | 0.70 | 47% of 360 | 84% / 80% | 0.70 | 38% of 360 | 76% / 59% |
| appeal 1, annoyance 0 | 0.63 | 52% of 360 | 78% / 84% | 0.69 | 39% of 360 | 86% / 82% |
| appeal 1, annoyance 0.3 | 0.58 | 58% of 360 | 75% / 72% | 0.61 | 44% of 360 | 68% / 54% |

### Direct

| Rule | AUC, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|
| Direct vs SNPDIS gap | 0.61 ± 0.02 | 79% ± 1 / 66% ± 1 | 0.82 ± 0.01 | 78% ± 1 / 34% ± 1 |
| spread of weighted estimators and DR | 0.46 ± 0.03 | 78% ± 1 / 82% ± 1 | 0.41 ± 0.02 | 77% ± 2 / 84% ± 1 |
| mean session weight | 0.50 ± 0.02 | 80% ± 1 / 80% ± 1 | 0.50 ± 0.02 | 78% ± 2 / 79% ± 1 |
| lowest step mean weight | 0.47 ± 0.03 | 78% ± 1 / 79% ± 1 | 0.46 ± 0.02 | 74% ± 2 / 82% ± 1 |
| ESS share of n | 0.48 ± 0.03 | 82% ± 2 / 83% ± 1 | 0.45 ± 0.02 | 78% ± 2 / 84% ± 1 |
| largest weight's share | 0.48 ± 0.03 | 81% ± 1 / 83% ± 1 | 0.45 ± 0.02 | 77% ± 2 / 84% ± 1 |
| score test statistic | 0.50 ± 0.03 | 80% ± 2 / 80% ± 2 | 0.49 ± 0.02 | 77% ± 2 / 77% ± 2 |
| combined, held out | 0.37 ± 0.01 | 69% ± 2 / 66% ± 1 | 0.55 ± 0.01 | 70% ± 2 / 42% ± 2 |
| combined, in-sample | 0.70 ± 0.01 | 80% ± 1 / 66% ± 1 | 0.82 ± 0.01 | 80% ± 1 / 41% ± 1 |

Combined rule, by held-out world:

| Held-out world | AUC, 1,000 | Direct large, 1,000 | caught / false alarms, 1,000 | AUC, 5,000 | Direct large, 5,000 | caught / false alarms, 5,000 |
|---|---|---|---|---|---|---|
| appeal 0, annoyance 0 | 0.66 | 55% of 720 | 69% / 48% | 0.78 | 46% of 720 | 56% / 6% |
| appeal 0, annoyance 0.3 | 0.59 | 3% of 360 | 100% / 79% | n/a | 0% of 360 | n/a / 69% |
| appeal 1, annoyance 0 | 0.53 | 19% of 360 | 75% / 76% | n/a | 0% of 360 | n/a / 51% |
| appeal 1, annoyance 0.3 | 0.64 | 73% of 360 | 66% / 49% | 0.85 | 74% of 360 | 87% / 48% |

Finished in 10203 s with seed 4004.

Run on GitHub Actions (ubuntu-latest, Python 3.12.16, numpy 2.5.5) from commit 3d405a2 (tag `warning-signs-run-stage3`, [run 47402454187](https://github.com/anveshachuri/recarena/actions/runs/47402454187)) with seed 4004 (the default): `python -u -m recarena.warning_signs --catalogs 6 --sizes 1000 5000 --repeats 30 --truth 100000 --workers 4 --costs --held-out --output out/warning_signs.md`
