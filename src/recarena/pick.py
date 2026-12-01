"""Picking a policy under a budget from logs: how often does the pick break it? (issue #33)

The budget experiment (#16) scores one policy at a time. Here every logged dataset is used to
pick one policy out of a grid of candidates: the one with the best estimated reward among those
whose cost (sponsored exposure) passes the budget, judged by the point estimate or by a one-sided
upper bound on cost (``budget.upper_bound``). The pick's true reward and cost then come from the
simulator. A search favors whichever candidates got lucky draws, so it can break the budget more
often than any single candidate's false approval rate suggests.

In the default world the highest reward candidates also show the fewest sponsored items, so the
budget never binds. The experiment uses the linked appeal world from #9 instead
(``hidden_appeal=1``, ``appeal_sponsored_shift=1``), where sponsored items are more appealing and
reward rises with cost. That is a choice made for this experiment, written in the report.

python -m recarena.pick --catalogs 5 --sizes 1000 5000 --repeats 30 --truth 100000
"""

from __future__ import annotations

import argparse
import itertools
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np

from .budget import LEVELS, upper_bound
from .data import collect, true_value
from .estimators import estimate_all_detailed
from .policies import SoftmaxPolicy
from .simulator import Catalog, SimConfig

ESTIMATORS = ("IPS", "SNIPS", "PDIS", "SNPDIS")
HISTORY_WEIGHTS = (1.0, 4.0)
SPONSORED_WEIGHTS = (0.0, 0.5, 1.0, 1.5)
TEMPERATURES = (1.0, 0.5)
BUDGET_RATIOS = (2.0, 2.5)  # Budgets as multiples of the logging policy's true cost.
LOGGING = "h1 s0 t1"  # The logging policy is also a candidate, and the fallback when nothing passes.
TRUE_COST = "true cost"  # Pick by estimated reward, but with the true costs: no budget breaks by construction.


def world(catalog_seed: int = 0) -> SimConfig:
    return replace(SimConfig(), catalog_seed=catalog_seed, hidden_appeal=1.0, appeal_sponsored_shift=1.0)


def candidate_policies(catalog: Catalog) -> list[SoftmaxPolicy]:
    """A grid over history weight, sponsored weight and temperature. Quality weight stays 1."""
    return [
        SoftmaxPolicy(catalog, f"h{h:g} s{s:g} t{t:g}", h, 1.0, s, t)
        for h, s, t in itertools.product(HISTORY_WEIGHTS, SPONSORED_WEIGHTS, TEMPERATURES)
    ]


def pick(estimated_reward, cost_bound, budget: float, fallback: int) -> int:
    """Index of the best estimated reward among candidates whose cost bound is at most the budget.

    Candidates with a NaN reward or bound never pass. Ties go to the first. If nothing passes,
    returns ``fallback``.
    """
    reward = np.asarray(estimated_reward, dtype=float)
    bound = np.asarray(cost_bound, dtype=float)
    ok = (bound <= budget) & ~np.isnan(reward)
    if not ok.any():
        return int(fallback)
    return int(np.flatnonzero(ok)[np.argmax(reward[ok])])


def truth_job(job):
    catalog_seed, name, runs, seed = job
    config = world(catalog_seed)
    catalog = Catalog.generate(config)
    policy = next(p for p in candidate_policies(catalog) if p.name == name)
    return (catalog_seed, name), true_value(config, catalog, policy, runs, np.random.default_rng(seed))


def estimate_job(job):
    """One logged dataset: (reward, cost, cost standard error) per candidate and estimator. Seeded per job."""
    catalog_seed, n, seed = job
    config = world(catalog_seed)
    catalog = Catalog.generate(config)
    rng = np.random.default_rng(seed)
    data = collect(config, catalog, SoftmaxPolicy(catalog, "logging"), n, rng)
    out = {}
    for p in candidate_policies(catalog):
        rewards = estimate_all_detailed(data, data.rewards, p, config.examine_decay, rng, estimators=ESTIMATORS)
        costs = estimate_all_detailed(data, data.costs, p, config.examine_decay, rng, estimators=ESTIMATORS)
        out[p.name] = {e: (rewards[e].value, costs[e].value, costs[e].standard_error()) for e in ESTIMATORS}
    return (catalog_seed, n), out


