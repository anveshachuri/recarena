"""Can signals computed from the logs alone warn that an estimate is wrong? (issue #10)

For every logged dataset and target policy in the stress test scenarios, this computes signals
that need only the logs, and checks whether they are high when an estimator's error is large
(above 10% of the true value):

- disagreement between estimators: the gap |Direct - SNPDIS| over their mean, and the spread of
  IPS, SNIPS, PDIS, SNPDIS and DR (largest minus smallest, over their median);
- the weight diagnostics from #24: the mean session weight and the lowest step mean weight
  (low means warn);
- the effective sample size of the session weights as a share of n (low means warn), and the
  largest session weight's share of the total weight;
- the score test from #29 and #40 on the logged probabilities. In these worlds the logged
  probabilities are exact, so it should be unrelated to the error.

For each signal it reports a threshold-free score, the AUC (the chance that a random dataset
with a large error has a higher warning score than a random one without), and at a few fixed
thresholds how many large errors it catches and how many false alarms it raises. Standard
errors come from a bootstrap over logged datasets (all targets of a dataset are kept together),
so they include dataset noise but not the variation between catalogs.

python -m recarena.warning_signs --catalogs 3 --sizes 1000 5000 --repeats 40 --truth 100000 --workers 4
"""

from __future__ import annotations

import argparse
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .benchmark import target_policies
from .data import collect
from .estimators import estimate_all, importance_ratios, weight_diagnostics
from .policies import SoftmaxPolicy
from .propensity_check import CHI2_95, chi_square_statistic, score_probes, session_sums
from .simulator import Catalog, SimConfig
from .stress import FAR_TARGETS, SCENARIOS, build_config, truth_job

LARGE_ERROR = 0.10  # An error above 10% of the true value counts as large.
ESTIMATORS = ("IPS", "SNIPS", "PDIS", "SNPDIS", "Direct", "DR")
SPREAD_OVER = ("IPS", "SNIPS", "PDIS", "SNPDIS", "DR")
SCORED = ("SNPDIS", "DR", "Direct", "PDIS")  # Estimators whose large errors the signals try to predict.
BOOTSTRAP = 200

# name: (label, direction). A warning score is the signal times its direction, so higher always means warn.
SIGNALS = {
    "gap": ("Direct vs SNPDIS gap", 1),
    "spread": ("spread of weighted estimators and DR", 1),
    "mean_weight": ("mean session weight (low warns)", -1),
    "lowest_step": ("lowest step mean weight (low warns)", -1),
    "ess": ("ESS share of n (low warns)", -1),
    "max_share": ("largest weight's share", 1),
    "probe": ("score test statistic", 1),
}
# Warn when the signal is above (direction 1) or below (direction -1) each threshold.
THRESHOLDS = {
    "gap": (0.05, 0.10, 0.20),
    "spread": (0.10, 0.25, 0.50),
    "mean_weight": (0.9, 0.7, 0.5),
    "lowest_step": (0.9, 0.7, 0.5),
    "ess": (0.5, 0.2, 0.05),
    "max_share": (0.01, 0.05, 0.20),
    "probe": (CHI2_95[3],),
}


def signals(estimates: dict[str, float], ratios: np.ndarray, probe_statistic: float) -> dict[str, float]:
    """Every signal for one dataset and target, from its estimates and per-step ratios (n, horizon)."""
    d = weight_diagnostics(ratios)
    w = np.cumprod(np.asarray(ratios, dtype=float), axis=1)[:, -1]
    total = w.sum()
    pair = (estimates["Direct"], estimates["SNPDIS"])
    spread_values = np.array([estimates[e] for e in SPREAD_OVER])
    return {
        "gap": float(abs(pair[0] - pair[1]) / abs(np.mean(pair))),
        "spread": float((spread_values.max() - spread_values.min()) / abs(np.median(spread_values))),
        "mean_weight": d.mean_session_weight,
        "lowest_step": d.lowest_step_mean_weight,
        "ess": float(total**2 / (len(w) * np.square(w).sum())),
        "max_share": float(w.max() / total),
        "probe": probe_statistic,
    }


def auc(scores: np.ndarray, large: np.ndarray) -> float:
    """Chance that a random large-error case scores higher than a random other case. Ties count half."""
    scores = np.asarray(scores, dtype=float)
    large = np.asarray(large, dtype=bool)
    k, m = int(large.sum()), int((~large).sum())
    if k == 0 or m == 0:
        return float("nan")
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(len(scores))
    sorted_scores = scores[order]
    # Average ranks over ties.
    start = 0
    for end in range(1, len(scores) + 1):
        if end == len(scores) or sorted_scores[end] != sorted_scores[start]:
            ranks[order[start:end]] = (start + end + 1) / 2
            start = end
    return float((ranks[large].sum() - k * (k + 1) / 2) / (k * m))


