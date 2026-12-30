"""Are budget picks safe only because reward and cost share importance weights? (issue #45)

The pick experiment (#33) found that the picked policy broke the budget far less often than single
candidates' own false approval rates suggest. A plausible reason: reward and cost are estimated with
the same importance weights, so a candidate whose cost is underestimated usually has its reward
underestimated too, and the search passes it over.

This experiment tests that by decoupling the two. Each logged dataset of ``n`` sessions is split
into two halves, the first ``n // 2`` sessions (A) and the rest (B). Two ways to pick:

- **shared:** reward and cost both estimated on A, as in ``pick.py`` but on half the data.
- **split:** reward estimated on A, cost on B. The two estimates then share no sessions.

Both use the same number of sessions per estimate and the same reward estimate, so a difference in
how often the pick breaks the budget comes from sharing the weights, not from sample size. It also
reports the correlation, across datasets, between each candidate's reward and cost estimates under
each way. World, candidates, budgets and logging policy are those of ``pick.py``.

python -m recarena.pick_split --catalogs 5 --sizes 2000 10000 --repeats 60 --truth 100000
"""

from __future__ import annotations

import argparse
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .budget import LEVELS, upper_bound
from .data import LoggedData, collect
from .estimators import estimate_all_detailed
from .pick import BUDGET_RATIOS, ESTIMATORS, LOGGING, _pm, candidate_policies, pick, truth_job, world
from .policies import SoftmaxPolicy
from .simulator import Catalog

WAYS = ("shared", "split")


def halves(data: LoggedData) -> tuple[LoggedData, LoggedData]:
    """The first ``n // 2`` sessions and the rest. Sessions are independent, so the halves are too."""
    if data.n < 4:
        raise ValueError(f"need at least 4 sessions to split, got {data.n}")
    cut = data.n // 2
    return data.subset(np.arange(cut)), data.subset(np.arange(cut, data.n))


