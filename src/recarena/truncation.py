"""Can the logs pick where to truncate a session? (issue #43)

#31 found that on far targets the per-step error of PDIS and SNPDIS takes off early in the
session, and that the step mean weight from #24 notices a few steps late. This computes a few
per-step signals from the logs alone, from the cumulative weights ``W[:, t]`` of each step:

- ``mean weight``: the step mean weight, mean_i W[i, t]. Its expectation is 1.
- ``ESS share``: the Kish effective sample size of W[:, t] as a share of the sessions logged.
- ``ESS``: the same effective sample size in sessions.
- ``largest share``: the largest W[i, t] as a share of sum_i W[i, t].

Each rule below is fixed in advance and keeps the steps before the first step where its signal
crosses its threshold (at least one step). The rule's ``k`` therefore comes from the same logs
as the estimate, which makes the value being estimated (the first ``k`` steps) random.

For every logged dataset this records the step where each signal crosses, PDIS's and SNPDIS's
term for each step (to find the step where the error takes off, as in #31), and the normal
interval for the first ``k`` steps for every ``k``. The report then compares the crossing
steps with the takeoff step, and the coverage of the interval at the ``k`` a rule picked with
the coverage of the same interval at a ``k`` fixed in advance: the cell's median pick, and the
whole session. Only the default world and rewards are covered.

python -m recarena.truncation --catalogs 3 --sizes 1000 5000 20000 --repeats 40 --truth 300000
"""

from __future__ import annotations

import argparse
import os
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np

from .benchmark import target_policies
from .data import collect
from .estimators import importance_ratios
from .intervals import Z
from .late_steps import TAKEOFF, logging_policies, step_terms, truth_job
from .simulator import Catalog, SimConfig
from .stress import FAR_TARGETS

ESTIMATORS = ("PDIS", "SNPDIS")
SIGNALS = ("mean weight", "ESS share", "ESS", "largest share")
# (label, signal, threshold, True if the signal is bad once it falls below the threshold).
RULES = (
    ("mean weight < 0.9", "mean weight", 0.9, True),
    ("ESS share < 0.1", "ESS share", 0.1, True),
    ("ESS < 100", "ESS", 100.0, True),
    ("largest share > 0.05", "largest share", 0.05, False),
)


def step_signals(ratios: np.ndarray) -> dict[str, np.ndarray]:
    """Each of ``SIGNALS`` at every step, from per-step ratios of shape (n, horizon)."""
    weights = np.cumprod(np.asarray(ratios, dtype=float), axis=1)
    n = weights.shape[0]
    total = weights.sum(axis=0)
    ess = total**2 / np.sum(weights**2, axis=0)
    return {
        "mean weight": total / n,
        "ESS share": ess / n,
        "ESS": ess,
        "largest share": weights.max(axis=0) / total,
    }


def crossing_step(signal: np.ndarray, threshold: float, below: bool) -> int | None:
    """The first step (counted from 1) where ``signal`` is past ``threshold``, or None if never."""
    bad = signal < threshold if below else signal > threshold
    hit = np.flatnonzero(bad)
    return int(hit[0]) + 1 if len(hit) else None


def pick_k(signal: np.ndarray, threshold: float, below: bool) -> int:
    """Steps to keep: those before the first crossing, all of them if it never crosses, at least 1."""
    step = crossing_step(signal, threshold, below)
    return len(signal) if step is None else max(step - 1, 1)


def prefix_estimates(values: np.ndarray, ratios: np.ndarray, normalized: bool) -> tuple[np.ndarray, np.ndarray]:
    """PDIS's (or SNPDIS's) estimate of the first k steps and its standard error, for k = 1 to horizon.

    Each matches ``intervals.SessionStats`` on the first k columns: the plain mean of the
    summed weighted values for PDIS, and the delta method for SNPDIS. Shapes (horizon,).
    """
    weights = np.cumprod(np.asarray(ratios, dtype=float), axis=1)
    weighted = weights * values
    n = weights.shape[0]
    if not normalized:
        scores = np.cumsum(weighted, axis=1)
        value = scores.mean(axis=0)
        infl = scores - value
    else:
        den = weights.mean(axis=0)
        ratio = weighted.mean(axis=0) / den
        value = np.cumsum(ratio)
        infl = np.cumsum((weighted - ratio * weights) / den, axis=1)
    return value, np.sqrt(np.mean(infl**2, axis=0) / (n - 1))


