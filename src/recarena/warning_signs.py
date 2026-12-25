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

With ``--costs`` it also scores the same signals against large errors in the cost estimates (the
gap and spread then come from the cost estimates; the weight signals are the same). With
``--held-out`` it asks whether a rule holds up on a world it was not tuned on. The stress
scenarios use four worlds (hidden appeal on or off, sponsored annoyance on or off). For each
world in turn, every rule is tuned on the other three and scored on the held-out one:

- a single signal warns above a threshold set so that it catches 80% of the large errors in the
  training worlds;
- a combined rule is a logistic regression of "large error" on all the signals except the score
  test, fit on the training worlds, with its threshold set the same way.

Single signals are also scored by their AUC inside each world, so that telling worlds apart
can't raise it. Nothing in the held-out world is used to tune what is scored there.

python -m recarena.warning_signs --catalogs 3 --sizes 1000 5000 --repeats 40 --truth 100000 --workers 4
python -m recarena.warning_signs --catalogs 6 --sizes 1000 5000 --repeats 30 --truth 100000 --workers 4 --costs --held-out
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
CATCH_TARGET = 0.80  # Held-out rules warn above a threshold that catches this share of large errors in training.
COMBINED_FROM = ("gap", "spread", "mean_weight", "lowest_step", "ess", "max_share")  # Not the score test.
LOGGED_FEATURES = ("gap", "spread", "ess", "max_share")  # Fit on the log scale, since these span decades.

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
    """One logged dataset: reward estimates and signals for every target. Seeded per job.

    With ``costs`` set (an optional fifth item), each target also gets cost estimates and the cost
    signals. They are computed after every reward estimate, so the reward results don't change.
    """
    scenario, catalog_seed, n, seed, *rest = job
    with_costs = bool(rest and rest[0])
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
    if with_costs:
        for p in target_policies(catalog):
            cost_estimates = estimate_all(data, data.costs, p, config.examine_decay, rng, scenario.informed_model)
            out[p.name] += (cost_estimates, signals(cost_estimates, importance_ratios(data, p), probe))
    return (scenario.name, catalog_seed, n), out


def feature_matrix(rows: list[dict], prefix: str = "") -> np.ndarray:
    """The signals a combined rule uses, one row per case. ``prefix`` "cost_" takes the gap and spread from costs."""
    columns = []
    for key in COMBINED_FROM:
        source = prefix + key if prefix and f"{prefix}{key}" in rows[0] else key
        x = np.array([r[source] for r in rows], dtype=float)
        columns.append(np.log(np.maximum(x, 1e-12)) if key in LOGGED_FEATURES else x)
    return np.column_stack(columns)