def correlation(x, y) -> float:
    """Pearson correlation, or NaN when there are fewer than 3 pairs or either side is constant."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if len(x) < 3 or np.std(x) == 0 or np.std(y) == 0:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def estimate_job(job):
    """One logged dataset: per candidate and estimator, the reward on A and the cost (and its
    standard error) on A and on B. Seeded per job."""
    catalog_seed, n, seed = job
    config = world(catalog_seed)
    catalog = Catalog.generate(config)
    rng = np.random.default_rng(seed)
    data = collect(config, catalog, SoftmaxPolicy(catalog, "logging"), n, rng)
    a, b = halves(data)
    out = {}
    for p in candidate_policies(catalog):
        reward_a = estimate_all_detailed(a, a.rewards, p, config.examine_decay, rng, estimators=ESTIMATORS)
        cost_a = estimate_all_detailed(a, a.costs, p, config.examine_decay, rng, estimators=ESTIMATORS)
        cost_b = estimate_all_detailed(b, b.costs, p, config.examine_decay, rng, estimators=ESTIMATORS)
        out[p.name] = {
            e: (
                reward_a[e].value,
                {"shared": (cost_a[e].value, cost_a[e].standard_error()), "split": (cost_b[e].value, cost_b[e].standard_error())},
            )
            for e in ESTIMATORS
        }
    return (catalog_seed, n), out


def run(catalogs: int, sizes: list[int], repeats: int, truth_runs: int, seed: int, workers: int) -> str:
    names = [p.name for p in candidate_policies(Catalog.generate(world()))]
    fallback = names.index(LOGGING)
    truth_keys = [(c, p) for c in range(catalogs) for p in names]
    truth_seeds = np.random.SeedSequence([seed, 0]).spawn(len(truth_keys))
    cells = [(c, n) for c in range(catalogs) for n in sizes]
    job_seeds = np.random.SeedSequence([seed, 1]).spawn(len(cells) * repeats)
    jobs = [cell + (job_seeds[i * repeats + r],) for i, cell in enumerate(cells) for r in range(repeats)]

    with ProcessPoolExecutor(max_workers=workers) as pool:
        truths = dict(pool.map(truth_job, [(c, p, truth_runs, s) for (c, p), s in zip(truth_keys, truth_seeds)]))
        results = list(pool.map(estimate_job, jobs))

    true_reward = {c: np.array([truths[(c, p)].reward for p in names]) for c in range(catalogs)}
    true_cost = {c: np.array([truths[(c, p)].cost for p in names]) for c in range(catalogs)}
    budgets = {(c, b): b * true_cost[c][fallback] for c in range(catalogs) for b in BUDGET_RATIOS}

    # (n, budget ratio, estimator, level, way) -> rows of (broke, relative regret)
    rows: dict[tuple, list] = {}
    # (c, n, estimator, way) -> list over datasets of (reward estimates, cost estimates) per candidate
    pairs: dict[tuple, list] = {}
    for (c, n), out in results:
        for e in ESTIMATORS:
            reward_est = np.array([out[p][e][0] for p in names])
            for way in WAYS:
                cost_est = np.array([out[p][e][1][way][0] for p in names])
                cost_se = np.array([out[p][e][1][way][1] for p in names])
                pairs.setdefault((c, n, e, way), []).append((reward_est, cost_est))
                for b in BUDGET_RATIOS:
                    budget = budgets[(c, b)]
                    feasible = true_cost[c] <= budget
                    best = float(true_reward[c][feasible].max())
                    for lv in LEVELS:
                        bound = np.array([upper_bound(v, s, lv) for v, s in zip(cost_est, cost_se)])
                        i = pick(reward_est, bound, budget, fallback)
                        rows.setdefault((n, b, e, lv, way), []).append(
                            (not feasible[i], (best - true_reward[c][i]) / best)
                        )

    level_names = {lv: ("point" if lv == 0.5 else f"{lv:.0%}") for lv in LEVELS}
    datasets = catalogs * repeats
    truth_se = max(100 * max(v.reward_stderr / v.reward, v.cost_stderr / v.cost) for v in truths.values())
    lines = [
        f"{catalogs} catalogs, {repeats} logged datasets per catalog and size ({datasets} per row), truth from "
        f"{truth_runs:,} sessions per candidate and catalog. World, logging policy, the {len(names)} candidates and "
        f"the budgets ({' and '.join(f'{b:g}' for b in BUDGET_RATIOS)} times the logging policy's true cost) are those "
        "of `python -m recarena.pick` (#33).",
        "",
        "Each dataset of n sessions is split into its first n/2 sessions (A) and the rest (B). The reward estimate always "
        "comes from A. **Shared:** the cost estimate also comes from A, so reward and cost share importance weights. "
        "**Split:** the cost estimate comes from B. Both ways use n/2 sessions per estimate and the same reward "
        "estimate, so a gap between them comes from sharing the weights. The pick is the best estimated reward among "
        "candidates whose cost bound fits the budget, or the logging policy if none does; the bound is the point "
        "estimate or `budget.upper_bound` at the given one-sided level. Reward and cost use the same estimator.",
        "",
        "- **Broke:** the pick's true cost is above the budget. **Split - shared:** the paired difference in the broke "
        "rate over the same datasets.",
        "- **Regret:** (best truly feasible reward - pick's true reward) / best truly feasible reward. Negative when "
        "a pick that breaks the budget earns more than any feasible one.",
        "",
        f"Every rate is ± one Monte Carlo standard error over the {datasets} datasets, which are not independent across "
        f"rows (the same datasets serve every row). The truth's own standard error is at most {truth_se:.2f}% of a true "
        f"value. Small sample: a rate near 50% has a standard error of about {100 * 0.5 / math.sqrt(datasets):.0f} points.",
        "",
        "## Correlation between reward and cost estimates",
        "",
        f"Pearson correlation across the {repeats} datasets of one catalog, for each candidate, then averaged over "
        "candidates and catalogs. **Infeasible** averages only candidates that are truly above the "
        f"{BUDGET_RATIOS[0]:g}× budget in their catalog, the ones a search could wrongly pick. Split should be near 0 "
        "by construction; it is a check.",
        "",
        "| Sessions (n) | Estimator | Shared, all | Shared, infeasible | Split, all | Split, infeasible |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    for n in sizes:
        for e in ESTIMATORS:
            cells_out = []
            for way in WAYS:
                corr_all, corr_bad = [], []
                for c in range(catalogs):
                    r = np.array([x[0] for x in pairs[(c, n, e, way)]])
                    k = np.array([x[1] for x in pairs[(c, n, e, way)]])
                    infeasible = true_cost[c] > budgets[(c, BUDGET_RATIOS[0])]
                    for j in range(len(names)):
                        rho = correlation(r[:, j], k[:, j])
                        corr_all.append(rho)
                        if infeasible[j]:
                            corr_bad.append(rho)
                cells_out += [_mean_text(corr_all), _mean_text(corr_bad)]
            lines.append(f"| {n:,} | {e} | " + " | ".join(cells_out) + " |")
    lines.append("")

    for n in sizes:
        for b in BUDGET_RATIOS:
            lines += [f"## Budget {b:g}× the logging policy's cost, {n:,} sessions ({n // 2:,} per half)", ""]
            lines.append("| Estimator | Cost bound | Broke, shared | Broke, split | Split - shared | Regret, shared | Regret, split |")
            lines.append("|---|---|---:|---:|---:|---:|---:|")
            for e in ESTIMATORS:
                for lv in LEVELS:
                    s = np.asarray(rows[(n, b, e, lv, "shared")], dtype=float)
                    t = np.asarray(rows[(n, b, e, lv, "split")], dtype=float)
                    lines.append(
                        f"| {e} | {level_names[lv]} | {_pm(s[:, 0], fmt='.0f')}% | {_pm(t[:, 0], fmt='.0f')}% | "
                        f"{_pm(t[:, 0] - s[:, 0], fmt='.0f')} | {_pm(s[:, 1])}% | {_pm(t[:, 1])}% |"
                    )
            lines.append("")
    return "\n".join(lines)


def _mean_text(values) -> str:
    x = np.asarray(values, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) == 0:
        return "n/a"
    return f"{x.mean():+.2f}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogs", type=int, default=5)
    parser.add_argument("--sizes", type=int, nargs="+", default=[2000, 10000])
    parser.add_argument("--repeats", type=int, default=60)
    parser.add_argument("--truth", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=4004)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    start = time.time()
    report = run(args.catalogs, args.sizes, args.repeats, args.truth, args.seed, args.workers)
    report += f"\nFinished in {time.time() - start:.0f} s with seed {args.seed}.\n"
    print(report)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)


if __name__ == "__main__":
    main()
