"""Can a width computed from the logs fix SNPDIS's far target intervals? (issue #52)

On far targets SNPDIS's normal interval is too narrow, and narrowest when the estimate is low.
Every width here needs only the logs, and has one constant ``c`` that makes it wider:

- ``scaled``: ``c`` times the usual (delta method) standard error. The baseline: a width that
  can't beat this one adds nothing.
- ``variance bound``: the variance of the influence values, plus ``c`` of its own standard errors.
- ``tail``: a Pareto tail (Hill's estimate) fitted to the largest influence values in size, and
  followed ``c`` times further out than the logs reach. It replaces those values' part of the
  variance, and never makes it smaller.
- ``weights only``: ``c`` times the standard error SNPDIS would have if outcomes were unrelated
  to the weights: the logged covariance of the outcomes between steps, times the products of the
  normalized weights. It never looks at which outcomes the large weights landed on.

Each constant is chosen on three stress test worlds, as the smallest that covers 95% of the far
target cases there, and scored on the fourth. Rewards and costs get their own. The normal and
bootstrap intervals from ``recarena.intervals`` have nothing to choose.

python -m recarena.snpdis_widths --truth-file results/coverage-run/truth.csv --output results/snpdis_widths.md

Without ``--truth-file`` (written by ``python -m recarena.coverage``) it measures the true
values first, which takes much longer.
"""

from __future__ import annotations

import argparse
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from .benchmark import target_policies
from .coverage import KINDS, _read_truth, build_config, truth_job, worlds
from .data import collect
from .estimators import EstimationTask
from .intervals import Z, SessionStats, bootstrap_counts, intervals, session_stats
from .policies import SoftmaxPolicy
from .simulator import Catalog
from .stress import FAR_TARGETS

TUNED = ("scaled", "variance bound", "tail", "weights only")
FIXED = ("normal", "percentile", "studentized")
GRID = np.concatenate([[0.0], np.geomspace(0.1, 10_000, 1001)])
GOAL = 0.95
COLUMNS = (
    "value", "truth", "n", "variance", "variance_se", "rest", "threshold", "tail_count", "tail_index", "weights_se",
    "percentile_low", "percentile_high", "studentized_low", "studentized_high",
)


def tail_fit(influence: np.ndarray) -> tuple[float, float, int, float]:
    """(sum of squares outside the tail, threshold, tail count, Hill's tail index) of |influence|.

    The tail is the largest min(n / 5, 3 sqrt(n)) values, the usual choice for smoothing
    importance weights (Vehtari et al.). An index of 0.5 or more means an infinite variance.
    """
    x = np.sort(np.abs(influence))
    n = len(x)
    m = int(np.ceil(min(n / 5, 3 * np.sqrt(n))))
    threshold = x[n - m - 1]
    index = float(np.mean(np.log(x[n - m :] / threshold))) if threshold > 0 else 0.0
    return float(np.sum(x[: n - m] ** 2)), float(threshold), m, index


def tail_second_moment(index, reach):
    """Mean of (X / threshold)^2 for a Pareto tail, leaving out its top ``1 / reach`` of probability."""
    a = 1 - 2 * np.asarray(index, dtype=float)
    log_reach = np.log(np.asarray(reach, dtype=float))
    near_zero = np.abs(a) < 1e-9
    safe = np.where(near_zero, 1.0, a)
    return np.where(near_zero, log_reach, -np.expm1(-safe * log_reach) / safe)


def weights_only_se(stats: SessionStats, values: np.ndarray) -> float:
    """SNPDIS's standard error if the outcomes (n, horizon) were unrelated to the weights."""
    normalized = stats.denominator / stats.denominator.mean(axis=0)
    covariance = np.cov(values, rowvar=False, ddof=0).reshape(values.shape[1], -1)
    return float(np.sqrt(np.sum(normalized.T @ normalized * covariance) / (stats.n * (stats.n - 1))))


def summary(stats: SessionStats, values: np.ndarray, truth: float, counts: np.ndarray) -> list[float]:
    """One dataset, target and outcome as ``COLUMNS``: enough to build every width for any constant."""
    squares = stats.influence() ** 2
    fixed = intervals(stats, counts)
    return [
        stats.value(), truth, stats.n, squares.mean(), squares.std() / np.sqrt(stats.n), *tail_fit(np.sqrt(squares)),
        weights_only_se(stats, values), *fixed["percentile"], *fixed["studentized"],
    ]


def standard_error(rows: np.ndarray, method: str, c) -> np.ndarray:
    """The width's standard error for each row (rows, len(COLUMNS)). ``c`` broadcasts against rows."""
    col = {name: rows[:, i] for i, name in enumerate(COLUMNS)}
    n, variance = col["n"], col["variance"]
    if method == "scaled":
        return c * np.sqrt(variance / (n - 1))
    if method == "weights only":
        return c * col["weights_se"]
    if method == "variance bound":
        return np.sqrt((variance + c * col["variance_se"]) / (n - 1))
    if method == "tail":
        # Reaching less far than the logs themselves (c < 1) makes no sense, so it counts as 1.
        reach = np.maximum(c, 1.0) * col["tail_count"]
        tail = col["tail_count"] * col["threshold"] ** 2 * tail_second_moment(col["tail_index"], reach)
        return np.sqrt(np.maximum(variance, (col["rest"] + tail) / n) / (n - 1))
    raise ValueError(f"unknown width {method!r}")