def _pm(x: np.ndarray, scale: float = 100.0, fmt: str = ".1f") -> str:
    if len(x) == 0:
        return "n/a"
    se = np.std(x, ddof=1) / math.sqrt(len(x)) if len(x) > 1 else float("nan")
    return f"{scale * x.mean():{fmt}} ± {scale * se:{fmt}}"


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

    methods = [(e, lv) for e in ESTIMATORS for lv in LEVELS] + [(e, TRUE_COST) for e in ESTIMATORS]
    # (n, budget ratio, estimator, level) -> rows of (broke, relative regret, picked best, picked index)
    rows: dict[tuple, list] = {}
    # (n, budget ratio, estimator, level) -> rows of (share of infeasible candidates approved, any approved)
    single: dict[tuple, list] = {}
    for (c, n), out in results:
        reward_est = {e: np.array([out[p][e][0] for p in names]) for e in ESTIMATORS}
        cost_est = {e: np.array([out[p][e][1] for p in names]) for e in ESTIMATORS}
        cost_se = {e: np.array([out[p][e][2] for p in names]) for e in ESTIMATORS}
        for b in BUDGET_RATIOS:
            budget = budgets[(c, b)]
            feasible = true_cost[c] <= budget
            best = float(true_reward[c][feasible].max())
            for e, lv in methods:
                if lv == TRUE_COST:
                    bound = true_cost[c]
                else:
                    bound = np.array([upper_bound(v, s, lv) for v, s in zip(cost_est[e], cost_se[e])])
                    approved = bound[~feasible] <= budget
                    single.setdefault((n, b, e, lv), []).append((approved.mean(), approved.any()))
                i = pick(reward_est[e], bound, budget, fallback)
                regret = (best - true_reward[c][i]) / best
                rows.setdefault((n, b, e, lv), []).append((not feasible[i], regret, true_reward[c][i] == best, i))

    level_names = {lv: ("point" if lv == 0.5 else f"{lv:.0%}") for lv in LEVELS}
    level_names[TRUE_COST] = TRUE_COST
    datasets = catalogs * repeats
    truth_se = max(100 * max(v.reward_stderr / v.reward, v.cost_stderr / v.cost) for v in truths.values())
    lines = [
        f"{catalogs} catalogs, {repeats} logged datasets per catalog and size ({datasets} per row), truth from "
        f"{truth_runs:,} sessions per candidate and catalog. World: `hidden_appeal=1`, `appeal_sponsored_shift=1` "
        "(sponsored items are more appealing, so reward rises with sponsored exposure). Logging policy: the default "
        "softmax (history 1, quality 1, sponsored 0, temperature 1).",
        "",
        f"Candidates: {len(names)} softmax policies, history weight {', '.join(f'{h:g}' for h in HISTORY_WEIGHTS)} × "
        f"sponsored weight {', '.join(f'{s:g}' for s in SPONSORED_WEIGHTS)} × temperature "
        f"{', '.join(f'{t:g}' for t in TEMPERATURES)}, quality weight 1. Names read `h{{history}} s{{sponsored}} "
        f"t{{temperature}}`; `{LOGGING}` is the logging policy. Budgets: "
        f"{' and '.join(f'{b:g}' for b in BUDGET_RATIOS)} times the logging policy's true cost (sponsored exposure), "
        "per catalog.",
        "",
        "For each dataset and method, the pick is the candidate with the best estimated reward among those whose cost "
        "bound is at most the budget, or the logging policy if none passes. The bound is the point estimate "
        "(\"point\"), the estimate plus z plug-in standard errors at the given one-sided level, or the true cost "
        f"(\"{TRUE_COST}\", which isolates the reward estimate's part). Reward and cost use the same estimator.",
        "",
        "- **Broke:** the pick's true cost is above the budget.",
        "- **Regret:** (best truly feasible reward - pick's true reward) / best truly feasible reward. Negative when "
        "a pick that breaks the budget earns more than any feasible one.",
        "- **Best:** the pick is the best truly feasible candidate.",
        "- **Single:** the share of truly infeasible candidates whose own bound passes, i.e. the one policy at a time "
        "false approval rate at this budget, averaged over those candidates. **Any:** at least one infeasible "
        "candidate passes.",
        "",
        f"Every rate is ± one Monte Carlo standard error over the {datasets} datasets, which are not independent "
        f"across rows (the same datasets serve every method). The truth's own standard error is at most "
        f"{truth_se:.2f}% of a true value. Small sample: a rate near 50% has a standard error of about "
        f"{100 * 0.5 / math.sqrt(datasets):.0f} points.",
        "",
        "## True values (catalog 0)",
        "",
        "| Candidate | Reward | Cost | "
        + " | ".join(f"Fits {b:g}× budget?" for b in BUDGET_RATIOS)
        + " |",
        "|---|---:|---:|" + "---|" * len(BUDGET_RATIOS),
    ]
    for j, p in enumerate(names):
        fits = " | ".join("yes" if true_cost[0][j] <= budgets[(0, b)] else "no" for b in BUDGET_RATIOS)
        lines.append(f"| {p} | {true_reward[0][j]:.3f} | {true_cost[0][j]:.3f} | {fits} |")
    lines.append("")
    for b in BUDGET_RATIOS:
        bests = [names[int(np.argmax(np.where(true_cost[c] <= budgets[(c, b)], true_reward[c], -np.inf)))] for c in range(catalogs)]
        lines.append(f"Best truly feasible candidate at {b:g}× per catalog: {', '.join(f'`{x}`' for x in bests)}.")
    lines.append("")

    for n in sizes:
        for b in BUDGET_RATIOS:
            lines += [f"## Budget {b:g}× the logging policy's cost, {n:,} sessions", ""]
            lines.append("| Estimator | Cost bound | Broke | Regret | Best | Single | Any |")
            lines.append("|---|---|---:|---:|---:|---:|---:|")
            for e, lv in methods:
                x = np.asarray(rows[(n, b, e, lv)], dtype=float)
                s = np.asarray(single.get((n, b, e, lv), []), dtype=float).reshape(-1, 2)
                single_cells = f"{_pm(s[:, 0], fmt='.0f')}% | {_pm(s[:, 1], fmt='.0f')}%" if len(s) else "n/a | n/a"
                lines.append(
                    f"| {e} | {level_names[lv]} | {_pm(x[:, 0], fmt='.0f')}% | {_pm(x[:, 1])}% | "
                    f"{_pm(x[:, 2], fmt='.0f')}% | {single_cells} |"
                )
            lines.append("")

    largest = max(sizes)
    lines += [f"## What gets picked ({largest:,} sessions, point estimate)", ""]
    lines.append("Share of datasets in which each candidate is picked, for each budget and estimator. Candidates never picked are left out.")
    lines.append("")
    for b in BUDGET_RATIOS:
        lines.append(f"| Candidate | Fits {b:g}× (catalog 0)? | " + " | ".join(ESTIMATORS) + " |")
        lines.append("|---|---|" + "---:|" * len(ESTIMATORS))
        counts = {e: np.bincount([int(r[3]) for r in rows[(largest, b, e, 0.5)]], minlength=len(names)) for e in ESTIMATORS}
        for j, p in enumerate(names):
            if sum(counts[e][j] for e in ESTIMATORS) == 0:
                continue
            fits = "yes" if true_cost[0][j] <= budgets[(0, b)] else "no"
            lines.append(f"| {p} | {fits} | " + " | ".join(f"{100 * counts[e][j] / datasets:.0f}%" for e in ESTIMATORS) + " |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogs", type=int, default=5)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 5000])
    parser.add_argument("--repeats", type=int, default=30)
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
