"""Do slate-aware estimators help, and where? (issues #13, #27 and #39)

Scores the cascade estimators and independent IPS against plain per-decision importance
sampling across slate sizes, session lengths and the usual five target policies, for
rewards and for costs. Only the weighted estimators are run, since the comparison is
about importance weights.

python -m recarena.slate_estimators --slate-sizes 2 3 5 --horizons 1 20 --sizes 1000 5000 --repeats 100 --truth 500000
"""

from __future__ import annotations

import argparse
import os
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial

import numpy as np

from .benchmark import target_policies
from .data import collect, true_value, with_slot_log_prob
from .estimators import estimate_all
from .policies import SoftmaxPolicy
from .simulator import Catalog, SimConfig
from .user_models import CascadeUsers, ChoiceUsers

PREFIX_COMPARISON = ("PDIS", "SNPDIS", "CascadePDIS", "SNCascadePDIS")
NAMES = (*PREFIX_COMPARISON, "IndependentIPS", "SNIndependentIPS", "StepSNIndependentIPS")
OUTCOMES = ("reward", "cost")
DEFAULT_MODEL = SimConfig().user_model


def world(slate_size: int, horizon: int, user_model: CascadeUsers = DEFAULT_MODEL) -> SimConfig:
    return SimConfig(slate_size=slate_size, horizon=horizon, user_model=user_model)


def truth_job(job, *, user_model=DEFAULT_MODEL):
    slate_size, horizon, policy_name, runs, seed = job
    config = world(slate_size, horizon, user_model)
    catalog = Catalog.generate(config)
    policy = next(p for p in target_policies(catalog) if p.name == policy_name)
    return (slate_size, horizon, policy_name), true_value(config, catalog, policy, runs, np.random.default_rng(seed))


def estimate_job(job, *, user_model=DEFAULT_MODEL, reward_only=False):
    """One logged dataset, every target. Seeded per job, so worker count doesn't matter."""
    slate_size, horizon, n, seed = job
    config = world(slate_size, horizon, user_model)
    catalog = Catalog.generate(config)
    rng = np.random.default_rng(seed)
    behavior = SoftmaxPolicy(catalog, "logging")
    data = collect(config, catalog, behavior, n, rng)
    # The reward-only comparison skips the independent IPS estimators and their costly slot marginals.
    names = PREFIX_COMPARISON if reward_only else NAMES
    if reward_only:
        values = {"reward": data.rewards}
    else:
        # SNIndependentIPS normalizes over every active slot, so it needs every slot's probability
        # (IndependentIPS only uses those where a slot paid off or added cost). Computing them
        # draws no random numbers, so the other estimates are unchanged.
        data = with_slot_log_prob(data, behavior)
        values = {"reward": data.rewards, "cost": data.costs}
    out = {
        p.name: {
            key: estimate_all(data, value, p, config.examine_decay, rng, estimators=names)
            for key, value in values.items()
        }
        for p in target_policies(catalog)
    }
    return (slate_size, horizon, n), out


def simulate(worlds, sizes, repeats, truth_runs, seed, workers, user_model, *, reward_only=False):
    """Keep the same seed per world and repetition for either user model."""
    targets = [p.name for p in target_policies(Catalog.generate(SimConfig()))]
    truth_keys = [(k, h, p) for k, h in worlds for p in targets]
    truth_seeds = np.random.SeedSequence([seed, 0]).spawn(len(truth_keys))
    cells = [(k, h, n) for k, h in worlds for n in sizes]
    job_seeds = np.random.SeedSequence([seed, 1]).spawn(len(cells) * repeats)
    jobs = [cell + (job_seeds[i * repeats + r],) for i, cell in enumerate(cells) for r in range(repeats)]

    truth = partial(truth_job, user_model=user_model)
    estimate = partial(estimate_job, user_model=user_model, reward_only=reward_only)
    errors = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        truths = dict(pool.map(truth, [key + (truth_runs, s) for key, s in zip(truth_keys, truth_seeds)]))
        for cell, out in pool.map(estimate, jobs):
            for p, outcomes in out.items():
                for outcome, estimates in outcomes.items():
                    reference = getattr(truths[cell[:2] + (p,)], outcome)
                    for name, value in estimates.items():
                        errors.setdefault(cell + (p, name, outcome), []).append(value - reference)
    return targets, truths, errors


