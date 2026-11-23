"""Do 95% confidence intervals for off-policy estimates cover the truth? (issue #14)

For each stress test world, catalog and sample size, this logs many datasets with the
logging policy, builds every interval in ``recarena.intervals`` for every target policy,
and checks each against the true value from on-policy runs. It reports coverage (with its
Monte Carlo standard error), how often an interval misses low and high, and how wide it is.

The weighted estimators need no fitted model, so worlds that differ only in the model give
them the same numbers. They are computed once per world. DR is computed once per model the
world's scenarios use.

python -m recarena.coverage --sizes 1000 5000 20000 --catalogs 5 --repeats 500 --truth 500000
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np

from .benchmark import target_policies
from .data import TrueValue, collect, true_value
from .estimators import EstimationTask
from .intervals import INTERVAL_ESTIMATORS, METHODS, bootstrap_counts, intervals, session_stats
from .policies import SoftmaxPolicy
from .simulator import Catalog, SimConfig
from .stress import FAR_TARGETS, SCENARIOS

WEIGHTED = ("IPS", "SNIPS", "PDIS", "SNPDIS")
KINDS = ("reward", "cost")
WIDE = 1.0  # An interval wider than the true value itself counts as uselessly wide.


def worlds() -> list[tuple[float, float]]:
    out = []
    for s in SCENARIOS:
        if (s.hidden_appeal, s.sponsored_annoyance) not in out:
            out.append((s.hidden_appeal, s.sponsored_annoyance))
    return out


def models_for(world: tuple[float, float]) -> list[bool]:
    """Which fitted models (informed or not) the scenarios in this world use."""
    return sorted({s.informed_model for s in SCENARIOS if (s.hidden_appeal, s.sponsored_annoyance) == world}, reverse=True)


def build_config(world: tuple[float, float], catalog_seed: int) -> SimConfig:
    return replace(SimConfig(), catalog_seed=catalog_seed, hidden_appeal=world[0], sponsored_annoyance=world[1])


def truth_job(job):
    world, catalog_seed, policy_name, runs, seed = job
    config = build_config(world, catalog_seed)
    catalog = Catalog.generate(config)
    policy = next(p for p in target_policies(catalog) if p.name == policy_name)
    return (world, catalog_seed, policy_name), true_value(config, catalog, policy, runs, np.random.default_rng(seed))


def estimate_job(job):
    """One logged dataset: every interval for every target, estimator and kind. Seeded per job.

    Returns rows of (policy, kind, estimator, model, value, low and high for each method).
    ``model`` is "none" for the weighted estimators, else "informed" or "uninformed".
    """
    world, catalog_seed, n, resamples, with_dr, seed = job
    config = build_config(world, catalog_seed)
    catalog = Catalog.generate(config)
    data_rng, boot_rng, model_rng = [np.random.default_rng(s) for s in seed.spawn(3)]
    data = collect(config, catalog, SoftmaxPolicy(catalog, "logging"), n, data_rng)
    counts = bootstrap_counts(n, resamples, boot_rng) if resamples else None
    rows = []
    for p in target_policies(catalog):
        for kind, values in zip(KINDS, (data.rewards, data.costs)):
            jobs = [(e, "none", None) for e in WEIGHTED]
            if with_dr:
                jobs += [("DR", "informed" if inf else "uninformed", inf) for inf in models_for(world)]
            tasks: dict = {}
            for estimator, model, informed in jobs:
                # The weighted estimators share the informed task, so its ratios are computed once.
                key = True if informed is None else informed
                if key not in tasks:
                    tasks[key] = EstimationTask(data, values, p, config.examine_decay, model_rng, key)
                task = tasks[key]
                stats = session_stats(task, estimator)
                ints = intervals(stats, counts)
                row = [p.name, kind, estimator, model, stats.value()]
                for m in METHODS:
                    row += list(ints.get(m, (np.nan, np.nan)))
                rows.append(row)
    return (world, catalog_seed, n), rows


def summarize(groups: dict[tuple, list[tuple]]) -> list[dict]:
    """Coverage, miss rates and widths for each (world, model, n, policy, kind, estimator, method).

    ``groups`` maps (world, model, n, policy, kind, estimator) to rows of (value, truth, then
    low and high for each of ``METHODS``), pooled over catalogs.
    """
    out = []
    for (world, model, n, policy, kind, estimator), rs in groups.items():
        a = np.array(rs, dtype=float)
        values, truth = a[:, 0], a[:, 1]
        for j, m in enumerate(METHODS):
            lo, hi = a[:, 2 + 2 * j], a[:, 3 + 2 * j]
            ok = np.isfinite(lo) & np.isfinite(hi)
            if not ok.any():
                continue
            t, l, h = truth[ok], lo[ok], hi[ok]
            covered = (l <= t) & (t <= h)
            cov = float(covered.mean())
            width = (h - l) / np.abs(t)
            out.append(
                {
                    "world": world,
                    "model": model,
                    "n": n,
                    "policy": policy,
                    "far": policy in FAR_TARGETS,
                    "kind": kind,
                    "estimator": estimator,
                    "method": m,
                    "datasets": int(ok.sum()),
                    "coverage": cov,
                    "coverage_se": float(np.sqrt(cov * (1 - cov) / ok.sum())),
                    "miss_low": float(np.mean(h < t)),  # the whole interval is below the truth
                    "miss_high": float(np.mean(l > t)),
                    "median_width": float(np.median(width)),
                    "mean_width": float(np.mean(width)),
                    "wide_share": float(np.mean(width > WIDE)),
                    "rmse": float(np.sqrt(np.mean(((values[ok] - t) / t) ** 2))),
                }
            )
    return out


def _write_truth(path, truths) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["hidden_appeal", "sponsored_annoyance", "catalog", "policy", "reward", "reward_se", "cost", "cost_se"])
        for (world, c, p), t in truths.items():
            w.writerow([*world, c, p, t.reward, t.reward_stderr, t.cost, t.cost_stderr])


def _read_truth(path):
    if not os.path.exists(path):
        return None
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return {
            ((float(r["hidden_appeal"]), float(r["sponsored_annoyance"])), int(r["catalog"]), r["policy"]): TrueValue(
                float(r["reward"]), float(r["reward_se"]), float(r["cost"]), float(r["cost_se"])
            )
            for r in reader
        }


def run(sizes, catalogs, repeats, truth_runs, resamples, seed, workers, output_dir, dr_repeats=None, dr_sizes=None):
    """DR needs two model fits per target and kind, about 40 times the cost of the weighted
    estimators, so it can run on the first ``dr_repeats`` datasets of the ``dr_sizes`` only."""
    dr_repeats = repeats if dr_repeats is None else dr_repeats
    dr_sizes = sizes if dr_sizes is None else dr_sizes
    os.makedirs(output_dir, exist_ok=True)
    ws = worlds()
    policy_names = [p.name for p in target_policies(Catalog.generate(SimConfig()))]
    root = np.random.SeedSequence(seed)
    truth_seeds, estimate_seeds = root.spawn(2)
    truth_keys = [(w, c, p) for w in ws for c in range(catalogs) for p in policy_names]
    estimate_keys = [
        (w, c, n, i < dr_repeats and n in dr_sizes)
        for w in ws
        for c in range(catalogs)
        for n in sizes
        for i in range(repeats)
    ]

    started = time.time()
    fields = ["world", "catalog", "n", "policy", "kind", "estimator", "model", "value"]
    fields += [f"{m}_{side}" for m in METHODS for side in ("low", "high")]
    truth_path = os.path.join(output_dir, "truth.csv")
    blocks_dir = os.path.join(output_dir, "blocks")
    os.makedirs(blocks_dir, exist_ok=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        # Resumable: the truth and each (world, catalog, size) block are saved as soon as they
        # are done, and a rerun with the same arguments reuses them. Every dataset has its own
        # seed, so a resumed run gives the same numbers as an uninterrupted one.
        truths = _read_truth(truth_path)
        if truths is None:
            truth_jobs = [(*k, truth_runs, s) for k, s in zip(truth_keys, truth_seeds.spawn(len(truth_keys)))]
            truths = dict(pool.map(truth_job, truth_jobs))
            _write_truth(truth_path, truths)
            print(f"truth done in {time.time() - started:.0f} s", flush=True)

        jobs = [(w, c, n, resamples, dr, s) for (w, c, n, dr), s in zip(estimate_keys, estimate_seeds.spawn(len(estimate_keys)))]
        blocks: dict[tuple, list] = {}
        for job in jobs:
            blocks.setdefault(job[:3], []).append(job)
        groups: dict[tuple, list[tuple]] = {}
        for b, (key, block_jobs) in enumerate(blocks.items()):
            world, c, n = key
            path = os.path.join(blocks_dir, f"a{world[0]:g}_s{world[1]:g}_c{c}_n{n}.csv")
            if os.path.exists(path):
                with open(path, newline="", encoding="utf-8") as f:
                    reader = csv.reader(f)
                    next(reader)
                    rows = [[r[0], r[1], r[2], r[3], *map(float, r[4:])] for r in reader]
                status = "loaded"
            else:
                rows = [row for _, job_rows in pool.map(estimate_job, block_jobs, chunksize=2) for row in job_rows]
                tmp = path + ".tmp"
                with open(tmp, "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(fields[3:])
                    w.writerows(rows)
                os.replace(tmp, path)
                status = "done"
            for policy, kind, estimator, model, value, *bounds in rows:
                t = truths[(world, c, policy)]
                truth = t.reward if kind == "reward" else t.cost
                groups.setdefault((world, model, n, policy, kind, estimator), []).append((value, truth, *bounds))
            print(f"block {b + 1}/{len(blocks)} {status}: world {world}, catalog {c}, n {n}, {time.time() - started:.0f} s", flush=True)

    summary = summarize(groups)
    with open(os.path.join(output_dir, "summary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader()
        for s in summary:
            w.writerow({**s, "world": f"{s['world'][0]:g}/{s['world'][1]:g}"})
    config = {
        "sizes": sizes,
        "catalogs": catalogs,
        "repeats": repeats,
        "truth_runs": truth_runs,
        "resamples": resamples,
        "dr_repeats": dr_repeats,
        "dr_sizes": dr_sizes,
        "seed": seed,
        "seconds": round(time.time() - started),
    }
    with open(os.path.join(output_dir, "config.json"), "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
    report = render(summary, sizes, config)
    with open(os.path.join(output_dir, "coverage.md"), "w", encoding="utf-8") as f:
        f.write(report)
    return report


def render(summary: list[dict], sizes: list[int], config: dict) -> str:
    def pick(**where):
        return [s for s in summary if all(s[k] == v for k, v in where.items())]

    def pooled(rows, field="coverage"):
        """Mean over cells, each with the same number of datasets."""
        return float(np.mean([r[field] for r in rows])) if rows else float("nan")

    lines = [
        f"{config['catalogs']} catalogs, {config['repeats']} logged datasets per catalog, world and size, "
        f"{config['resamples']} bootstrap resamples (DR on {config['dr_repeats']} datasets at sizes {config['dr_sizes']}), truth from {config['truth_runs']:,} sessions per policy. "
        f"Seed {config['seed']}. Nominal coverage is 95%.",
        "",
    ]
    estimators = [("IPS", "none"), ("SNIPS", "none"), ("PDIS", "none"), ("SNPDIS", "none"), ("DR", "informed")]
    baseline = (0.0, 0.0)
    for kind in KINDS:
        lines += [f"## Reward vs cost: {kind}, baseline world, coverage pooled over catalogs", ""]
        lines.append("| Estimator | Method | Targets | " + " | ".join(f"{n:,}" for n in sizes) + " |")
        lines.append("|---|---|---|" + "---:|" * len(sizes))
        for e, model in estimators:
            for m in METHODS:
                for label, far in (("near", False), ("far", True)):
                    cells = []
                    for n in sizes:
                        rows = pick(world=baseline, model=model, n=n, kind=kind, estimator=e, method=m, far=far)
                        cells.append(f"{100 * pooled(rows):.1f}%" if rows else "")
                    if any(cells):
                        lines.append(f"| {e} | {m} | {label} | " + " | ".join(cells) + " |")
        lines.append("")

    largest = max(sizes)
    lines += [f"## Every world, far targets, reward, {largest:,} sessions", ""]
    lines.append("| World (appeal/annoyance) | Model | Estimator | Method | Coverage | Misses low | Misses high | Median width | Too wide |")
    lines.append("|---|---|---|---|---:|---:|---:|---:|---:|")
    for world in worlds():
        for e, model in [*estimators[:4], *[("DR", "informed" if m else "uninformed") for m in models_for(world)]]:
            for m in METHODS:
                rows = pick(world=world, model=model, n=largest, kind="reward", estimator=e, method=m, far=True)
                if not rows:
                    continue
                lines.append(
                    f"| {world[0]:g}/{world[1]:g} | {model} | {e} | {m} | {100 * pooled(rows):.1f}% | "
                    f"{100 * pooled(rows, 'miss_low'):.1f}% | {100 * pooled(rows, 'miss_high'):.1f}% | "
                    f"{100 * pooled(rows, 'median_width'):.1f}% | {100 * pooled(rows, 'wide_share'):.1f}% |"
                )
    lines += [
        "",
        "Coverage in a single cell has a Monte Carlo standard error of about "
        f"{100 * np.sqrt(0.95 * 0.05 / config['repeats']):.1f} points at 95%. Widths are percent of the true value.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 5000, 20000])
    parser.add_argument("--catalogs", type=int, default=5)
    parser.add_argument("--repeats", type=int, default=500)
    parser.add_argument("--truth", type=int, default=500_000)
    parser.add_argument("--resamples", type=int, default=500)
    parser.add_argument("--seed", type=int, default=14)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--output-dir", default="results/coverage")
    parser.add_argument("--dr-repeats", type=int, default=None, help="DR on only this many datasets per cell (default: all)")
    parser.add_argument("--dr-sizes", type=int, nargs="+", default=None, help="DR at only these sizes (default: all)")
    args = parser.parse_args()
    # One thread per worker: with a multithreaded BLAS, every worker otherwise starts a thread per core.
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    report = run(
        args.sizes, args.catalogs, args.repeats, args.truth, args.resamples, args.seed, args.workers, args.output_dir,
        args.dr_repeats, args.dr_sizes,
    )
    print(report)


if __name__ == "__main__":
    main()
