# Can the logs warn you that an estimate is wrong? Summary for the paper (#10)

This file is written by hand from two generated reports and adds no new runs. Every number below is copied from [`warning_signs.md`](warning_signs.md) (the second run: 6 catalogs, 30 logged datasets per scenario, catalog and size, rewards and costs, held-out worlds, seed 4004, 10,203 s on GitHub Actions) or, where marked, from [`warning_signs_first_run.md`](warning_signs_first_run.md) (3 catalogs, 40 datasets, rewards only). The commands are in the README. If those reports are regenerated, this file has to be updated from them.

**Setup in one paragraph.** For each logged dataset and target policy in the stress test, seven signals are computed from the logs alone: the gap between Direct and SNPDIS, the spread across IPS, SNIPS, PDIS, SNPDIS and DR, the mean session weight, the lowest step mean weight, the effective sample size (ESS) as a share of n, the largest session weight's share, and the score test for wrong logged probabilities. An estimate's error is "large" when it is above 10% of the true value. A signal is scored by its AUC (0.5 is a coin flip). To keep tuning away from the data it is scored on, each of the four worlds (hidden appeal on or off, sponsored annoyance on or off) is held out in turn: a single signal's threshold is set to catch 80% of the large errors in the other three worlds, and a combined rule (ridge logistic regression on six signals, all but the score test) is fit on the other three worlds. Single signals' AUC is computed inside each world and averaged, so telling worlds apart cannot raise it.

## Main table: far targets, held out by world

Each cell is 1,000 sessions / 5,000 sessions. ± is a bootstrap standard error over logged datasets with the tuned rules held fixed.

| Estimator, outcome | Large errors | Gap AUC, within world | Gap threshold tuned on other worlds: caught / false alarms | Combined rule AUC, held out | Combined rule AUC, in-sample (optimistic) |
|---|---|---|---|---|---|
| SNPDIS, reward | 73% / 59% | 0.83 ± 0.01 / 0.81 ± 0.01 | 80% / 31%, 79% / 33% | 0.79 ± 0.01 / 0.73 ± 0.01 | 0.82 ± 0.01 / 0.79 ± 0.01 |
| SNPDIS, cost | 80% / 68% | 0.77 ± 0.01 / 0.78 ± 0.01 | 80% / 29%, 80% / 29% | 0.73 ± 0.02 / 0.72 ± 0.01 | 0.76 ± 0.02 / 0.76 ± 0.01 |
| DR, reward | 62% / 50% | 0.66 ± 0.01 / 0.64 ± 0.01 | 80% / 67%, 80% / 74% | 0.70 ± 0.01 / 0.71 ± 0.01 | 0.71 ± 0.01 / 0.71 ± 0.01 |
| DR, cost | 56% / 44% | 0.52 ± 0.01 / 0.49 ± 0.01 | 80% / 79%, 79% / 84% | 0.61 ± 0.01 / 0.62 ± 0.01 | 0.65 ± 0.01 / 0.66 ± 0.01 |
| Direct, reward | 30% / 25% | 0.49 ± 0.03 / 0.55 ± 0.10 | 79% / 83%, 80% / 75% | 0.26 ± 0.01 / 0.27 ± 0.01 | 0.65 ± 0.01 / 0.66 ± 0.01 |
| Direct, cost | 41% / 33% | 0.61 ± 0.02 / 0.82 ± 0.01 | 79% / 66%, 78% / 34% | 0.37 ± 0.01 / 0.55 ± 0.01 | 0.70 ± 0.01 / 0.82 ± 0.01 |

"Large errors" is the share of the 1,800 far cases where that estimator's error was above 10%. The combined rule's held-out AUC is pooled over the four held-out worlds, while the gap's is within world, so the two columns are close but not exactly comparable.

## What works

