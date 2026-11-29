5 catalogs, 30 logged datasets per catalog and size (150 per row), truth from 100,000 sessions per candidate and catalog. World: `hidden_appeal=1`, `appeal_sponsored_shift=1` (sponsored items are more appealing, so reward rises with sponsored exposure). Logging policy: the default softmax (history 1, quality 1, sponsored 0, temperature 1).

Candidates: 16 softmax policies, history weight 1, 4 × sponsored weight 0, 0.5, 1, 1.5 × temperature 1, 0.5, quality weight 1. Names read `h{history} s{sponsored} t{temperature}`; `h1 s0 t1` is the logging policy. Budgets: 2 and 2.5 times the logging policy's true cost (sponsored exposure), per catalog.

For each dataset and method, the pick is the candidate with the best estimated reward among those whose cost bound is at most the budget, or the logging policy if none passes. The bound is the point estimate ("point"), the estimate plus z plug-in standard errors at the given one-sided level, or the true cost ("true cost", which isolates the reward estimate's part). Reward and cost use the same estimator.

- **Broke:** the pick's true cost is above the budget.
- **Regret:** (best truly feasible reward - pick's true reward) / best truly feasible reward. Negative when a pick that breaks the budget earns more than any feasible one.
- **Best:** the pick is the best truly feasible candidate.
- **Single:** the share of truly infeasible candidates whose own bound passes, i.e. the one policy at a time false approval rate at this budget, averaged over those candidates. **Any:** at least one infeasible candidate passes.

Every rate is ± one Monte Carlo standard error over the 150 datasets, which are not independent across rows (the same datasets serve every method). The truth's own standard error is at most 0.29% of a true value. Small sample: a rate near 50% has a standard error of about 4 points.

## True values (catalog 0)

| Candidate | Reward | Cost | Fits 2× budget? | Fits 2.5× budget? |
|---|---:|---:|---|---|
| h1 s0 t1 | 1.035 | 1.590 | yes | yes |
| h1 s0 t0.5 | 1.122 | 1.541 | yes | yes |
| h1 s0.5 t1 | 1.125 | 2.412 | yes | yes |
| h1 s0.5 t0.5 | 1.325 | 3.365 | no | yes |
| h1 s1 t1 | 1.228 | 3.482 | no | yes |
| h1 s1 t0.5 | 1.593 | 6.012 | no | no |
| h1 s1.5 t1 | 1.362 | 4.776 | no | no |
| h1 s1.5 t0.5 | 1.836 | 8.549 | no | no |
| h4 s0 t1 | 1.041 | 1.600 | yes | yes |
| h4 s0 t0.5 | 1.147 | 1.561 | yes | yes |
| h4 s0.5 t1 | 1.132 | 2.418 | yes | yes |
| h4 s0.5 t0.5 | 1.360 | 3.418 | no | yes |
| h4 s1 t1 | 1.248 | 3.503 | no | yes |
| h4 s1 t0.5 | 1.654 | 6.078 | no | no |
| h4 s1.5 t1 | 1.371 | 4.785 | no | no |
| h4 s1.5 t0.5 | 1.921 | 8.608 | no | no |

Best truly feasible candidate at 2× per catalog: `h4 s0 t0.5`, `h4 s0.5 t0.5`, `h4 s0.5 t0.5`, `h4 s0.5 t1`, `h4 s0.5 t1`.
Best truly feasible candidate at 2.5× per catalog: `h4 s0.5 t0.5`, `h4 s0.5 t0.5`, `h4 s0.5 t0.5`, `h4 s0.5 t0.5`, `h4 s0.5 t0.5`.

## Budget 2× the logging policy's cost, 1,000 sessions

| Estimator | Cost bound | Broke | Regret | Best | Single | Any |
|---|---|---:|---:|---:|---:|---:|
| IPS | point | 10 ± 2% | 5.0 ± 0.8% | 8 ± 2% | 90 ± 2% | 99 ± 1% |
| IPS | 80% | 0 ± 0% | 7.7 ± 0.5% | 5 ± 2% | 82 ± 2% | 99 ± 1% |
| IPS | 90% | 0 ± 0% | 7.7 ± 0.5% | 5 ± 2% | 80 ± 2% | 99 ± 1% |
| IPS | 95% | 0 ± 0% | 8.0 ± 0.5% | 6 ± 2% | 78 ± 2% | 99 ± 1% |
| IPS | 99% | 0 ± 0% | 8.3 ± 0.5% | 5 ± 2% | 75 ± 2% | 98 ± 1% |
| SNIPS | point | 21 ± 3% | 2.0 ± 1.0% | 9 ± 2% | 90 ± 2% | 99 ± 1% |
| SNIPS | 80% | 10 ± 2% | 3.9 ± 0.9% | 11 ± 3% | 84 ± 2% | 99 ± 1% |
| SNIPS | 90% | 7 ± 2% | 4.6 ± 0.9% | 11 ± 3% | 82 ± 2% | 99 ± 1% |
| SNIPS | 95% | 5 ± 2% | 5.2 ± 0.8% | 11 ± 3% | 79 ± 2% | 99 ± 1% |
| SNIPS | 99% | 4 ± 2% | 5.6 ± 0.8% | 11 ± 3% | 75 ± 2% | 99 ± 1% |
| PDIS | point | 34 ± 4% | -4.7 ± 1.6% | 16 ± 3% | 72 ± 3% | 97 ± 1% |
| PDIS | 80% | 16 ± 3% | 1.0 ± 1.1% | 21 ± 3% | 57 ± 3% | 89 ± 3% |
| PDIS | 90% | 9 ± 2% | 2.8 ± 0.9% | 23 ± 3% | 51 ± 3% | 85 ± 3% |
| PDIS | 95% | 6 ± 2% | 4.1 ± 0.7% | 23 ± 3% | 47 ± 3% | 84 ± 3% |
| PDIS | 99% | 3 ± 1% | 5.2 ± 0.6% | 22 ± 3% | 40 ± 3% | 78 ± 3% |
| SNPDIS | point | 43 ± 4% | -6.8 ± 1.4% | 15 ± 3% | 71 ± 2% | 99 ± 1% |
| SNPDIS | 80% | 30 ± 4% | -3.7 ± 1.3% | 18 ± 3% | 58 ± 3% | 95 ± 2% |
| SNPDIS | 90% | 26 ± 4% | -2.8 ± 1.3% | 22 ± 3% | 53 ± 3% | 93 ± 2% |
| SNPDIS | 95% | 21 ± 3% | -1.6 ± 1.3% | 25 ± 4% | 48 ± 3% | 89 ± 3% |
| SNPDIS | 99% | 13 ± 3% | 1.1 ± 1.1% | 28 ± 4% | 40 ± 3% | 85 ± 3% |
| IPS | true cost | 0 ± 0% | 6.1 ± 0.5% | 15 ± 3% | n/a | n/a |
| SNIPS | true cost | 0 ± 0% | 5.4 ± 0.5% | 17 ± 3% | n/a | n/a |
| PDIS | true cost | 0 ± 0% | 3.7 ± 0.4% | 31 ± 4% | n/a | n/a |
| SNPDIS | true cost | 0 ± 0% | 2.9 ± 0.3% | 35 ± 4% | n/a | n/a |

## Budget 2.5× the logging policy's cost, 1,000 sessions

| Estimator | Cost bound | Broke | Regret | Best | Single | Any |
|---|---|---:|---:|---:|---:|---:|
| IPS | point | 2 ± 1% | 14.9 ± 0.6% | 4 ± 2% | 95 ± 1% | 99 ± 1% |
| IPS | 80% | 1 ± 1% | 16.5 ± 0.6% | 1 ± 1% | 92 ± 1% | 99 ± 1% |
| IPS | 90% | 0 ± 0% | 17.2 ± 0.4% | 1 ± 1% | 89 ± 2% | 98 ± 1% |
| IPS | 95% | 0 ± 0% | 17.6 ± 0.4% | 0 ± 0% | 88 ± 2% | 98 ± 1% |
| IPS | 99% | 0 ± 0% | 17.9 ± 0.4% | 0 ± 0% | 87 ± 2% | 97 ± 1% |
| SNIPS | point | 5 ± 2% | 11.5 ± 0.8% | 7 ± 2% | 98 ± 1% | 100 ± 0% |
| SNIPS | 80% | 5 ± 2% | 12.6 ± 0.7% | 5 ± 2% | 96 ± 1% | 99 ± 1% |
| SNIPS | 90% | 4 ± 2% | 13.0 ± 0.7% | 5 ± 2% | 95 ± 1% | 99 ± 1% |
| SNIPS | 95% | 3 ± 1% | 13.2 ± 0.7% | 5 ± 2% | 94 ± 1% | 99 ± 1% |
| SNIPS | 99% | 2 ± 1% | 14.2 ± 0.7% | 4 ± 2% | 91 ± 1% | 99 ± 1% |
| PDIS | point | 13 ± 3% | 5.0 ± 1.2% | 10 ± 2% | 84 ± 2% | 96 ± 2% |
| PDIS | 80% | 7 ± 2% | 7.8 ± 1.0% | 9 ± 2% | 73 ± 3% | 89 ± 3% |
| PDIS | 90% | 4 ± 2% | 9.0 ± 0.8% | 11 ± 3% | 69 ± 3% | 87 ± 3% |
| PDIS | 95% | 2 ± 1% | 10.0 ± 0.8% | 11 ± 3% | 65 ± 3% | 85 ± 3% |
| PDIS | 99% | 1 ± 1% | 12.0 ± 0.6% | 9 ± 2% | 59 ± 3% | 80 ± 3% |
| SNPDIS | point | 17 ± 3% | 2.3 ± 1.0% | 19 ± 3% | 95 ± 1% | 100 ± 0% |
| SNPDIS | 80% | 13 ± 3% | 2.8 ± 1.0% | 19 ± 3% | 90 ± 2% | 99 ± 1% |
| SNPDIS | 90% | 9 ± 2% | 3.7 ± 1.0% | 19 ± 3% | 86 ± 2% | 99 ± 1% |
| SNPDIS | 95% | 9 ± 2% | 3.8 ± 1.0% | 19 ± 3% | 83 ± 2% | 99 ± 1% |
| SNPDIS | 99% | 10 ± 2% | 3.8 ± 1.1% | 19 ± 3% | 76 ± 2% | 97 ± 1% |
| IPS | true cost | 0 ± 0% | 13.4 ± 0.6% | 7 ± 2% | n/a | n/a |
| SNIPS | true cost | 0 ± 0% | 12.1 ± 0.6% | 7 ± 2% | n/a | n/a |
| PDIS | true cost | 0 ± 0% | 8.0 ± 0.6% | 12 ± 3% | n/a | n/a |
| SNPDIS | true cost | 0 ± 0% | 6.0 ± 0.5% | 21 ± 3% | n/a | n/a |

## Budget 2× the logging policy's cost, 5,000 sessions

| Estimator | Cost bound | Broke | Regret | Best | Single | Any |
|---|---|---:|---:|---:|---:|---:|
| IPS | point | 13 ± 3% | 3.4 ± 0.8% | 17 ± 3% | 90 ± 1% | 100 ± 0% |
| IPS | 80% | 2 ± 1% | 5.8 ± 0.5% | 17 ± 3% | 80 ± 2% | 99 ± 1% |
| IPS | 90% | 1 ± 1% | 6.1 ± 0.5% | 17 ± 3% | 77 ± 2% | 99 ± 1% |
| IPS | 95% | 0 ± 0% | 6.3 ± 0.5% | 18 ± 3% | 74 ± 2% | 99 ± 1% |
| IPS | 99% | 0 ± 0% | 6.5 ± 0.5% | 14 ± 3% | 68 ± 2% | 98 ± 1% |
| SNIPS | point | 28 ± 4% | 0.0 ± 1.0% | 16 ± 3% | 88 ± 2% | 100 ± 0% |
| SNIPS | 80% | 12 ± 3% | 2.9 ± 0.7% | 23 ± 3% | 78 ± 2% | 99 ± 1% |
| SNIPS | 90% | 11 ± 3% | 3.3 ± 0.7% | 23 ± 3% | 75 ± 2% | 99 ± 1% |
| SNIPS | 95% | 7 ± 2% | 3.9 ± 0.7% | 23 ± 3% | 71 ± 2% | 99 ± 1% |
| SNIPS | 99% | 6 ± 2% | 4.1 ± 0.6% | 24 ± 3% | 65 ± 2% | 99 ± 1% |
| PDIS | point | 48 ± 4% | -8.1 ± 1.4% | 18 ± 3% | 62 ± 3% | 95 ± 2% |
| PDIS | 80% | 29 ± 4% | -2.5 ± 1.1% | 26 ± 4% | 44 ± 3% | 87 ± 3% |
| PDIS | 90% | 20 ± 3% | 0.3 ± 0.9% | 31 ± 4% | 39 ± 2% | 83 ± 3% |
| PDIS | 95% | 15 ± 3% | 1.4 ± 0.8% | 33 ± 4% | 35 ± 2% | 81 ± 3% |
| PDIS | 99% | 9 ± 2% | 2.9 ± 0.7% | 33 ± 4% | 28 ± 2% | 75 ± 4% |
| SNPDIS | point | 46 ± 4% | -9.1 ± 1.4% | 30 ± 4% | 52 ± 2% | 94 ± 2% |
| SNPDIS | 80% | 35 ± 4% | -6.9 ± 1.4% | 33 ± 4% | 40 ± 2% | 89 ± 3% |
| SNPDIS | 90% | 30 ± 4% | -5.0 ± 1.4% | 32 ± 4% | 34 ± 2% | 83 ± 3% |
| SNPDIS | 95% | 25 ± 4% | -4.5 ± 1.5% | 33 ± 4% | 28 ± 2% | 77 ± 3% |
| SNPDIS | 99% | 17 ± 3% | -1.1 ± 1.2% | 35 ± 4% | 22 ± 2% | 69 ± 4% |
| IPS | true cost | 0 ± 0% | 5.0 ± 0.5% | 24 ± 3% | n/a | n/a |
| SNIPS | true cost | 0 ± 0% | 4.1 ± 0.4% | 30 ± 4% | n/a | n/a |
| PDIS | true cost | 0 ± 0% | 2.0 ± 0.3% | 44 ± 4% | n/a | n/a |
| SNPDIS | true cost | 0 ± 0% | 1.4 ± 0.2% | 53 ± 4% | n/a | n/a |

## Budget 2.5× the logging policy's cost, 5,000 sessions

| Estimator | Cost bound | Broke | Regret | Best | Single | Any |
|---|---|---:|---:|---:|---:|---:|
| IPS | point | 2 ± 1% | 13.5 ± 0.6% | 3 ± 1% | 96 ± 1% | 100 ± 0% |
| IPS | 80% | 0 ± 0% | 15.1 ± 0.4% | 3 ± 1% | 91 ± 1% | 99 ± 1% |
| IPS | 90% | 0 ± 0% | 16.0 ± 0.4% | 1 ± 1% | 89 ± 2% | 99 ± 1% |
| IPS | 95% | 0 ± 0% | 16.1 ± 0.4% | 1 ± 1% | 87 ± 2% | 99 ± 1% |
| IPS | 99% | 0 ± 0% | 16.3 ± 0.4% | 1 ± 1% | 86 ± 2% | 99 ± 1% |
| SNIPS | point | 4 ± 2% | 10.0 ± 0.6% | 9 ± 2% | 98 ± 1% | 100 ± 0% |
| SNIPS | 80% | 4 ± 2% | 10.3 ± 0.6% | 10 ± 2% | 97 ± 1% | 100 ± 0% |
| SNIPS | 90% | 3 ± 1% | 10.9 ± 0.6% | 9 ± 2% | 94 ± 1% | 100 ± 0% |
| SNIPS | 95% | 2 ± 1% | 11.4 ± 0.6% | 9 ± 2% | 92 ± 1% | 100 ± 0% |
| SNIPS | 99% | 1 ± 1% | 12.2 ± 0.6% | 6 ± 2% | 88 ± 2% | 100 ± 0% |
| PDIS | point | 19 ± 3% | 0.7 ± 1.0% | 23 ± 3% | 81 ± 2% | 97 ± 1% |
| PDIS | 80% | 7 ± 2% | 3.7 ± 0.8% | 21 ± 3% | 68 ± 3% | 89 ± 3% |
| PDIS | 90% | 5 ± 2% | 5.2 ± 0.8% | 19 ± 3% | 63 ± 3% | 89 ± 3% |
| PDIS | 95% | 4 ± 2% | 6.2 ± 0.7% | 18 ± 3% | 60 ± 3% | 87 ± 3% |
| PDIS | 99% | 1 ± 1% | 7.9 ± 0.6% | 16 ± 3% | 52 ± 3% | 79 ± 3% |
| SNPDIS | point | 23 ± 3% | -1.7 ± 1.0% | 29 ± 4% | 90 ± 2% | 99 ± 1% |
| SNPDIS | 80% | 21 ± 3% | -1.8 ± 1.1% | 29 ± 4% | 82 ± 2% | 99 ± 1% |
| SNPDIS | 90% | 15 ± 3% | -0.5 ± 1.0% | 31 ± 4% | 76 ± 2% | 98 ± 1% |
| SNPDIS | 95% | 14 ± 3% | 0.1 ± 1.0% | 31 ± 4% | 71 ± 2% | 96 ± 2% |
| SNPDIS | 99% | 9 ± 2% | 1.8 ± 1.0% | 29 ± 4% | 64 ± 3% | 91 ± 2% |
| IPS | true cost | 0 ± 0% | 12.4 ± 0.6% | 9 ± 2% | n/a | n/a |
| SNIPS | true cost | 0 ± 0% | 10.0 ± 0.6% | 11 ± 3% | n/a | n/a |
| PDIS | true cost | 0 ± 0% | 5.0 ± 0.4% | 26 ± 4% | n/a | n/a |
| SNPDIS | true cost | 0 ± 0% | 3.4 ± 0.3% | 36 ± 4% | n/a | n/a |

## What gets picked (5,000 sessions, point estimate)

Share of datasets in which each candidate is picked, for each budget and estimator. Candidates never picked are left out.

| Candidate | Fits 2× (catalog 0)? | IPS | SNIPS | PDIS | SNPDIS |
|---|---|---:|---:|---:|---:|
| h1 s0 t0.5 | yes | 20% | 14% | 5% | 2% |
| h1 s0.5 t1 | yes | 23% | 15% | 3% | 2% |
| h1 s0.5 t0.5 | no | 3% | 13% | 25% | 21% |
| h1 s1 t1 | no | 3% | 6% | 5% | 3% |
| h1 s1 t0.5 | no | 1% | 1% | 3% | 2% |
| h1 s1.5 t1 | no | 1% | 1% | 0% | 0% |
| h1 s1.5 t0.5 | no | 0% | 0% | 3% | 3% |
| h4 s0 t0.5 | yes | 19% | 15% | 14% | 11% |
| h4 s0.5 t1 | yes | 25% | 23% | 14% | 15% |
| h4 s0.5 t0.5 | no | 2% | 8% | 19% | 32% |
| h4 s1 t1 | no | 3% | 5% | 3% | 4% |
| h4 s1 t0.5 | no | 1% | 1% | 3% | 1% |
| h4 s1.5 t1 | no | 0% | 0% | 1% | 0% |
| h4 s1.5 t0.5 | no | 0% | 0% | 2% | 3% |

| Candidate | Fits 2.5× (catalog 0)? | IPS | SNIPS | PDIS | SNPDIS |
|---|---|---:|---:|---:|---:|
| h1 s0 t0.5 | yes | 19% | 12% | 1% | 1% |
| h1 s0.5 t1 | yes | 20% | 11% | 1% | 1% |
| h1 s0.5 t0.5 | yes | 7% | 17% | 25% | 30% |
| h1 s1 t1 | yes | 8% | 12% | 10% | 4% |
| h1 s1 t0.5 | no | 0% | 0% | 4% | 3% |
| h1 s1.5 t1 | no | 1% | 1% | 2% | 5% |
| h1 s1.5 t0.5 | no | 0% | 0% | 3% | 4% |
| h4 s0 t0.5 | yes | 17% | 12% | 7% | 4% |
| h4 s0.5 t1 | yes | 21% | 18% | 5% | 1% |
| h4 s0.5 t0.5 | yes | 3% | 9% | 23% | 29% |
| h4 s1 t1 | yes | 4% | 5% | 9% | 7% |
| h4 s1 t0.5 | no | 1% | 1% | 5% | 6% |
| h4 s1.5 t1 | no | 1% | 2% | 2% | 3% |
| h4 s1.5 t0.5 | no | 0% | 0% | 2% | 2% |

Finished in 798 s with seed 4004.