def choose_constant(rows: np.ndarray, method: str) -> tuple[float, bool]:
    """(the smallest constant in ``GRID`` that covers ``GOAL`` of the rows, whether one did).

    If none does, it is the largest constant.
    """
    error = np.abs(rows[:, 0] - rows[:, 1])
    for c in GRID:
        if np.mean(error <= Z * standard_error(rows, method, c)) >= GOAL:
            return float(c), True
    return float(GRID[-1]), False


def bounds(rows: np.ndarray, method: str, c: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Lower and upper ends of the interval for every row."""
    if method in ("percentile", "studentized"):
        i = COLUMNS.index(f"{method}_low")
        return rows[:, i], rows[:, i + 1]
    half = Z * (standard_error(rows, "scaled", 1.0) if method == "normal" else standard_error(rows, method, c))
    return rows[:, 0] - half, rows[:, 0] + half


def held_out(rows: np.ndarray, world: np.ndarray, far: np.ndarray) -> tuple[dict, dict]:
    """Every method's interval, as (low, high), with the constants for a world chosen on the others.

    Also returns {method: [(constant, reached the goal) for each held-out world]}.
    """
    ends = {m: bounds(rows, m) for m in FIXED}
    chosen: dict[str, list] = {m: [] for m in TUNED}
    for m in TUNED:
        low, high = np.empty(len(rows)), np.empty(len(rows))
        for w in np.unique(world):
            here = world == w
            c, reached = choose_constant(rows[~here & far], m)
            chosen[m].append((c, reached))
            low[here], high[here] = bounds(rows[here], m, c)
        ends[m] = (low, high)
    return ends, chosen


def estimate_job(job):
    """One logged dataset: (target, kind, summary) for every target and outcome."""
    world, catalog_seed, n, resamples, truths, seed = job
    config = build_config(world, catalog_seed)
    catalog = Catalog.generate(config)
    data_rng, boot_rng = [np.random.default_rng(s) for s in seed.spawn(2)]
    data = collect(config, catalog, SoftmaxPolicy(catalog, "logging"), n, data_rng)
    counts = bootstrap_counts(n, resamples, boot_rng)
    out = []
    for p in target_policies(catalog):
        ratios = None
        for kind, values in zip(KINDS, (data.rewards, data.costs)):
            task = EstimationTask(data, values, p, config.examine_decay, boot_rng)
            if ratios is None:
                ratios = task.ratios
            else:
                task.__dict__["ratios"] = ratios  # a cached property; the ratios don't depend on the outcome
            out.append((p.name, kind, summary(session_stats(task, "SNPDIS"), values, truths[p.name][kind], counts)))
    return out


def simulate(sizes, catalogs, repeats, resamples, truths, seed, workers) -> dict[str, np.ndarray]:
    """Arrays with one entry per dataset, target and outcome: rows, world, dataset, n, far and kind."""
    keys = [(w, c, n) for w in worlds() for c in range(catalogs) for n in sizes for _ in range(repeats)]
    seeds = np.random.SeedSequence(seed).spawn(len(keys))
    names = [p.name for p in target_policies(Catalog.generate(build_config(worlds()[0], 0)))]
    jobs = []
    for (w, c, n), s in zip(keys, seeds):
        by_policy = {p: dict(zip(KINDS, (truths[(w, c, p)].reward, truths[(w, c, p)].cost))) for p in names}
        jobs.append((w, c, n, resamples, by_policy, s))
    with ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(estimate_job, jobs))
    flat = [
        (row, worlds().index(w), i, n, policy in FAR_TARGETS, kind)
        for i, ((w, _, n), out) in enumerate(zip(keys, results))
        for policy, kind, row in out
    ]
    return dict(zip(("rows", "world", "dataset", "n", "far", "kind"), (np.array(x) for x in zip(*flat))))


def cluster_se(hit: np.ndarray, dataset: np.ndarray) -> float:
    """Standard error of a mean when cases from the same logged dataset are not independent."""
    _, index = np.unique(dataset, return_inverse=True)
    sums = np.bincount(index, weights=hit - hit.mean())
    g = len(sums)
    return float(np.sqrt(g / (g - 1) * np.sum(sums**2)) / len(hit)) if g > 1 else float("nan")


def within_correlation(x: np.ndarray, y: np.ndarray, group: np.ndarray) -> float:
    """Correlation after removing each group's own average, so differences between groups don't count."""
    _, index = np.unique(group, return_inverse=True)
    x, y = (v - (np.bincount(index, weights=v) / np.bincount(index))[index] for v in (x, y))
    return float(np.sum(x * y) / np.sqrt(np.sum(x**2) * np.sum(y**2)))


def render(cells: dict, setup: str) -> str:
    lines = [
        setup,
        "",
        "Coverage is of a 95% interval, ± a standard error that keeps the targets of one logged dataset together. "
        "Low: the share of cases where the whole interval is below the true value. Width: the median full width, as a "
        "share of the true value. Correlation: between the error and the width, within each world, catalog and target, "
        "so positive means low estimates get narrow intervals. Worlds are hidden appeal/sponsored annoyance.",
        "",
    ]
    names = [f"{w[0]:g}/{w[1]:g}" for w in worlds()]
    for kind in KINDS:
        k = cells["kind"] == kind
        rows, world, far, n, dataset = (cells[x][k] for x in ("rows", "world", "far", "n", "dataset"))
        ends, chosen = held_out(rows, world, far)
        truth = rows[:, 1]
        error = (rows[:, 0] - truth) / truth  # each world, catalog and target has its own truth
        for label, group in (("far", far), ("near", ~far)):
            lines += [
                f"## {kind.capitalize()}s, {label} targets, constants chosen on the other three worlds",
                "",
                "| Sessions | Interval | Coverage | Low | Width | Correlation | Coverage in each held-out world |",
                "|---:|---|---:|---:|---:|---:|---|",
            ]
            for size in np.unique(n):
                for m in FIXED + TUNED:
                    s = group & (n == size)
                    low, high = ends[m]
                    hit = ((low <= truth) & (truth <= high)).astype(float)
                    width = (high - low) / truth
                    each = " / ".join(f"{100 * hit[s & (world == w)].mean():.0f}%" for w in np.unique(world))
                    lines.append(
                        f"| {size:,} | {m} | {100 * hit[s].mean():.1f}% ± {100 * cluster_se(hit[s], dataset[s]):.1f} | "
                        f"{100 * np.mean(high[s] < truth[s]):.1f}% | {100 * np.median(width[s]):.1f}% | "
                        f"{within_correlation(error[s], width[s], truth[s]):.2f} | {each} |"
                    )
            lines.append("")
        lines += [
            f"## Constants chosen, {kind}s",
            "",
            f"The smallest that covered {GOAL:.0%} of far cases in the other three worlds. \"Not reached\" means that even "
            f"the largest one tried ({GRID[-1]:,.0f}) didn't, and that one was used.",
            "",
            "| Width | " + " | ".join(f"for {w}" for w in names) + " |",
            "|---|" + "---:|" * len(names),
        ]
        for m in TUNED:
            lines.append(f"| {m} | " + " | ".join(f"{c:,.2f}" if ok else "not reached" for c, ok in chosen[m]) + " |")
        index = rows[far, COLUMNS.index("tail_index")]
        lines += [
            "",
            f"Tail index on far targets: median {np.median(index):.2f}, and at least 0.5 (infinite variance) in "
            f"{100 * np.mean(index >= 0.5):.0f}% of cases.",
            "",
        ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 5000])
    parser.add_argument("--catalogs", type=int, default=5)
    parser.add_argument("--repeats", type=int, default=8, help="Logged datasets per world, catalog and size")
    parser.add_argument("--resamples", type=int, default=500, help="For the bootstrap intervals")
    parser.add_argument("--truth-file", default=None, help="truth.csv from a recarena.coverage run")
    parser.add_argument("--truth", type=int, default=500_000, help="Sessions per true value, without --truth-file")
    parser.add_argument("--seed", type=int, default=52)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    start = time.time()
    data_seed, truth_seed = np.random.SeedSequence(args.seed).spawn(2)
    if args.truth_file:
        if not os.path.exists(args.truth_file):
            parser.error(f"no such file: {args.truth_file}")
        truths = _read_truth(args.truth_file)
        source = "the saved true values of a `recarena.coverage` run"
    else:
        policies = [p.name for p in target_policies(Catalog.generate(build_config(worlds()[0], 0)))]
        keys = [(w, c, p) for w in worlds() for c in range(args.catalogs) for p in policies]
        jobs = [(*k, args.truth, s) for k, s in zip(keys, truth_seed.spawn(len(keys)))]
        with ProcessPoolExecutor(args.workers) as pool:
            truths = dict(pool.map(truth_job, jobs))
        source = f"true values from {args.truth:,} sessions per policy"
    cells = simulate(args.sizes, args.catalogs, args.repeats, args.resamples, truths, data_seed.generate_state(1)[0], args.workers)
    per_size = len(worlds()) * args.catalogs * args.repeats
    report = render(
        cells,
        f"SNPDIS in the {len(worlds())} stress test worlds: {args.catalogs} catalogs and {args.repeats} logged datasets per "
        f"catalog, world and size, so {per_size:,} datasets per size, scored against {source}. "
        f"Seed {args.seed}, {args.resamples} bootstrap resamples.",
    )
    report += f"\nFinished in {time.time() - start:.0f} s.\n"
    print(report)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)


if __name__ == "__main__":
    main()
