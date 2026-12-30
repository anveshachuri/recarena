SNPDIS in the 4 stress test worlds: 5 catalogs and 8 logged datasets per catalog, world and size, so 160 datasets per size, scored against the saved true values of a `recarena.coverage` run. Seed 52, 500 bootstrap resamples.

Coverage is of a 95% interval, ± a standard error that keeps the targets of one logged dataset together. Low: the share of cases where the whole interval is below the true value. Width: the median full width, as a share of the true value. Correlation: between the error and the width, within each world, catalog and target, so positive means low estimates get narrow intervals. Worlds are hidden appeal/sponsored annoyance.

## Rewards, far targets, constants chosen on the other three worlds

| Sessions | Interval | Coverage | Low | Width | Correlation | Coverage in each held-out world |
|---:|---|---:|---:|---:|---:|---|
| 1,000 | normal | 63.1% ± 2.7 | 35.3% | 46.5% | 0.82 | 60% / 62% / 66% / 64% |
| 1,000 | percentile | 69.4% ± 2.5 | 30.6% | 46.3% | 0.88 | 65% / 69% / 70% / 74% |
| 1,000 | studentized | 72.5% ± 2.5 | 25.9% | 58.8% | 0.79 | 68% / 71% / 75% / 76% |
| 1,000 | scaled | 94.7% ± 1.2 | 4.7% | 107.0% | 0.81 | 95% / 89% / 99% / 96% |
| 1,000 | variance bound | 95.0% ± 1.2 | 4.7% | 129.9% | 0.78 | 95% / 90% / 99% / 96% |
| 1,000 | tail | 96.2% ± 1.0 | 3.1% | 220.2% | 0.34 | 95% / 98% / 98% / 95% |
| 1,000 | weights only | 95.9% ± 1.1 | 1.2% | 99.7% | 0.11 | 95% / 98% / 94% / 98% |
| 5,000 | normal | 65.6% ± 2.7 | 33.1% | 32.5% | 0.86 | 69% / 59% / 70% / 65% |
| 5,000 | percentile | 67.5% ± 2.6 | 32.5% | 31.8% | 0.88 | 71% / 59% / 72% / 68% |
| 5,000 | studentized | 74.1% ± 2.4 | 25.6% | 40.5% | 0.77 | 76% / 68% / 76% / 76% |
| 5,000 | scaled | 94.1% ± 1.4 | 5.9% | 74.8% | 0.86 | 96% / 84% / 99% / 98% |
| 5,000 | variance bound | 93.1% ± 1.4 | 6.9% | 95.5% | 0.83 | 94% / 84% / 99% / 96% |
| 5,000 | tail | 93.8% ± 1.5 | 5.6% | 74.3% | 0.53 | 95% / 98% / 90% / 92% |
| 5,000 | weights only | 93.8% ± 1.3 | 3.4% | 67.6% | 0.09 | 95% / 96% / 92% / 91% |

## Rewards, near targets, constants chosen on the other three worlds

| Sessions | Interval | Coverage | Low | Width | Correlation | Coverage in each held-out world |
|---:|---|---:|---:|---:|---:|---|
| 1,000 | normal | 94.0% ± 1.7 | 4.0% | 13.0% | 0.53 | 92% / 94% / 96% / 94% |
| 1,000 | percentile | 94.0% ± 1.7 | 3.8% | 12.8% | 0.42 | 91% / 94% / 97% / 94% |
| 1,000 | studentized | 92.7% ± 1.8 | 3.8% | 12.8% | 0.40 | 91% / 92% / 92% / 95% |
| 1,000 | scaled | 100.0% ± 0.0 | 0.0% | 30.2% | 0.52 | 100% / 100% / 100% / 100% |
| 1,000 | variance bound | 98.3% ± 1.0 | 1.7% | 18.4% | 0.33 | 98% / 96% / 100% / 100% |
| 1,000 | tail | 96.7% ± 1.3 | 2.9% | 14.6% | 0.36 | 94% / 95% / 98% / 99% |
| 1,000 | weights only | 99.0% ± 0.7 | 0.8% | 18.0% | 0.67 | 98% / 99% / 99% / 100% |
| 5,000 | normal | 93.8% ± 1.7 | 3.8% | 5.8% | 0.31 | 95% / 94% / 94% / 92% |
| 5,000 | percentile | 94.4% ± 1.6 | 2.9% | 5.8% | 0.23 | 96% / 93% / 95% / 93% |
| 5,000 | studentized | 93.3% ± 1.8 | 3.5% | 5.8% | 0.21 | 94% / 93% / 94% / 92% |
| 5,000 | scaled | 100.0% ± 0.0 | 0.0% | 13.5% | 0.31 | 100% / 100% / 100% / 100% |
| 5,000 | variance bound | 97.1% ± 1.1 | 2.5% | 7.1% | 0.18 | 98% / 96% / 98% / 97% |
| 5,000 | tail | 95.0% ± 1.5 | 3.1% | 6.0% | 0.31 | 96% / 95% / 96% / 93% |
| 5,000 | weights only | 97.9% ± 1.0 | 1.7% | 8.1% | 0.56 | 98% / 97% / 98% / 99% |

## Constants chosen, rewards

The smallest that covered 95% of far cases in the other three worlds. "Not reached" means that even the largest one tried (10,000) didn't, and that one was used.

| Width | for 0/0 | for 1/0 | for 0/0.3 | for 1/0.3 |
|---|---:|---:|---:|---:|
| scaled | 2.32 | 2.14 | 2.43 | 2.34 |
| variance bound | 14.45 | 10.72 | 16.60 | 14.79 |
| tail | 54.95 | 69.18 | 53.70 | 53.70 |
| weights only | 1.45 | 1.48 | 1.36 | 1.41 |