def fit_logistic(x: np.ndarray, y: np.ndarray, ridge: float = 1e-2, iterations: int = 100):
    """Logistic regression with a small ridge penalty, by Newton's method. Returns a scoring function.

    Features are standardized with the training mean and standard deviation; the intercept is not penalized.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mean = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale == 0] = 1.0
    z = np.column_stack([np.ones(len(x)), (x - mean) / scale])
    penalty = ridge * np.eye(z.shape[1])
    penalty[0, 0] = 0.0
    beta = np.zeros(z.shape[1])
    for _ in range(iterations):
        prob = 1 / (1 + np.exp(-np.clip(z @ beta, -30, 30)))
        gradient = z.T @ (prob - y) + penalty @ beta * len(y)
        hessian = (z * (prob * (1 - prob))[:, None]).T @ z + penalty * len(y)
        step = np.linalg.solve(hessian, gradient)
        beta -= step
        if np.max(np.abs(step)) < 1e-10:
            break

    def score(new: np.ndarray) -> np.ndarray:
        return np.column_stack([np.ones(len(new)), (np.asarray(new, dtype=float) - mean) / scale]) @ beta

    score.beta = beta
    return score


def catching_threshold(scores: np.ndarray, large: np.ndarray, target: float = CATCH_TARGET) -> float:
    """The largest threshold t such that warning when score >= t catches at least ``target`` of the large errors."""
    caught_scores = np.sort(np.asarray(scores, dtype=float)[np.asarray(large, dtype=bool)])
    if len(caught_scores) == 0:
        return float("inf")
    # Warning on the top k large-error scores catches k of them; keep the smallest k with k >= target * count.
    k = int(np.ceil(target * len(caught_scores) - 1e-9))
    return float(caught_scores[len(caught_scores) - max(k, 1)])


def held_out(scores_or_features: np.ndarray, large: np.ndarray, worlds: np.ndarray, combined: bool):
    """Leave one world out. Returns (held-out score per case, held-out warning per case).

    For each world, the rule is tuned on the other worlds only: a combined rule is fit there, and
    either rule's threshold is the one that catches ``CATCH_TARGET`` of the training large errors.
    A single signal's score needs no fitting, so only its threshold depends on the training worlds.
    """
    large = np.asarray(large, dtype=bool)
    worlds = np.asarray(worlds)
    score = np.full(len(large), np.nan)
    warn = np.zeros(len(large), dtype=bool)
    for w in np.unique(worlds):
        test = worlds == w
        train = ~test
        if combined:
            if large[train].all() or not large[train].any():
                continue
            fitted = fit_logistic(scores_or_features[train], large[train])
            train_score, test_score = fitted(scores_or_features[train]), fitted(scores_or_features[test])
        else:
            train_score, test_score = scores_or_features[train], scores_or_features[test]
        score[test] = test_score
        warn[test] = test_score >= catching_threshold(train_score, large[train])
    return score, warn


def within_world_auc(scores: np.ndarray, large: np.ndarray, worlds: np.ndarray) -> float:
    """Mean over worlds of the AUC inside each world (worlds where it is undefined are left out)."""
    values = [auc(scores[worlds == w], large[worlds == w]) for w in np.unique(worlds)]
    values = [v for v in values if not np.isnan(v)]
    return float(np.mean(values)) if values else float("nan")


def _cell(value: float, se: float, percent: bool = False) -> str:
    if np.isnan(value):
        return "n/a"
    if percent:
        return f"{100 * value:.0f}% ± {100 * se:.0f}"
    return f"{value:.2f} ± {se:.2f}"


def run(
    sizes: list[int],
    catalogs: int,
    repeats: int,
    truth_runs: int,
    seed: int,
    workers: int,
    costs: bool = False,
    held_out_worlds: bool = False,
) -> str:
    """The Markdown report. ``costs`` and ``held_out_worlds`` add sections after the reward ones and leave those unchanged."""
    worlds = sorted({(s.hidden_appeal, s.sponsored_annoyance) for s in SCENARIOS})
    targets = [p.name for p in target_policies(Catalog.generate(SimConfig()))]
    truth_keys = [(w, c, p) for w in worlds for c in range(catalogs) for p in targets]
    keys = [(s, c, n) for s in SCENARIOS for c in range(catalogs) for n in sizes for _ in range(repeats)]
    truth_seeds, job_seeds, boot_seed = np.random.SeedSequence(seed).spawn(3)

    rows = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        truths = dict(pool.map(truth_job, [(*k, truth_runs, s) for k, s in zip(truth_keys, truth_seeds.spawn(len(truth_keys)))]))
        jobs = [(*k, s, costs) for k, s in zip(keys, job_seeds.spawn(len(keys)))]
        for dataset, ((name, catalog_seed, n), out) in enumerate(pool.map(estimate_job, jobs)):
            scenario = next(s for s in SCENARIOS if s.name == name)
            world = (scenario.hidden_appeal, scenario.sponsored_annoyance)
            for p, (estimates, sig, *cost_part) in out.items():
                truth = truths[(world, catalog_seed, p)].reward
                rows.append(
                    {
                        "dataset": dataset,
                        "scenario": name,
                        "world": worlds.index(world),
                        "n": n,
                        "far": p in FAR_TARGETS,
                        "error": {e: (estimates[e] - truth) / truth for e in ESTIMATORS},
                        **sig,
                    }
                )
                if cost_part:
                    true_cost = truths[(world, catalog_seed, p)].cost
                    cost_estimates, cost_sig = cost_part
                    rows[-1]["cost_error"] = {e: (cost_estimates[e] - true_cost) / true_cost for e in ESTIMATORS}
                    rows[-1]["cost_gap"] = cost_sig["gap"]
                    rows[-1]["cost_spread"] = cost_sig["spread"]
    truth_se = max(v.reward_stderr / v.reward for v in truths.values())
    boot_rng = np.random.default_rng(boot_seed)

    groups = [(f"{'far' if far else 'near'}, {n:,}", far, n) for far in (False, True) for n in sizes]
    scope = "Rewards, then costs in the sections below. " if costs else "Rewards only. "
    lines = [
        f"All {len(SCENARIOS)} stress test scenarios, {catalogs} catalogs, {repeats} logged datasets per scenario, "
        f"catalog and size from the default logging policy. Near targets: "
        f"{', '.join(p for p in targets if p not in FAR_TARGETS)}. Far targets: {', '.join(FAR_TARGETS)}. "
        f"{scope}Truth from {truth_runs:,} sessions per policy, catalog and world (its standard error is at "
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
    world_names = [f"appeal {a:g}, annoyance {b:g}" for a, b in worlds]
    if costs:
        lines += cost_sections(rows, groups, select, boot_rng, truths)
    if held_out_worlds:
        for kind in ("reward", "cost") if costs else ("reward",):
            lines += held_out_sections(rows, sizes, kind, world_names, boot_rng)
    return "\n".join(lines)


def _error_key(kind: str) -> str:
    return "error" if kind == "reward" else "cost_error"


def _signal_key(kind: str, key: str) -> str:
    return f"cost_{key}" if kind == "cost" and key in ("gap", "spread") else key


def cost_sections(rows, groups, select, boot_rng, truths) -> list[str]:
    """How often each cost estimate is far off, and the AUC of each signal for large cost errors."""
    cost_se = max(v.cost_stderr / v.cost for v in truths.values())
    lines = [
        "## Costs",
        "",
        f"The same datasets, scored on cost. The true cost's standard error is at most {100 * cost_se:.2f}% of the "
        f"true cost. A large error is one above {100 * LARGE_ERROR:.0f}% of the true cost. The gap and spread are "
        "computed from the cost estimates; the other signals are the same as for rewards.",
        "",
        "### How often each estimator's cost error is large",
        "",
        "| Estimator | " + " | ".join(g[0] for g in groups) + " |",
        "|---|" + "---:|" * len(groups),
    ]
    for e in ESTIMATORS:
        cells = []
        for _, far, n in groups:
            large = np.array([abs(r["cost_error"][e]) > LARGE_ERROR for r in select(far, n)])
            cells.append(f"{100 * large.mean():.0f}% of {len(large)}")
        lines.append(f"| {e} | " + " | ".join(cells) + " |")
    lines.append("")
    for e in SCORED:
        lines += [f"### AUC for {e}'s cost", "", "| Signal | " + " | ".join(g[0] for g in groups) + " |", "|---|" + "---:|" * len(groups)]
        for key, (label, direction) in SIGNALS.items():
            cells = []
            for _, far, n in groups:
                sel = select(far, n)
                score = direction * np.array([r[_signal_key("cost", key)] for r in sel])
                large = np.array([abs(r["cost_error"][e]) > LARGE_ERROR for r in sel])
                ds = np.array([r["dataset"] for r in sel])
                value = auc(score, large)
                se = bootstrap_se(ds, lambda i: auc(score[i], large[i]), BOOTSTRAP, boot_rng) if not np.isnan(value) else float("nan")
                cells.append(_cell(value, se))
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        lines.append("")
    return lines


def held_out_sections(rows, sizes, kind, world_names, boot_rng) -> list[str]:
    """Leave one world out, far targets only (near targets almost never have a large error)."""
    error_key = _error_key(kind)
    lines = [
        f"## Held-out worlds ({kind}s, far targets)",
        "",
        f"Each world is held out in turn; rules are tuned on the other {len(world_names) - 1} and scored on it. "
        f"A rule's threshold is set to catch {100 * CATCH_TARGET:.0f}% of the large errors in the training worlds, "
        "so a held-out catch rate well below that means the threshold did not carry over. Held-out AUC: single "
        "signals are scored inside each world and averaged over worlds; the combined rule's held-out scores are "
        "pooled over worlds. The in-sample row fits and scores the combined rule on all worlds at once, which is "
        "optimistic and is there only for comparison. With only "
        f"{len(world_names)} worlds, a rule can look transferable here and still fail on a fifth. ± is a bootstrap "
        "standard error over logged datasets with the tuned rules held fixed, so it leaves out the noise in tuning.",
        "",
    ]
    for e in ("SNPDIS", "DR", "Direct"):
        header = []
        for n in sizes:
            header += [f"AUC, {n:,}", f"caught / false alarms, {n:,}"]
        lines += [f"### {e}", "", "| Rule | " + " | ".join(header) + " |", "|---|" + "---|" * len(header)]
        per_world = {}
        table = {}
        for n in sizes:
            sel = [r for r in rows if r["far"] and r["n"] == n]
            large = np.array([abs(r[error_key][e]) > LARGE_ERROR for r in sel])
            worlds = np.array([r["world"] for r in sel])
            ds = np.array([r["dataset"] for r in sel])
            for key, (label, direction) in SIGNALS.items():
                score = direction * np.array([r[_signal_key(kind, key)] for r in sel])
                _, warn = held_out(score, large, worlds, combined=False)
                value = within_world_auc(score, large, worlds)
                se = bootstrap_se(ds, lambda i: within_world_auc(score[i], large[i], worlds[i]), BOOTSTRAP, boot_rng)
                table.setdefault(label.split(" (")[0], []).extend(_rate_cells(value, se, warn, large, ds, boot_rng))
            x = feature_matrix(sel, "cost_" if kind == "cost" else "")
            score, warn = held_out(x, large, worlds, combined=True)
            known = ~np.isnan(score)
            value = auc(score[known], large[known])
            se = bootstrap_se(ds[known], lambda i: auc(score[known][i], large[known][i]), BOOTSTRAP, boot_rng)
            table.setdefault("combined, held out", []).extend(_rate_cells(value, se, warn, large, ds, boot_rng))
            if large.all() or not large.any():
                table.setdefault("combined, in-sample", []).extend(["n/a", "n/a"])
            else:
                fitted = fit_logistic(x, large)
                inside = fitted(x)
                inside_warn = inside >= catching_threshold(inside, large)
                se = bootstrap_se(ds, lambda i: auc(inside[i], large[i]), BOOTSTRAP, boot_rng)
                table.setdefault("combined, in-sample", []).extend(_rate_cells(auc(inside, large), se, inside_warn, large, ds, boot_rng))
            for w, name in enumerate(world_names):
                mask = worlds == w
                if not mask.any():
                    continue
                caught, false_alarm = rates(warn[mask], large[mask])
                world_auc = float("nan") if np.isnan(score[mask]).any() else auc(score[mask], large[mask])
                per_world.setdefault(name, []).extend(
                    [
                        "n/a" if np.isnan(world_auc) else f"{world_auc:.2f}",
                        f"{100 * large[mask].mean():.0f}% of {mask.sum()}",
                        ("n/a" if np.isnan(caught) else f"{100 * caught:.0f}%")
                        + " / "
                        + ("n/a" if np.isnan(false_alarm) else f"{100 * false_alarm:.0f}%"),
                    ]
                )
        for name, cells in table.items():
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
        lines += [
            "",
            "Combined rule, by held-out world:",
            "",
            "| Held-out world | "
            + " | ".join(f"AUC, {n:,} | {e} large, {n:,} | caught / false alarms, {n:,}" for n in sizes)
            + " |",
            "|---|" + "---|" * (3 * len(sizes)),
        ]
        for name, cells in per_world.items():
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
        lines.append("")
    return lines


def _rate_cells(value, se, warn, large, ds, boot_rng) -> list[str]:
    caught, false_alarm = rates(warn, large)
    se_c = bootstrap_se(ds, lambda i: rates(warn[i], large[i])[0], BOOTSTRAP, boot_rng)
    se_f = bootstrap_se(ds, lambda i: rates(warn[i], large[i])[1], BOOTSTRAP, boot_rng)
    return [_cell(value, se), f"{_cell(caught, se_c, True)} / {_cell(false_alarm, se_f, True)}"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 5000])
    parser.add_argument("--catalogs", type=int, default=3)
    parser.add_argument("--repeats", type=int, default=40)
    parser.add_argument("--truth", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=4004)
    parser.add_argument("--workers", type=int, default=max(1, min(4, (os.cpu_count() or 2) - 1)))
    parser.add_argument("--costs", action="store_true", help="also score the signals against large cost errors")
    parser.add_argument("--held-out", action="store_true", help="tune rules on all worlds but one and score them on it")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    start = time.time()
    report = run(args.sizes, args.catalogs, args.repeats, args.truth, args.seed, args.workers, args.costs, args.held_out)
    report += f"\nFinished in {time.time() - start:.0f} s with seed {args.seed}.\n"
    print(report)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)


if __name__ == "__main__":
    main()
