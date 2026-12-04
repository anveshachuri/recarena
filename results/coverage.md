5 catalogs, 500 logged datasets per catalog, world and size, 500 bootstrap resamples (DR on 200 datasets at sizes [1000, 5000]), truth from 500,000 sessions per policy. Seed 14. Nominal coverage is 95%.

## Reward vs cost: reward, baseline world, coverage pooled over catalogs

| Estimator | Method | Targets | 1,000 | 5,000 | 20,000 |
|---|---|---|---:|---:|---:|
| IPS | normal | near | 94.3% | 95.0% | 93.3% |
| IPS | normal | far | 27.4% | 30.5% | 33.7% |
| IPS | percentile | near | 94.2% | 94.8% | 93.2% |
| IPS | percentile | far | 29.6% | 32.5% | 36.0% |
| IPS | studentized | near | 94.2% | 95.0% | 92.9% |
| IPS | studentized | far | 52.3% | 52.9% | 54.4% |
| IPS | bernstein | near | 100.0% | 100.0% | 100.0% |
| IPS | bernstein | far | 70.5% | 77.5% | 81.8% |
| IPS | ess | near | 94.6% | 95.1% | 93.3% |
| IPS | ess | far | 37.0% | 37.7% | 38.8% |
| SNIPS | normal | near | 94.6% | 95.3% | 93.1% |
| SNIPS | normal | far | 30.5% | 32.6% | 34.1% |
| SNIPS | percentile | near | 94.5% | 95.0% | 93.0% |
| SNIPS | percentile | far | 31.8% | 32.7% | 34.7% |
| SNIPS | studentized | near | 94.3% | 95.2% | 92.8% |
| SNIPS | studentized | far | 50.8% | 51.4% | 50.7% |
| SNIPS | ess | near | 94.9% | 95.4% | 93.2% |
| SNIPS | ess | far | 45.2% | 43.0% | 41.9% |
| PDIS | normal | near | 95.0% | 95.6% | 93.6% |
| PDIS | normal | far | 56.7% | 59.5% | 58.5% |
| PDIS | percentile | near | 94.7% | 95.1% | 93.4% |
| PDIS | percentile | far | 59.6% | 62.2% | 61.2% |
| PDIS | studentized | near | 94.6% | 95.3% | 93.1% |
| PDIS | studentized | far | 70.7% | 72.5% | 71.9% |
| PDIS | bernstein | near | 100.0% | 100.0% | 100.0% |
| PDIS | bernstein | far | 97.1% | 97.8% | 98.3% |
| SNPDIS | normal | near | 95.0% | 95.5% | 93.6% |
| SNPDIS | normal | far | 59.7% | 63.0% | 61.8% |
| SNPDIS | percentile | near | 94.9% | 95.2% | 93.1% |
| SNPDIS | percentile | far | 66.4% | 67.8% | 65.7% |
| SNPDIS | studentized | near | 94.5% | 95.3% | 93.2% |
| SNPDIS | studentized | far | 70.9% | 72.8% | 71.6% |
| DR | normal | near | 94.4% | 95.7% |  |
| DR | normal | far | 94.7% | 94.5% |  |
| DR | percentile | near | 94.5% | 95.5% |  |
| DR | percentile | far | 88.1% | 90.1% |  |
| DR | studentized | near | 94.4% | 95.4% |  |
| DR | studentized | far | 85.7% | 85.5% |  |
| DR | bernstein | near | 100.0% | 100.0% |  |
| DR | bernstein | far | 100.0% | 100.0% |  |

## Reward vs cost: cost, baseline world, coverage pooled over catalogs