def run(
    slate_sizes: list[int], horizons: list[int], sizes: list[int], repeats: int, truth_runs: int,
    seed: int, workers: int, *, user_model: CascadeUsers = DEFAULT_MODEL,
) -> str:
    worlds = [(k, h) for k in slate_sizes for h in horizons]
    targets, truths, errors = simulate(worlds, sizes, repeats, truth_runs, seed, workers, user_model)
    names = list(NAMES)

    def true_of(cell, p, outcome) -> float:
        return getattr(truths[cell[:2] + (p,)], outcome)

    def rmse_share(key) -> str:
        """RMSE as a share of the true value, ± its Monte Carlo standard error (delta method)."""
        sq = np.square(errors[key])
        rmse = np.sqrt(sq.mean())
        se = sq.std(ddof=1) / np.sqrt(len(sq)) / (2 * rmse) if rmse > 0 else 0.0
        truth = true_of(key[:3], key[3], key[5])
        return f"{100 * rmse / truth:.1f}% ± {100 * se / truth:.1f}"

    def bias_share(key) -> str:
        err = np.asarray(errors[key])
        truth = true_of(key[:3], key[3], key[5])
        return f"{100 * err.mean() / truth:+.1f}% ± {100 * err.std(ddof=1) / np.sqrt(len(err)) / truth:.1f}"

    base = SimConfig()
    cascade = type(user_model) is CascadeUsers
    setting = "Default world except slate size and session length" if cascade else type(user_model).__name__
    assumption = (
        "It is unbiased here because users read top down and stop at their first click."
        if cascade else "It can be biased when later items change the chance of an earlier click."
    )
    dependence = (
        "whether the user clicked above it" if cascade else "what else is on the slate"
    )
    lines = [
        (f"{setting}: catalog of {base.n_items} items, one catalog "
        f"(seed {base.catalog_seed}), logging policy at temperature 1, no fitted models. "
        f"{repeats} logged datasets per cell, truth from {truth_runs:,} simulated sessions per policy and world."),
        "",
        ("CascadePDIS weights a reward in slot j of step t by the full slate ratios of earlier steps times the ratio "
        f"of only the first j slots at step t. {assumption} SNCascadePDIS normalizes the weights for each step and slot."),
        "",
        ("IndependentIPS (Li et al. 2018) weights a value in slot j of step t by the full slate ratios of earlier "
        "steps times the ratio of the chance that the logged item lands in slot j, over everything else in the "
        "slate. That assumes a slot's value depends only on its own item. Here that holds for costs within a step "
        "(a slot adds cost only if its own item is sponsored), so costs are the control, and fails for rewards, "
        f"because a slot's reward depends on {dependence}."),
        "",
        "SNIndependentIPS normalizes IndependentIPS's weights for each step and slot, as SNCascadePDIS does. "
        "StepSNIndependentIPS only normalizes the earlier steps' full slate weights, step by step, and leaves the "
        "slot ratios as they are, so in one-step sessions it is the same as IndependentIPS.",
        "",
    ]
    for outcome in OUTCOMES:
        lines += [
            f"## True values ({outcome})",
            "",
            "| Slate size | Session length | " + " | ".join(targets) + " |",
            "|---:|---:|" + "---:|" * len(targets),
        ]
        for k, h in worlds:
            lines.append(
                f"| {k} | {h} | " + " | ".join(f"{true_of((k, h), p, outcome):.4f}" for p in targets) + " |"
            )
        lines.append("")

    for title, outcome, cell_fn in (
        ("Reward error (RMSE as a share of the true value, ± Monte Carlo standard error)", "reward", rmse_share),
        ("Reward bias (average signed error as a share of the true value, ± standard error)", "reward", bias_share),
        ("Cost error (RMSE as a share of the true value, ± Monte Carlo standard error)", "cost", rmse_share),
        ("Cost bias (average signed error as a share of the true value, ± standard error)", "cost", bias_share),
    ):
        lines += [f"## {title}", ""]
        for k, h in worlds:
            for n in sizes:
                lines += [f"### Slates of {k}, sessions up to {h} steps, {n:,} sessions logged", ""]
                lines.append("| Target policy | " + " | ".join(names) + " |")
                lines.append("|---|" + "---:|" * len(names))
                for p in targets:
                    lines.append(f"| {p} | " + " | ".join(cell_fn((k, h, n, p, e, outcome)) for e in names) + " |")
                lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slate-sizes", type=int, nargs="+", default=[2, 3, 5])
    parser.add_argument("--horizons", type=int, nargs="+", default=[1, 20])
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 5000])
    parser.add_argument("--repeats", type=int, default=100)
    parser.add_argument("--truth", type=int, default=500_000)
    parser.add_argument("--seed", type=int, default=4004)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--user-model", choices=("cascade", "choice"), default="cascade")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    start = time.time()
    model = ChoiceUsers() if args.user_model == "choice" else CascadeUsers()
    report = run(
        args.slate_sizes, args.horizons, args.sizes, args.repeats, args.truth, args.seed, args.workers,
        user_model=model,
    )
    report += f"\nFinished in {time.time() - start:.0f} s with seed {args.seed}.\n"
    print(report)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)


if __name__ == "__main__":
    main()