def rates(warn: np.ndarray, large: np.ndarray) -> tuple[float, float]:
    """(share of large errors warned about, share of other cases warned about)."""
    caught = warn[large].mean() if large.any() else float("nan")
    false_alarm = warn[~large].mean() if (~large).any() else float("nan")
    return float(caught), float(false_alarm)


def bootstrap_se(groups: np.ndarray, stat, reps: int, rng: np.random.Generator) -> float:
    """Standard error of ``stat(index)`` from resampling whole groups (logged datasets) with replacement."""
    ids, inverse = np.unique(groups, return_inverse=True)
    members = [np.flatnonzero(inverse == i) for i in range(len(ids))]
    values = []
    for _ in range(reps):
        picked = rng.integers(len(ids), size=len(ids))
        values.append(stat(np.concatenate([members[i] for i in picked])))
    values = np.array(values)
    values = values[~np.isnan(values)]
    return float(values.std(ddof=1)) if len(values) > 1 else float("nan")


def estimate_job(job):
    """One logged dataset: reward estimates and signals for every target. Seeded per job."""
    scenario, catalog_seed, n, seed = job
    config = build_config(scenario, catalog_seed)
    catalog = Catalog.generate(config)
    rng = np.random.default_rng(seed)
    logging = SoftmaxPolicy(catalog, "logging")
    data = collect(config, catalog, logging, n, rng)
    probe, _ = chi_square_statistic(np.column_stack([session_sums(data, q) for q in score_probes(logging)]))
    out = {}
    for p in target_policies(catalog):
        estimates = estimate_all(data, data.rewards, p, config.examine_decay, rng, scenario.informed_model)
        out[p.name] = (estimates, signals(estimates, importance_ratios(data, p), probe))
    return (scenario.name, catalog_seed, n), out


def _cell(value: float, se: float, percent: bool = False) -> str:
    if np.isnan(value):
        return "n/a"
    if percent:
        return f"{100 * value:.0f}% ± {100 * se:.0f}"
    return f"{value:.2f} ± {se:.2f}"