| Estimator | Method | Targets | 1,000 | 5,000 | 20,000 |
|---|---|---|---:|---:|---:|
| IPS | normal | near | 94.3% | 94.8% | 94.4% |
| IPS | normal | far | 28.1% | 30.5% | 34.4% |
| IPS | percentile | near | 94.0% | 94.3% | 94.4% |
| IPS | percentile | far | 30.2% | 32.9% | 36.8% |
| IPS | studentized | near | 93.9% | 94.3% | 94.1% |
| IPS | studentized | far | 53.0% | 54.7% | 57.5% |
| IPS | bernstein | near | 100.0% | 100.0% | 100.0% |
| IPS | bernstein | far | 72.4% | 78.1% | 80.8% |
| IPS | ess | near | 94.4% | 94.8% | 94.5% |
| IPS | ess | far | 35.3% | 36.4% | 39.9% |
| SNIPS | normal | near | 94.6% | 94.9% | 94.9% |
| SNIPS | normal | far | 21.6% | 25.2% | 28.5% |
| SNIPS | percentile | near | 94.2% | 94.4% | 94.6% |
| SNIPS | percentile | far | 21.1% | 24.0% | 27.9% |
| SNIPS | studentized | near | 94.0% | 94.3% | 94.4% |
| SNIPS | studentized | far | 45.5% | 48.6% | 52.5% |
| SNIPS | ess | near | 94.7% | 95.0% | 94.9% |
| SNIPS | ess | far | 34.0% | 33.9% | 36.0% |
| PDIS | normal | near | 94.8% | 94.9% | 95.0% |
| PDIS | normal | far | 49.5% | 51.9% | 54.1% |
| PDIS | percentile | near | 94.4% | 94.5% | 94.8% |
| PDIS | percentile | far | 52.6% | 54.9% | 56.7% |
| PDIS | studentized | near | 94.2% | 94.4% | 94.5% |
| PDIS | studentized | far | 66.9% | 67.5% | 68.8% |
| PDIS | bernstein | near | 100.0% | 100.0% | 100.0% |
| PDIS | bernstein | far | 94.9% | 95.6% | 96.4% |
| SNPDIS | normal | near | 94.7% | 94.9% | 95.0% |
| SNPDIS | normal | far | 35.7% | 39.7% | 43.7% |
| SNPDIS | percentile | near | 94.3% | 94.6% | 94.9% |
| SNPDIS | percentile | far | 35.3% | 38.1% | 42.4% |
| SNPDIS | studentized | near | 94.2% | 94.6% | 94.5% |
| SNPDIS | studentized | far | 56.3% | 58.0% | 61.0% |
| DR | normal | near | 94.7% | 95.0% |  |
| DR | normal | far | 93.5% | 96.9% |  |
| DR | percentile | near | 94.3% | 94.7% |  |
| DR | percentile | far | 87.3% | 92.1% |  |
| DR | studentized | near | 94.6% | 94.7% |  |
| DR | studentized | far | 84.7% | 87.9% |  |
| DR | bernstein | near | 100.0% | 100.0% |  |
| DR | bernstein | far | 100.0% | 100.0% |  |

## Every world, far targets, reward, 20,000 sessions

