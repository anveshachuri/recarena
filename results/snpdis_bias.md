SNPDIS in the stress test worlds, from the datasets saved by `python -m recarena.coverage` (seed 14): 5 catalogs and 500 logged datasets per catalog, world and size, so 2,500 per cell. Truth from 500,000 sessions per policy; its standard error is at most 0.17% of the true value and is not included in the errors below. Everything is a share of the true value, averaged over catalogs. Worlds are hidden appeal/sponsored annoyance.

## Bias by sample size, far targets, reward

Average signed error ± Monte Carlo standard error.

| World | Target | 1,000 | 5,000 | 20,000 |
|---|---|---:|---:|---:|
| 0/0 | pushes sponsored | -10.6% ± 0.5 | -7.2% ± 0.4 | -5.3% ± 0.3 |
| 0/0 | much greedier | -9.7% ± 0.5 | -6.0% ± 0.3 | -4.2% ± 0.3 |
| 1/0 | pushes sponsored | -12.2% ± 0.5 | -8.7% ± 0.4 | -6.9% ± 0.3 |
| 1/0 | much greedier | -10.7% ± 0.4 | -7.0% ± 0.3 | -4.1% ± 0.3 |
| 0/0.3 | pushes sponsored | -4.5% ± 0.5 | -2.4% ± 0.4 | -1.9% ± 0.2 |
| 0/0.3 | much greedier | -8.1% ± 0.4 | -5.0% ± 0.3 | -3.9% ± 0.3 |
| 1/0.3 | pushes sponsored | -5.9% ± 0.5 | -3.9% ± 0.4 | -2.7% ± 0.3 |
| 1/0.3 | much greedier | -8.5% ± 0.4 | -5.6% ± 0.3 | -3.4% ± 0.3 |

## How fast each part shrinks, far targets, reward

Slope of the log of each amount on the log of the number of sessions, over 3 sizes, ± bootstrap standard error (1000 resamples of the datasets, seed 35). Shrinking like 1/n gives -1, like 1/sqrt(n) gives -0.5. Blank if the bias is within 3 standard errors of 0 at some size. Spread: the actual standard deviation of the estimates. Reported: the standard error the normal interval uses.

| World | Target | Bias | Spread | Reported standard error |
|---|---|---:|---:|---:|
| 0/0 | pushes sponsored | -0.23 ± 0.03 | -0.14 ± 0.02 | -0.15 ± 0.01 |
| 0/0 | much greedier | -0.28 ± 0.03 | -0.14 ± 0.02 | -0.17 ± 0.01 |
| 1/0 | pushes sponsored | -0.19 ± 0.02 | -0.14 ± 0.02 | -0.15 ± 0.01 |
| 1/0 | much greedier | -0.32 ± 0.03 | -0.13 ± 0.02 | -0.16 ± 0.01 |
| 0/0.3 | pushes sponsored | -0.29 ± 0.06 | -0.22 ± 0.02 | -0.23 ± 0.01 |
| 0/0.3 | much greedier | -0.24 ± 0.03 | -0.19 ± 0.02 | -0.21 ± 0.01 |
| 1/0.3 | pushes sponsored | -0.26 ± 0.05 | -0.20 ± 0.02 | -0.21 ± 0.01 |
| 1/0.3 | much greedier | -0.31 ± 0.03 | -0.13 ± 0.02 | -0.19 ± 0.01 |

## Bias against spread, and where coverage goes, far targets, reward

Coverage of the 95% normal interval as it is, then with its center corrected (the average error removed), its width corrected (the actual spread used as the standard error), and both. The corrections need the truth, so they only show where the misses come from. Correlation: between a dataset's error and its own reported standard error, so a positive value means low estimates come with narrow intervals.