def estimate_job(job):
    """One logged dataset: signals, per-step terms and prefix estimates for every target."""
    logging_name, catalog_seed, n, seed = job
    config = replace(SimConfig(), catalog_seed=catalog_seed)
    catalog = Catalog.generate(config)
    behavior = next(p for p in logging_policies(catalog) if p.name == logging_name)
    data = collect(config, catalog, behavior, n, np.random.default_rng(seed))
    out = {}
    for p in target_policies(catalog):
        ratios = importance_ratios(data, p)
        out[p.name] = {
            "signals": step_signals(ratios),
            "terms": {e: step_terms(data.rewards, ratios, e == "SNPDIS") for e in ESTIMATORS},
            "prefix": {e: prefix_estimates(data.rewards, ratios, e == "SNPDIS") for e in ESTIMATORS},
        }
    return (logging_name, catalog_seed, n), out


def lower_median(values) -> int:
    """The lower median of whole numbers, so it is itself one of them."""
    ordered = np.sort(np.asarray(values))
    return int(ordered[(len(ordered) - 1) // 2])


def _share(hits: np.ndarray) -> str:
    p = float(np.mean(hits))
    return f"{100 * p:.0f}% ± {100 * np.sqrt(p * (1 - p) / len(hits)):.0f}"


def _step(step: int | None) -> str:
    return "never" if step is None else str(step)


def run(catalogs: int, sizes: list[int], repeats: int, truth_runs: int, seed: int, workers: int) -> str:
    config = SimConfig()
    h = config.horizon
    sample_catalog = Catalog.generate(config)
    targets = [p.name for p in target_policies(sample_catalog)]
    loggings = [p.name for p in logging_policies(sample_catalog)]

    truth_keys = [(c, p) for c in range(catalogs) for p in targets]
    truth_seeds = np.random.SeedSequence([seed, 0]).spawn(len(truth_keys))
    cells = [(lg, c, n) for lg in loggings for n in sizes for c in range(catalogs)]
    job_seeds = np.random.SeedSequence([seed, 1]).spawn(len(cells) * repeats)
    jobs = [cell + (job_seeds[i * repeats + r],) for i, cell in enumerate(cells) for r in range(repeats)]

    rows: dict[tuple, list] = {(lg, n, p): [] for lg in loggings for n in sizes for p in targets}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        truths = dict(pool.map(truth_job, [k + (truth_runs, s) for k, s in zip(truth_keys, truth_seeds)]))
        for (lg, c, n), out in pool.map(estimate_job, jobs):
            for p in targets:
                t, o = truths[(c, p)], out[p]
                prefix_truth = np.cumsum(t.reward)
                rec = {"signals": o["signals"]}
                with np.errstate(divide="ignore", invalid="ignore"):
                    for e in ESTIMATORS:
                        rec[("step", e)] = np.where(t.reward != 0, (o["terms"][e] - t.reward) / np.where(t.reward != 0, t.reward, 1.0), np.nan)
                        value, se = o["prefix"][e]
                        rec[("covered", e)] = np.abs(value - prefix_truth) <= Z * se
                        rec[("error", e)] = (value - prefix_truth) / prefix_truth
                for label, signal, threshold, below in RULES:
                    rec[("k", label)] = pick_k(o["signals"][signal], threshold, below)
                    rec[("cross", label)] = crossing_step(o["signals"][signal], threshold, below)
                rows[(lg, n, p)].append(rec)

    worst_truth_se = max(t.weighted(np.ones(h))[1] / t.weighted(np.ones(h))[0] for t in truths.values())
    per_row = catalogs * repeats
    lines = [
        f"Default world, {catalogs} catalogs, {repeats} logged datasets per catalog, logging policy and size "
        f"(so {per_row} per row), sessions of {h} steps, rewards only. Truth from {truth_runs:,} sessions per "
        f"target and catalog, kept step by step; its standard error is at most {100 * worst_truth_se:.2f}% of the "
        "full true reward. Shares are ± their Monte Carlo standard error.",
        "",
        "Signals, all from the cumulative weights W[i, t] of the logs alone: the step mean weight; the Kish "
        "effective sample size (sum W)^2 / sum W^2 of the step, as a share of the sessions and in sessions; and "
        "the largest W as a share of the step's total. Each rule keeps the steps before the first step where its "
        "signal crosses the threshold, and at least one step. The rules and thresholds were fixed before any run.",
        "",
        "## Where each signal crosses, against where the error takes off",
        "",
        f"Error takes off: the first step whose own PDIS or SNPDIS term has a relative RMSE above "
        f"{100 * TAKEOFF:.0f}% of that step's true value, over the row's datasets (as in #31). For each rule: "
        "the median over datasets of the step where its signal first crosses (\"never\" if it didn't in at "
        "least half of them).",
        "",
        "| Logging | Sessions | Target | PDIS takes off | SNPDIS takes off | " + " | ".join(r[0] for r in RULES) + " |",
        "|---|---:|---|---:|---:|" + "---:|" * len(RULES),
    ]
    for lg in loggings:
        for n in sizes:
            for p in targets:
                sel = rows[(lg, n, p)]
                takeoff = []
                for e in ESTIMATORS:
                    step = np.array([r[("step", e)] for r in sel])
                    with warnings.catch_warnings():
                        # A step no truth session reached gives an all-NaN column, which never takes off.
                        warnings.simplefilter("ignore", RuntimeWarning)
                        rmse = np.sqrt(np.nanmean(np.square(step), axis=0))
                    hit = np.flatnonzero(rmse > TAKEOFF)
                    takeoff.append(_step(int(hit[0]) + 1 if len(hit) else None))
                crosses = []
                for label, *_ in RULES:
                    steps = np.array([h + 1 if r[("cross", label)] is None else r[("cross", label)] for r in sel])
                    med = lower_median(steps)
                    crosses.append(_step(None if med > h else med))
                lines.append(f"| {lg} | {n:,} | {p} | {takeoff[0]} | {takeoff[1]} | " + " | ".join(crosses) + " |")
    lines.append("")

    lines += [
        "## Coverage when the logs pick k, against k fixed in advance (far targets)",
        "",
        "The 95% normal interval for the first k steps, scored against the true value of those same k steps. "
        "Picked: k from the rule on each dataset. Fixed: k set to the row's median pick (the lower median, so "
        "a k some dataset picked) for every dataset, which is fixed in advance up to the influence of one "
        f"dataset in {per_row}. Whole session: k = {h} for reference. k range: the 10th to 90th percentile of the "
        "picks. RMSE: relative RMSE of the estimate at the picked k against its own true value.",
        "",
        "| Logging | Sessions | Target | Rule | Median k | k range | PDIS picked | PDIS fixed | SNPDIS picked | "
        "SNPDIS fixed | SNPDIS RMSE picked |",
        "|---|---:|---|---|---:|---|---:|---:|---:|---:|---:|",
    ]
    for lg in loggings:
        for n in sizes:
            for p in FAR_TARGETS:
                sel = rows[(lg, n, p)]
                for label, *_ in RULES:
                    ks = np.array([r[("k", label)] for r in sel])
                    fixed = lower_median(ks)
                    lo, hi = np.percentile(ks, [10, 90])
                    cells_ = []
                    for e in ESTIMATORS:
                        cells_.append(_share(np.array([r[("covered", e)][k - 1] for r, k in zip(sel, ks)])))
                        cells_.append(_share(np.array([r[("covered", e)][fixed - 1] for r in sel])))
                    err = np.array([r[("error", "SNPDIS")][k - 1] for r, k in zip(sel, ks)])
                    lines.append(
                        f"| {lg} | {n:,} | {p} | {label} | {fixed} | {lo:.0f} to {hi:.0f} | "
                        + " | ".join(cells_)
                        + f" | {100 * np.sqrt(np.mean(err**2)):.1f}% |"
                    )
                whole = [_share(np.array([r[("covered", e)][h - 1] for r in sel])) for e in ESTIMATORS]
                err = np.array([r[("error", "SNPDIS")][h - 1] for r in sel])
                lines.append(
                    f"| {lg} | {n:,} | {p} | whole session | {h} | {h} to {h} | {whole[0]} | {whole[0]} | "
                    f"{whole[1]} | {whole[1]} | {100 * np.sqrt(np.mean(err**2)):.1f}% |"
                )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogs", type=int, default=3)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 5000, 20000])
    parser.add_argument("--repeats", type=int, default=40)
    parser.add_argument("--truth", type=int, default=300_000)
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
