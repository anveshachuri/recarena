"""How fast does SNPDIS's bias on far targets shrink, and what does it do to intervals? (issue #35)

This reads the logged datasets saved by ``python -m recarena.coverage`` (its ``--output-dir``)
and runs no new simulation. For each stress test world, target and sample size it reports
SNPDIS's average error, the actual spread of its estimates, and the standard error its normal
(delta method) interval uses. It fits how fast each shrinks with the number of sessions, and
checks how much of the missing coverage comes from the interval's center and how much from
its width.

python -m recarena.snpdis_bias --coverage-dir results/coverage-run --output results/snpdis_bias.md
"""

from __future__ import annotations

import argparse
import json
import os

import numpy as np

from .coverage import KINDS, METHODS, _part_path, _read_rows, _read_truth, plan
from .intervals import Z
from .stress import FAR_TARGETS

MIN_T = 3.0  # Fit a rate only if the bias is at least this many standard errors from 0 at every size.


def load(coverage_dir: str, estimator: str = "SNPDIS") -> tuple[dict, dict, float]:
    """Errors and standard errors of every saved dataset, as shares of the true value.

    Returns (config, cells, worst truth standard error). ``cells`` maps (world, policy, kind)
    to {size: one (datasets, 2) array per catalog}, with columns error and standard error.
    """
    with open(os.path.join(coverage_dir, "config.json"), encoding="utf-8") as f:
        config = json.load(f)
    truths = _read_truth(os.path.join(coverage_dir, "truth.csv"))
    if truths is None:
        raise FileNotFoundError(f"no truth.csv in {coverage_dir}; run recarena.coverage first")
    _, parts = plan(
        config["sizes"], config["catalogs"], config["repeats"], config["truth_runs"], config["resamples"],
        config["seed"], config["dr_repeats"], config["dr_sizes"],
    )
    low = 4 + 2 * METHODS.index("normal") + 1  # columns: policy, kind, estimator, model, value, bounds
    rows: dict[tuple, dict] = {}
    worst = 0.0
    for key, _ in parts:
        world, catalog, n, _ = key
        for row in _read_rows(_part_path(coverage_dir, key)):
            policy, kind, name, value = row[0], row[1], row[2], row[4]
            if name != estimator:
                continue
            t = truths[(world, catalog, policy)]
            truth, truth_se = (t.reward, t.reward_stderr) if kind == "reward" else (t.cost, t.cost_stderr)
            worst = max(worst, truth_se / truth)
            record = ((value - truth) / truth, (row[low + 1] - row[low]) / (2 * Z) / truth)
            rows.setdefault((world, policy, kind), {}).setdefault(n, {}).setdefault(catalog, []).append(record)
    cells = {k: {n: [np.array(c) for c in by_n[n].values()] for n in by_n} for k, by_n in rows.items()}
    return config, cells, worst


def bias_and_spread(catalogs: list[np.ndarray]) -> tuple[float, float, float, float]:
    """(bias, its Monte Carlo standard error, spread, mean standard error), averaged over catalogs.

    The spread is the standard deviation of the estimates within a catalog (root mean square
    over catalogs), so differences between catalogs don't inflate it.
    """
    bias = np.mean([c[:, 0].mean() for c in catalogs])
    variances = np.array([c[:, 0].var(ddof=1) for c in catalogs])
    bias_se = np.sqrt(np.sum(variances / [len(c) for c in catalogs])) / len(catalogs)
    reported = np.mean([c[:, 1].mean() for c in catalogs])
    return float(bias), float(bias_se), float(np.sqrt(variances.mean())), float(reported)


def rate(sizes, amounts) -> float:
    """Slope of log |amount| on log size (least squares): -1 means it shrinks like 1/n."""
    return float(np.polyfit(np.log(sizes), np.log(np.abs(amounts)), 1)[0])


def rates(by_size: dict[int, list[np.ndarray]], resamples: int, rng: np.random.Generator) -> np.ndarray:
    """Rates of the bias, the spread and the reported standard error, each with a bootstrap standard error.

    Datasets are resampled within each catalog and size. Shape (3, 2): (rate, standard error).
    """
    sizes = sorted(by_size)

    def fit(data):
        stats = np.array([bias_and_spread(data[n]) for n in sizes])
        return [rate(sizes, stats[:, j]) for j in (0, 2, 3)]

    draws = [
        fit({n: [c[rng.integers(len(c), size=len(c))] for c in by_size[n]] for n in sizes}) for _ in range(resamples)
    ]
    return np.column_stack([fit(by_size), np.std(draws, axis=0, ddof=1)])


def coverage_parts(catalogs: list[np.ndarray]) -> tuple[float, float, float, float]:
    """Coverage of the normal interval as it is, with its center, its width, and both corrected.

    The corrections use the truth, so they diagnose and can't be used on real logs. The center
    correction subtracts the catalog's average error. The width correction replaces each
    dataset's standard error with the actual spread of the estimates in that catalog.
    """
    out = []
    for c in catalogs:
        error, se = c[:, 0], c[:, 1]
        centered, spread = error - error.mean(), error.std(ddof=1)
        out.append([np.mean(np.abs(e) <= Z * s) for e, s in ((error, se), (centered, se), (error, spread), (centered, spread))])
    return tuple(float(x) for x in np.mean(out, axis=0))


def error_se_correlation(catalogs: list[np.ndarray]) -> float:
    """Correlation between a dataset's error and its reported standard error, averaged over catalogs.

    Positive means the low estimates come with the small standard errors.
    """
    return float(np.mean([np.corrcoef(c[:, 0], c[:, 1])[0, 1] for c in catalogs]))