| World | Target | Sessions | Spread | Reported / spread | Bias / spread | Bias / reported | Correlation | Coverage | Center corrected | Width corrected | Both |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0/0 | pushes sponsored | 1,000 | 25.7% | 0.55 | -0.41 | -0.74 | 0.79 | 58.9% | 75.3% | 96.4% | 95.6% |
| 0/0 | pushes sponsored | 5,000 | 19.6% | 0.58 | -0.37 | -0.63 | 0.82 | 61.5% | 76.7% | 96.3% | 95.6% |
| 0/0 | pushes sponsored | 20,000 | 17.0% | 0.54 | -0.31 | -0.58 | 0.83 | 60.6% | 76.5% | 96.2% | 95.4% |
| 0/0 | much greedier | 1,000 | 22.9% | 0.59 | -0.42 | -0.72 | 0.82 | 60.5% | 76.0% | 96.4% | 95.4% |
| 0/0 | much greedier | 5,000 | 17.2% | 0.60 | -0.35 | -0.58 | 0.86 | 64.6% | 79.0% | 96.5% | 95.5% |
| 0/0 | much greedier | 20,000 | 15.1% | 0.53 | -0.28 | -0.52 | 0.87 | 63.0% | 76.6% | 96.8% | 96.2% |
| 1/0 | pushes sponsored | 1,000 | 24.2% | 0.56 | -0.50 | -0.90 | 0.75 | 57.6% | 76.2% | 95.7% | 95.2% |
| 1/0 | pushes sponsored | 5,000 | 19.2% | 0.57 | -0.45 | -0.79 | 0.79 | 58.6% | 77.9% | 96.2% | 95.6% |
| 1/0 | pushes sponsored | 20,000 | 15.7% | 0.55 | -0.44 | -0.79 | 0.82 | 57.8% | 76.9% | 96.2% | 95.3% |
| 1/0 | much greedier | 1,000 | 21.4% | 0.61 | -0.50 | -0.82 | 0.80 | 60.9% | 76.1% | 95.6% | 95.4% |
| 1/0 | much greedier | 5,000 | 17.3% | 0.58 | -0.40 | -0.70 | 0.83 | 60.9% | 76.8% | 96.2% | 95.0% |
| 1/0 | much greedier | 20,000 | 14.6% | 0.55 | -0.28 | -0.51 | 0.85 | 63.7% | 76.5% | 96.7% | 96.1% |
| 0/0.3 | pushes sponsored | 1,000 | 24.1% | 0.63 | -0.19 | -0.30 | 0.83 | 74.0% | 80.6% | 96.0% | 95.6% |
| 0/0.3 | pushes sponsored | 5,000 | 18.5% | 0.58 | -0.13 | -0.22 | 0.85 | 74.3% | 80.2% | 96.4% | 96.2% |
| 0/0.3 | pushes sponsored | 20,000 | 12.5% | 0.61 | -0.15 | -0.25 | 0.90 | 74.0% | 82.2% | 96.2% | 95.9% |
| 0/0.3 | much greedier | 1,000 | 22.3% | 0.61 | -0.36 | -0.60 | 0.83 | 65.2% | 77.6% | 96.9% | 96.2% |
| 0/0.3 | much greedier | 5,000 | 16.0% | 0.63 | -0.31 | -0.50 | 0.87 | 66.7% | 78.2% | 96.4% | 95.4% |
| 0/0.3 | much greedier | 20,000 | 12.5% | 0.59 | -0.31 | -0.53 | 0.88 | 65.5% | 79.8% | 96.8% | 96.0% |
| 1/0.3 | pushes sponsored | 1,000 | 24.7% | 0.58 | -0.24 | -0.41 | 0.83 | 68.6% | 79.2% | 96.4% | 96.0% |
| 1/0.3 | pushes sponsored | 5,000 | 18.5% | 0.55 | -0.21 | -0.38 | 0.86 | 69.3% | 79.6% | 96.7% | 96.2% |
| 1/0.3 | pushes sponsored | 20,000 | 13.6% | 0.56 | -0.20 | -0.36 | 0.88 | 69.7% | 80.4% | 97.2% | 96.6% |
| 1/0.3 | much greedier | 1,000 | 21.2% | 0.64 | -0.40 | -0.63 | 0.85 | 65.3% | 78.0% | 96.4% | 95.0% |
| 1/0.3 | much greedier | 5,000 | 15.9% | 0.62 | -0.35 | -0.57 | 0.85 | 65.6% | 78.2% | 96.1% | 94.8% |
| 1/0.3 | much greedier | 20,000 | 14.2% | 0.54 | -0.24 | -0.44 | 0.89 | 65.6% | 76.3% | 96.8% | 96.3% |
| all | far, averaged | 1,000 | 23.3% | 0.59 | -0.38 | -0.64 | 0.81 | 63.9% | 77.4% | 96.2% | 95.5% |
| all | far, averaged | 5,000 | 17.8% | 0.59 | -0.32 | -0.55 | 0.84 | 65.2% | 78.3% | 96.3% | 95.5% |
| all | far, averaged | 20,000 | 14.4% | 0.56 | -0.28 | -0.50 | 0.87 | 65.0% | 78.2% | 96.6% | 96.0% |