| World (appeal/annoyance) | Model | Estimator | Method | Coverage | Misses low | Misses high | Median width | Too wide |
|---|---|---|---|---:|---:|---:|---:|---:|
| 0/0 | none | IPS | normal | 33.7% | 66.3% | 0.0% | 48.0% | 24.1% |
| 0/0 | none | IPS | percentile | 36.0% | 64.0% | 0.0% | 46.5% | 22.6% |
| 0/0 | none | IPS | studentized | 54.4% | 45.6% | 0.1% | 73.9% | 42.2% |
| 0/0 | none | IPS | bernstein | 81.8% | 18.2% | 0.0% | 262.9% | 87.1% |
| 0/0 | none | IPS | ess | 38.8% | 61.2% | 0.0% | 58.1% | 33.2% |
| 0/0 | none | SNIPS | normal | 34.1% | 64.3% | 1.6% | 37.7% | 9.7% |
| 0/0 | none | SNIPS | percentile | 34.7% | 65.3% | 0.0% | 36.6% | 8.2% |
| 0/0 | none | SNIPS | studentized | 50.7% | 48.4% | 0.9% | 51.5% | 27.9% |
| 0/0 | none | SNIPS | ess | 41.9% | 58.1% | 0.0% | 46.5% | 21.4% |
| 0/0 | none | PDIS | normal | 58.5% | 41.5% | 0.0% | 28.5% | 9.5% |
| 0/0 | none | PDIS | percentile | 61.2% | 38.7% | 0.0% | 28.0% | 8.8% |
| 0/0 | none | PDIS | studentized | 71.9% | 28.0% | 0.1% | 35.3% | 19.5% |
| 0/0 | none | PDIS | bernstein | 98.3% | 1.7% | 0.0% | 145.8% | 69.3% |
| 0/0 | none | SNPDIS | normal | 61.8% | 36.8% | 1.4% | 26.0% | 2.4% |
| 0/0 | none | SNPDIS | percentile | 65.7% | 34.2% | 0.1% | 25.4% | 1.6% |
| 0/0 | none | SNPDIS | studentized | 71.6% | 27.3% | 1.1% | 31.6% | 13.6% |
| 1/0 | none | IPS | normal | 31.4% | 68.6% | 0.0% | 46.2% | 23.5% |
| 1/0 | none | IPS | percentile | 34.1% | 65.9% | 0.0% | 45.0% | 22.3% |
| 1/0 | none | IPS | studentized | 53.3% | 46.7% | 0.0% | 74.0% | 41.9% |
| 1/0 | none | IPS | bernstein | 80.1% | 19.9% | 0.0% | 258.2% | 86.8% |
| 1/0 | none | IPS | ess | 37.9% | 62.1% | 0.0% | 57.3% | 32.6% |
| 1/0 | none | SNIPS | normal | 31.6% | 66.9% | 1.5% | 36.5% | 8.4% |
| 1/0 | none | SNIPS | percentile | 32.1% | 67.9% | 0.0% | 35.5% | 6.7% |
| 1/0 | none | SNIPS | studentized | 50.6% | 48.7% | 0.7% | 51.1% | 27.1% |
| 1/0 | none | SNIPS | ess | 40.3% | 59.7% | 0.0% | 45.9% | 20.5% |
| 1/0 | none | PDIS | normal | 58.4% | 41.6% | 0.0% | 29.8% | 9.5% |
| 1/0 | none | PDIS | percentile | 61.2% | 38.7% | 0.1% | 29.2% | 8.8% |
| 1/0 | none | PDIS | studentized | 71.0% | 28.7% | 0.3% | 37.0% | 20.9% |
| 1/0 | none | PDIS | bernstein | 97.8% | 2.2% | 0.0% | 152.4% | 70.3% |
| 1/0 | none | SNPDIS | normal | 60.8% | 37.6% | 1.6% | 26.2% | 2.1% |
| 1/0 | none | SNPDIS | percentile | 64.8% | 35.1% | 0.1% | 25.6% | 1.4% |
| 1/0 | none | SNPDIS | studentized | 70.2% | 28.3% | 1.5% | 32.4% | 12.9% |
| 0/0.3 | none | IPS | normal | 44.0% | 56.0% | 0.0% | 50.1% | 23.3% |
| 0/0.3 | none | IPS | percentile | 47.0% | 53.0% | 0.0% | 48.8% | 21.8% |
| 0/0.3 | none | IPS | studentized | 64.1% | 35.9% | 0.1% | 72.9% | 39.3% |
| 0/0.3 | none | IPS | bernstein | 92.1% | 7.9% | 0.0% | 270.0% | 90.8% |
| 0/0.3 | none | IPS | ess | 48.4% | 51.6% | 0.0% | 58.3% | 30.8% |
| 0/0.3 | none | SNIPS | normal | 43.5% | 55.4% | 1.2% | 36.3% | 9.6% |
| 0/0.3 | none | SNIPS | percentile | 44.8% | 55.2% | 0.0% | 35.1% | 7.4% |
| 0/0.3 | none | SNIPS | studentized | 60.2% | 39.3% | 0.4% | 47.5% | 25.1% |
| 0/0.3 | none | SNIPS | ess | 50.7% | 49.3% | 0.0% | 42.8% | 17.8% |
| 0/0.3 | none | PDIS | normal | 69.1% | 30.9% | 0.0% | 25.0% | 5.6% |
| 0/0.3 | none | PDIS | percentile | 71.5% | 28.4% | 0.1% | 24.5% | 4.8% |
| 0/0.3 | none | PDIS | studentized | 78.2% | 21.6% | 0.2% | 29.1% | 13.5% |
| 0/0.3 | none | PDIS | bernstein | 99.5% | 0.5% | 0.0% | 122.0% | 61.5% |
| 0/0.3 | none | SNPDIS | normal | 69.7% | 29.8% | 0.5% | 22.3% | 2.3% |
| 0/0.3 | none | SNPDIS | percentile | 72.4% | 27.5% | 0.1% | 21.8% | 1.4% |
| 0/0.3 | none | SNPDIS | studentized | 77.5% | 22.0% | 0.5% | 25.8% | 9.6% |
| 1/0.3 | none | IPS | normal | 42.8% | 57.2% | 0.0% | 49.1% | 23.3% |
| 1/0.3 | none | IPS | percentile | 45.2% | 54.8% | 0.0% | 47.8% | 22.0% |
| 1/0.3 | none | IPS | studentized | 61.8% | 38.1% | 0.1% | 69.7% | 39.4% |
| 1/0.3 | none | IPS | bernstein | 90.9% | 9.1% | 0.0% | 262.9% | 90.7% |
| 1/0.3 | none | IPS | ess | 46.8% | 53.2% | 0.0% | 57.1% | 30.5% |
| 1/0.3 | none | SNIPS | normal | 41.1% | 57.6% | 1.4% | 35.4% | 8.9% |
| 1/0.3 | none | SNIPS | percentile | 42.4% | 57.6% | 0.0% | 34.1% | 7.5% |
| 1/0.3 | none | SNIPS | studentized | 58.4% | 41.0% | 0.6% | 47.1% | 25.0% |
| 1/0.3 | none | SNIPS | ess | 48.2% | 51.7% | 0.0% | 41.4% | 18.2% |
| 1/0.3 | none | PDIS | normal | 67.0% | 33.0% | 0.0% | 25.5% | 6.5% |
| 1/0.3 | none | PDIS | percentile | 68.9% | 31.0% | 0.0% | 25.0% | 5.8% |
| 1/0.3 | none | PDIS | studentized | 76.8% | 22.9% | 0.3% | 30.0% | 15.5% |
| 1/0.3 | none | PDIS | bernstein | 99.2% | 0.8% | 0.0% | 125.4% | 63.0% |
| 1/0.3 | none | SNPDIS | normal | 67.6% | 31.5% | 0.9% | 22.5% | 2.1% |
| 1/0.3 | none | SNPDIS | percentile | 70.1% | 29.8% | 0.1% | 21.9% | 1.3% |
| 1/0.3 | none | SNPDIS | studentized | 75.5% | 23.6% | 0.9% | 26.4% | 11.0% |

Coverage in a single cell has a Monte Carlo standard error of about 1.0 points at 95%. Widths are percent of the true value.