def render(config: dict, cells: dict, worst_truth: float, resamples: int, seed: int) -> str:
    rng = np.random.default_rng(seed)
    sizes = sorted(config["sizes"])
    worlds = list(dict.fromkeys(w for w, _, _ in cells))
    near = [p for p in dict.fromkeys(p for _, p, _ in cells) if p not in FAR_TARGETS]
    per_cell = config["catalogs"] * config["repeats"]
    lines = [
        f"SNPDIS in the stress test worlds, from the datasets saved by `python -m recarena.coverage` (seed "
        f"{config['seed']}): {config['catalogs']} catalogs and {config['repeats']} logged datasets per catalog, world "
        f"and size, so {per_cell:,} per cell. Truth from {config['truth_runs']:,} sessions per policy; its standard "
        f"error is at most {100 * worst_truth:.2f}% of the true value and is not included in the errors below. "
        "Everything is a share of the true value, averaged over catalogs. Worlds are hidden appeal/sponsored annoyance.",
        "",
    ]
    for kind in KINDS:
        lines += [
            f"## Bias by sample size, far targets, {kind}",
            "",
            "Average signed error ± Monte Carlo standard error.",
            "",
            "| World | Target | " + " | ".join(f"{n:,}" for n in sizes) + " |",
            "|---|---|" + "---:|" * len(sizes),
        ]
        stats = {(w, p, n): bias_and_spread(cells[(w, p, kind)][n]) for w in worlds for p in FAR_TARGETS for n in sizes}
        for w in worlds:
            for p in FAR_TARGETS:
                row = [f"{100 * stats[(w, p, n)][0]:+.1f}% ± {100 * stats[(w, p, n)][1]:.1f}" for n in sizes]
                lines.append(f"| {w[0]:g}/{w[1]:g} | {p} | " + " | ".join(row) + " |")
        lines += [
            "",
            f"## How fast each part shrinks, far targets, {kind}",
            "",
            f"Slope of the log of each amount on the log of the number of sessions, over {len(sizes)} sizes, ± bootstrap "
            f"standard error ({resamples} resamples of the datasets, seed {seed}). Shrinking like 1/n gives -1, like "
            f"1/sqrt(n) gives -0.5. Blank if the bias is within {MIN_T:g} standard errors of 0 at some size. Spread: the "
            "actual standard deviation of the estimates. Reported: the standard error the normal interval uses.",
            "",
            "| World | Target | Bias | Spread | Reported standard error |",
            "|---|---|---:|---:|---:|",
        ]
        for w in worlds:
            for p in FAR_TARGETS:
                fits = rates(cells[(w, p, kind)], resamples, rng)
                shown = [f"{a:.2f} ± {b:.2f}" for a, b in fits]
                if any(abs(stats[(w, p, n)][0]) < MIN_T * stats[(w, p, n)][1] for n in sizes):
                    shown[0] = ""
                lines.append(f"| {w[0]:g}/{w[1]:g} | {p} | " + " | ".join(shown) + " |")
        lines += [
            "",
            f"## Bias against spread, and where coverage goes, far targets, {kind}",
            "",
            "Coverage of the 95% normal interval as it is, then with its center corrected (the average error removed), "
            "its width corrected (the actual spread used as the standard error), and both. The corrections need the "
            "truth, so they only show where the misses come from. Correlation: between a dataset's error and its own "
            "reported standard error, so a positive value means low estimates come with narrow intervals.",
            "",
            "| World | Target | Sessions | Spread | Reported / spread | Bias / spread | Bias / reported | Correlation | Coverage | Center corrected | Width corrected | Both |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        totals = {n: [] for n in sizes}
        for w in worlds:
            for p in FAR_TARGETS:
                for n in sizes:
                    bias, _, spread, reported = stats[(w, p, n)]
                    parts = coverage_parts(cells[(w, p, kind)][n])
                    corr = error_se_correlation(cells[(w, p, kind)][n])
                    totals[n].append([spread, reported / spread, bias / spread, bias / reported, corr, *parts])
                    lines.append(_row(f"{w[0]:g}/{w[1]:g} | {p} | {n:,}", totals[n][-1]))
        for n in sizes:
            lines.append(_row(f"all | far, averaged | {n:,}", np.mean(totals[n], axis=0)))
        lines.append("")
    lines += [
        "## Near targets, for comparison",
        "",
        f"The largest bias, in size, over the {len(near)} near targets and {len(worlds)} worlds, ± its Monte Carlo "
        "standard error. It is the largest of many cells, so it overstates a typical one.",
        "",
        "| Kind | " + " | ".join(f"{n:,}" for n in sizes) + " |",
        "|---|" + "---:|" * len(sizes),
    ]
    for kind in KINDS:
        row = []
        for n in sizes:
            b, se, _, _ = max((bias_and_spread(cells[(w, p, kind)][n]) for w in worlds for p in near), key=lambda s: abs(s[0]))
            row.append(f"{100 * b:+.2f}% ± {100 * se:.2f}")
        lines.append(f"| {kind} | " + " | ".join(row) + " |")
    lines.append("")
    return "\n".join(lines)


def _row(label: str, v) -> str:
    cells = [f"{100 * v[0]:.1f}%", *(f"{x:.2f}" for x in v[1:5]), *(f"{100 * x:.1f}%" for x in v[5:])]
    return f"| {label} | " + " | ".join(cells) + " |"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coverage-dir", default="results/coverage-run", help="The --output-dir of a finished recarena.coverage run")
    parser.add_argument("--resamples", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=35)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    report = render(*load(args.coverage_dir), args.resamples, args.seed)
    print(report)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)


if __name__ == "__main__":
    main()