## Bias by sample size, far targets, cost

Average signed error ± Monte Carlo standard error.

| World | Target | 1,000 | 5,000 | 20,000 |
|---|---|---:|---:|---:|
| 0/0 | pushes sponsored | -23.2% ± 0.3 | -17.5% ± 0.2 | -13.0% ± 0.2 |
| 0/0 | much greedier | -13.3% ± 0.4 | -10.1% ± 0.3 | -6.6% ± 0.3 |
| 1/0 | pushes sponsored | -25.2% ± 0.3 | -18.9% ± 0.2 | -14.7% ± 0.2 |
| 1/0 | much greedier | -15.1% ± 0.4 | -9.7% ± 0.3 | -6.7% ± 0.3 |
| 0/0.3 | pushes sponsored | -12.1% ± 0.3 | -7.6% ± 0.3 | -5.3% ± 0.2 |
| 0/0.3 | much greedier | -11.9% ± 0.4 | -8.2% ± 0.3 | -5.9% ± 0.2 |
| 1/0.3 | pushes sponsored | -13.4% ± 0.3 | -9.5% ± 0.2 | -6.0% ± 0.2 |
| 1/0.3 | much greedier | -12.8% ± 0.3 | -8.4% ± 0.3 | -5.9% ± 0.3 |

## How fast each part shrinks, far targets, cost

Slope of the log of each amount on the log of the number of sessions, over 3 sizes, ± bootstrap standard error (1000 resamples of the datasets, seed 35). Shrinking like 1/n gives -1, like 1/sqrt(n) gives -0.5. Blank if the bias is within 3 standard errors of 0 at some size. Spread: the actual standard deviation of the estimates. Reported: the standard error the normal interval uses.

| World | Target | Bias | Spread | Reported standard error |
|---|---|---:|---:|---:|
| 0/0 | pushes sponsored | -0.19 ± 0.01 | -0.10 ± 0.01 | -0.07 ± 0.00 |
| 0/0 | much greedier | -0.23 ± 0.02 | -0.15 ± 0.02 | -0.13 ± 0.01 |
| 1/0 | pushes sponsored | -0.18 ± 0.01 | -0.09 ± 0.01 | -0.08 ± 0.00 |
| 1/0 | much greedier | -0.27 ± 0.02 | -0.09 ± 0.02 | -0.12 ± 0.01 |
| 0/0.3 | pushes sponsored | -0.28 ± 0.01 | -0.16 ± 0.02 | -0.14 ± 0.01 |
| 0/0.3 | much greedier | -0.23 ± 0.02 | -0.14 ± 0.02 | -0.16 ± 0.01 |
| 1/0.3 | pushes sponsored | -0.27 ± 0.01 | -0.14 ± 0.02 | -0.13 ± 0.01 |
| 1/0.3 | much greedier | -0.26 ± 0.02 | -0.08 ± 0.02 | -0.15 ± 0.01 |

## Bias against spread, and where coverage goes, far targets, cost

Coverage of the 95% normal interval as it is, then with its center corrected (the average error removed), its width corrected (the actual spread used as the standard error), and both. The corrections need the truth, so they only show where the misses come from. Correlation: between a dataset's error and its own reported standard error, so a positive value means low estimates come with narrow intervals.