- **The Direct vs SNPDIS gap warns of SNPDIS's large errors, and a threshold tuned on other worlds carries over.** Inside each world its AUC was 0.83 ± 0.01 and 0.81 ± 0.01 for rewards and 0.77 ± 0.01 and 0.78 ± 0.01 for costs. Tuned on three worlds to catch 80%, it caught 80% and 79% of the held-out world's large reward errors with 31% and 33% false alarms.
- **It held up from the first run.** Pooled over far targets, the first run gave it an AUC of 0.78 ± 0.02 and 0.76 ± 0.02 (first run file); the second run gave 0.82 ± 0.01 and 0.78 ± 0.01.
- **For DR, the ESS share is about as good as the gap on rewards and the best single signal on costs:** within world 0.65 ± 0.01 and 0.67 ± 0.01 for rewards (the gap: 0.66 and 0.64), 0.63 ± 0.01 and 0.66 ± 0.01 for costs (the gap: 0.52 and 0.49). A combined rule added a little for DR's rewards (0.70 and 0.71 held out).

## Honest negative results

- **A combined rule did not beat the gap for SNPDIS.** Held out it reached 0.79 and 0.73 for rewards, against 0.83 and 0.81 for the gap alone. For DR's costs it reached 0.61 and 0.62, below the ESS share.
- **Tuning on other worlds failed badly for Direct.** Held out, the combined rule's AUC for Direct's reward error was 0.26 ± 0.01 and 0.27 ± 0.01, worse than a coin flip, against 0.65 and 0.66 in-sample. Direct's large reward errors sit mostly in one world (81% and 75% of far cases with hidden appeal and annoyance, against 0% to 28% in the other three), so a rule learned without that world points the wrong way in it. No single signal reached above 0.58 inside a world for Direct's reward error.
- **How well a rule works depends on the world.** By held-out world, the combined rule's AUC for SNPDIS's rewards ranged from 0.63 to 0.96 at 1,000 sessions and 0.53 to 0.96 at 5,000. In the world with hidden appeal and annoyance it was 0.63 and 0.53, with false alarms on 60% and 74% of the other cases.
- **The weight signals say "this target is far", not "this estimate is wrong".** An ESS share below 0.2 fired on 100% of far cases with and without a large SNPDIS reward error, at both sizes. Inside each world the four weight signals had AUCs of 0.45 to 0.55 for SNPDIS's rewards.
- **A low mean session weight points the wrong way for DR:** within world 0.33 and 0.32 for rewards, 0.36 and 0.35 for costs. The direction was fixed before either run.
- **The spread across estimators is close to useless.** Inside each world its AUC was 0.41 to 0.55 over SNPDIS, DR and Direct, rewards and costs.
- **The score test does not warn of large errors, as expected.** With exact logged probabilities it fired on 4.4% of 1,800 datasets, near its 5% level, and inside each world its AUC was 0.48 to 0.58. It checks the logged probabilities, not the estimate.
- **Near targets give nothing to warn about.** SNPDIS's error was large in 0% (rounded) of 2,700 near cases at both sizes, so near targets were left out of the held-out analysis.

## What did not run

- Only 4 worlds, so each held-out result is 4 folds; a rule can carry over here and still fail on a fifth world.
- One logging policy, one cutoff for a large error (10%), one 80% catch target, and two sizes (1,000 and 5,000 sessions).
- The ± leaves out the noise in tuning and the variation between catalogs (6 catalogs is too few to measure it).
- IPS, SNIPS and PDIS were scored only on fixed thresholds and pooled AUCs, not held out. The slate-aware estimators (#13, #27) were not used as signals.
- No real logged data; every claim is about this simulator.

## Open question: do the same signals warn when a confidence interval misses?

The plan for the paper asks whether these signals predict when an interval is wrong, not only an estimate. That needs the per-dataset results of the coverage run for #14 ([`coverage.md`](coverage.md)), which this experiment does not join with. It was not tested. Since far-target intervals in that run miss mostly on the low side, the same gap could plausibly warn of a miss, but that is a guess until it is measured.