Tail index on far targets: median 0.82, and at least 0.5 (infinite variance) in 100% of cases.

## Costs, far targets, constants chosen on the other three worlds

| Sessions | Interval | Coverage | Low | Width | Correlation | Coverage in each held-out world |
|---:|---|---:|---:|---:|---:|---|
| 1,000 | normal | 39.4% ± 2.7 | 59.4% | 30.3% | 0.82 | 31% / 26% / 52% / 48% |
| 1,000 | percentile | 40.0% ± 2.8 | 60.0% | 30.5% | 0.90 | 31% / 26% / 55% / 48% |
| 1,000 | studentized | 60.9% ± 2.8 | 37.5% | 42.4% | 0.77 | 52% / 50% / 72% / 69% |
| 1,000 | scaled | 94.4% ± 1.3 | 5.6% | 126.1% | 0.82 | 89% / 89% / 100% / 100% |
| 1,000 | variance bound | 95.0% ± 1.2 | 5.0% | 144.5% | 0.79 | 91% / 91% / 100% / 98% |
| 1,000 | tail | 99.1% ± 0.5 | 0.9% | 206.7% | 0.21 | 98% / 99% / 100% / 100% |
| 1,000 | weights only | 96.6% ± 1.0 | 3.4% | 163.0% | 0.33 | 95% / 91% / 100% / 100% |
| 5,000 | normal | 44.4% ± 2.7 | 53.8% | 23.4% | 0.79 | 34% / 35% / 54% / 55% |
| 5,000 | percentile | 44.1% ± 2.7 | 55.6% | 22.8% | 0.87 | 31% / 35% / 54% / 56% |
| 5,000 | studentized | 58.4% ± 2.7 | 39.7% | 31.1% | 0.71 | 49% / 51% / 66% / 68% |
| 5,000 | scaled | 94.1% ± 1.3 | 5.9% | 100.4% | 0.79 | 92% / 86% / 100% / 98% |
| 5,000 | variance bound | 94.1% ± 1.3 | 5.9% | 114.7% | 0.76 | 94% / 89% / 99% / 95% |
| 5,000 | tail | 90.6% ± 1.5 | 8.1% | 102.6% | 0.12 | 96% / 99% / 85% / 82% |
| 5,000 | weights only | 92.8% ± 1.4 | 7.2% | 111.6% | 0.29 | 91% / 82% / 99% / 99% |

## Costs, near targets, constants chosen on the other three worlds

| Sessions | Interval | Coverage | Low | Width | Correlation | Coverage in each held-out world |
|---:|---|---:|---:|---:|---:|---|
| 1,000 | normal | 92.3% ± 1.9 | 4.6% | 9.4% | 0.44 | 92% / 93% / 91% / 93% |
| 1,000 | percentile | 92.1% ± 2.0 | 4.0% | 9.3% | 0.36 | 90% / 94% / 91% / 93% |
| 1,000 | studentized | 91.7% ± 2.0 | 4.4% | 9.3% | 0.33 | 90% / 93% / 90% / 93% |
| 1,000 | scaled | 100.0% ± 0.0 | 0.0% | 40.1% | 0.44 | 100% / 100% / 100% / 100% |
| 1,000 | variance bound | 100.0% ± 0.0 | 0.0% | 18.3% | 0.23 | 100% / 100% / 100% / 100% |
| 1,000 | tail | 94.6% ± 1.5 | 3.3% | 10.1% | 0.36 | 93% / 96% / 93% / 96% |
| 1,000 | weights only | 100.0% ± 0.0 | 0.0% | 34.4% | 0.56 | 100% / 100% / 100% / 100% |
| 5,000 | normal | 93.8% ± 1.6 | 2.7% | 4.2% | 0.24 | 95% / 95% / 91% / 94% |
| 5,000 | percentile | 91.7% ± 1.9 | 3.5% | 4.2% | 0.32 | 93% / 91% / 90% / 92% |
| 5,000 | studentized | 91.9% ± 1.8 | 3.3% | 4.2% | 0.27 | 92% / 92% / 91% / 92% |
| 5,000 | scaled | 100.0% ± 0.0 | 0.0% | 18.3% | 0.24 | 100% / 100% / 100% / 100% |
| 5,000 | variance bound | 99.8% ± 0.2 | 0.2% | 6.4% | 0.13 | 100% / 99% / 100% / 100% |
| 5,000 | tail | 94.6% ± 1.5 | 2.3% | 4.3% | 0.24 | 95% / 95% / 92% / 96% |
| 5,000 | weights only | 100.0% ± 0.0 | 0.0% | 16.0% | 0.42 | 100% / 100% / 100% / 100% |

## Constants chosen, costs

The smallest that covered 95% of far cases in the other three worlds. "Not reached" means that even the largest one tried (10,000) didn't, and that one was used.

| Width | for 0/0 | for 1/0 | for 0/0.3 | for 1/0.3 |
|---|---:|---:|---:|---:|
| scaled | 4.12 | 3.85 | 4.52 | 4.42 |
| variance bound | 43.65 | 38.46 | 53.70 | 45.71 |
| tail | 110.92 | 136.46 | 79.43 | 77.62 |
| weights only | 3.35 | 3.16 | 3.98 | 3.98 |

Tail index on far targets: median 0.91, and at least 0.5 (infinite variance) in 100% of cases.

Finished in 459 s.