| World | Target | Sessions | Spread | Reported / spread | Bias / spread | Bias / reported | Correlation | Coverage | Center corrected | Width corrected | Both |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0/0 | pushes sponsored | 1,000 | 14.1% | 0.50 | -1.64 | -3.29 | 0.69 | 22.5% | 67.9% | 54.6% | 95.3% |
| 0/0 | pushes sponsored | 5,000 | 11.5% | 0.54 | -1.52 | -2.80 | 0.75 | 28.0% | 72.5% | 61.0% | 95.3% |
| 0/0 | pushes sponsored | 20,000 | 10.4% | 0.54 | -1.25 | -2.30 | 0.82 | 33.2% | 72.0% | 76.0% | 95.0% |
| 0/0 | much greedier | 1,000 | 19.4% | 0.54 | -0.69 | -1.27 | 0.73 | 48.9% | 74.8% | 94.2% | 95.4% |
| 0/0 | much greedier | 5,000 | 14.1% | 0.60 | -0.72 | -1.20 | 0.78 | 51.4% | 76.3% | 93.7% | 95.3% |
| 0/0 | much greedier | 20,000 | 12.6% | 0.57 | -0.53 | -0.93 | 0.82 | 54.2% | 73.6% | 96.3% | 95.6% |
| 1/0 | pushes sponsored | 1,000 | 13.4% | 0.52 | -1.87 | -3.60 | 0.67 | 20.4% | 70.1% | 45.8% | 95.3% |
| 1/0 | pushes sponsored | 5,000 | 11.5% | 0.54 | -1.64 | -3.02 | 0.74 | 24.6% | 72.2% | 55.3% | 95.1% |
| 1/0 | pushes sponsored | 20,000 | 10.1% | 0.54 | -1.45 | -2.66 | 0.80 | 28.7% | 72.2% | 65.6% | 95.0% |
| 1/0 | much greedier | 1,000 | 17.6% | 0.59 | -0.86 | -1.45 | 0.75 | 48.1% | 76.5% | 89.4% | 95.6% |
| 1/0 | much greedier | 5,000 | 16.2% | 0.53 | -0.60 | -1.13 | 0.80 | 49.6% | 73.5% | 95.2% | 95.7% |
| 1/0 | much greedier | 20,000 | 13.6% | 0.54 | -0.49 | -0.92 | 0.82 | 52.8% | 74.6% | 96.8% | 95.5% |
| 0/0.3 | pushes sponsored | 1,000 | 15.5% | 0.55 | -0.78 | -1.43 | 0.82 | 46.4% | 74.1% | 94.4% | 95.5% |
| 0/0.3 | pushes sponsored | 5,000 | 12.8% | 0.54 | -0.60 | -1.11 | 0.87 | 50.8% | 74.3% | 96.8% | 95.8% |
| 0/0.3 | pushes sponsored | 20,000 | 9.6% | 0.58 | -0.55 | -0.96 | 0.90 | 53.5% | 75.4% | 96.7% | 95.6% |
| 0/0.3 | much greedier | 1,000 | 17.8% | 0.57 | -0.67 | -1.17 | 0.79 | 50.9% | 76.4% | 95.6% | 95.6% |
| 0/0.3 | much greedier | 5,000 | 13.6% | 0.59 | -0.60 | -1.03 | 0.84 | 53.9% | 76.7% | 96.4% | 96.0% |
| 0/0.3 | much greedier | 20,000 | 11.6% | 0.55 | -0.51 | -0.93 | 0.89 | 52.7% | 75.0% | 96.0% | 95.9% |
| 1/0.3 | pushes sponsored | 1,000 | 15.4% | 0.55 | -0.87 | -1.59 | 0.84 | 43.3% | 71.6% | 91.5% | 95.0% |
| 1/0.3 | pushes sponsored | 5,000 | 12.0% | 0.56 | -0.80 | -1.42 | 0.87 | 45.4% | 74.9% | 93.2% | 95.8% |
| 1/0.3 | pushes sponsored | 20,000 | 10.3% | 0.55 | -0.58 | -1.05 | 0.89 | 52.2% | 73.9% | 96.9% | 95.5% |
| 1/0.3 | much greedier | 1,000 | 17.2% | 0.59 | -0.75 | -1.26 | 0.79 | 50.0% | 76.1% | 94.3% | 95.4% |
| 1/0.3 | much greedier | 5,000 | 14.6% | 0.56 | -0.58 | -1.03 | 0.83 | 52.0% | 75.6% | 96.1% | 95.9% |
| 1/0.3 | much greedier | 20,000 | 13.4% | 0.49 | -0.44 | -0.90 | 0.84 | 53.2% | 74.2% | 97.3% | 96.4% |
| all | far, averaged | 1,000 | 16.3% | 0.55 | -1.02 | -1.88 | 0.76 | 41.3% | 73.4% | 82.5% | 95.4% |
| all | far, averaged | 5,000 | 13.3% | 0.56 | -0.88 | -1.59 | 0.81 | 44.5% | 74.5% | 86.0% | 95.6% |
| all | far, averaged | 20,000 | 11.5% | 0.54 | -0.72 | -1.33 | 0.85 | 47.6% | 73.9% | 90.2% | 95.6% |

## Near targets, for comparison

The largest bias, in size, over the 3 near targets and 4 worlds, ± its Monte Carlo standard error. It is the largest of many cells, so it overstates a typical one.

| Kind | 1,000 | 5,000 | 20,000 |
|---|---:|---:|---:|
| reward | -0.19% ± 0.06 | -0.21% ± 0.03 | -0.18% ± 0.02 |
| cost | +0.15% ± 0.05 | -0.11% ± 0.02 | -0.10% ± 0.01 |