def run(sizes: list[int], catalogs: int, repeats: int, truth_runs: int, seed: int, workers: int) -> str:
    worlds = sorted({(s.hidden_appeal, s.sponsored_annoyance) for s in SCENARIOS})
    targets = [p.name for p in target_policies(Catalog.generate(SimConfig()))]
    truth_keys = [(w, c, p) for w in worlds for c in range(catalogs) for p in targets]
    keys = [(s, c, n) for s in SCENARIOS for c in range(catalogs) for n in sizes for _ in range(repeats)]
    truth_seeds, job_seeds, boot_seed = np.random.SeedSequence(seed).spawn(3)

    rows = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        truths = dict(pool.map(truth_job, [(*k, truth_runs, s) for k, s in zip(truth_keys, truth_seeds.spawn(len(truth_keys)))]))
        jobs = [(*k, s) for k, s in zip(keys, job_seeds.spawn(len(keys)))]
        for dataset, ((name, catalog_seed, n), out) in enumerate(pool.map(estimate_job, jobs)):
            scenario = next(s for s in SCENARIOS if s.name == name)
            world = (scenario.hidden_appeal, scenario.sponsored_annoyance)
            for p, (estimates, sig) in out.items():
                truth = truths[(world, catalog_seed, p)].reward
                rows.append(
                    {
                        "dataset": dataset,
                        "scenario": name,
                        "n": n,
                        "far": p in FAR_TARGETS,
                        "error": {e: (estimates[e] - truth) / truth for e in ESTIMATORS},
                        **sig,
                    }
                )
    truth_se = max(v.reward_stderr / v.reward for v in truths.values())
    boot_rng = np.random.default_rng(boot_seed)

    groups = [(f"{'far' if far else 'near'}, {n:,}", far, n) for far in (False, True) for n in sizes]
    lines = [
        f"All {len(SCENARIOS)} stress test scenarios, {catalogs} catalogs, {repeats} logged datasets per scenario, "
        f"catalog and size from the default logging policy. Near targets: "
        f"{', '.join(p for p in targets if p not in FAR_TARGETS)}. Far targets: {', '.join(FAR_TARGETS)}. "
        f"Rewards only. Truth from {truth_runs:,} sessions per policy, catalog and world (its standard error is at "
        f"most {100 * truth_se:.2f}% of the true value). A large error is one above {100 * LARGE_ERROR:.0f}% of "
        f"the true value.",
        "",
        f"± is a standard error from {BOOTSTRAP} bootstrap resamples of the logged datasets (each dataset keeps all "
        f"its targets). It doesn't include the variation between catalogs, and with {catalogs} catalogs that "
        "variation is not well measured.",
        "",
        "## How often each estimator's error is large",
        "",
        "| Estimator | " + " | ".join(g[0] for g in groups) + " |",
        "|---|" + "---:|" * len(groups),
    ]

    def select(far, n):
        return [r for r in rows if r["far"] == far and r["n"] == n]

    for e in ESTIMATORS:
        cells = []
        for _, far, n in groups:
            large = np.array([abs(r["error"][e]) > LARGE_ERROR for r in select(far, n)])
            cells.append(f"{100 * large.mean():.0f}% of {len(large)}")
        lines.append(f"| {e} | " + " | ".join(cells) + " |")
    lines.append("")

    lines += [
        "## AUC of each signal",
        "",
        "0.5 means the signal is no better than a coin; 1 means it ranks every large error above every other case. "
        "n/a means the estimator's error was never or always large in that group.",
        "",
    ]
    for e in SCORED:
        lines += [f"### {e}", "", "| Signal | " + " | ".join(g[0] for g in groups) + " |", "|---|" + "---:|" * len(groups)]
        for key, (label, direction) in SIGNALS.items():
            cells = []
            for _, far, n in groups:
                sel = select(far, n)
                score = direction * np.array([r[key] for r in sel])
                large = np.array([abs(r["error"][e]) > LARGE_ERROR for r in sel])
                ds = np.array([r["dataset"] for r in sel])
                value = auc(score, large)
                se = bootstrap_se(ds, lambda i: auc(score[i], large[i]), BOOTSTRAP, boot_rng) if not np.isnan(value) else float("nan")
                cells.append(_cell(value, se))
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        lines.append("")

    lines += [
        "## Fixed thresholds",
        "",
        "Caught: share of large errors the signal warns about. False alarms: share of the other cases it warns "
        "about. Each cell is caught / false alarms.",
        "",
    ]
    for e in ("SNPDIS", "DR", "Direct"):
        lines += [f"### {e}", "", "| Warn when | " + " | ".join(g[0] for g in groups) + " |", "|---|" + "---|" * len(groups)]
        for key, (label, direction) in SIGNALS.items():
            for t in THRESHOLDS[key]:
                cells = []
                for _, far, n in groups:
                    sel = select(far, n)
                    value = np.array([r[key] for r in sel])
                    warn = value > t if direction > 0 else value < t
                    large = np.array([abs(r["error"][e]) > LARGE_ERROR for r in sel])
                    ds = np.array([r["dataset"] for r in sel])
                    caught, false_alarm = rates(warn, large)
                    se_c = bootstrap_se(ds, lambda i: rates(warn[i], large[i])[0], BOOTSTRAP, boot_rng)
                    se_f = bootstrap_se(ds, lambda i: rates(warn[i], large[i])[1], BOOTSTRAP, boot_rng)
                    cells.append(f"{_cell(caught, se_c, True)} / {_cell(false_alarm, se_f, True)}")
                name = label.split(" (")[0]
                lines.append(f"| {name} {'above' if direction > 0 else 'below'} {t:g} | " + " | ".join(cells) + " |")
        lines.append("")

    probe = np.array(list({r["dataset"]: r["probe"] for r in rows}.values()))
    lines += [
        "## Score test on exact probabilities",
        "",
        f"The logged probabilities are exact here, so the score test should fire on about 5% of datasets. It fired "
        f"on {100 * np.mean(probe > CHI2_95[3]):.1f}% of {len(probe)} datasets.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 5000])
    parser.add_argument("--catalogs", type=int, default=3)
    parser.add_argument("--repeats", type=int, default=40)
    parser.add_argument("--truth", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=4004)
    parser.add_argument("--workers", type=int, default=max(1, min(4, (os.cpu_count() or 2) - 1)))
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    start = time.time()
    report = run(args.sizes, args.catalogs, args.repeats, args.truth, args.seed, args.workers)
    report += f"\nFinished in {time.time() - start:.0f} s with seed {args.seed}.\n"
    print(report)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)


if __name__ == "__main__":
    main()
