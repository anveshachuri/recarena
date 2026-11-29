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
            ok = ~np.isnan(lo) & ~np.isnan(hi)  # an infinite interval counts: it covers, and is too wide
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


TRUTH_PART_SIZE = 10  # true values per truth part
PART_SIZE = 125  # logged datasets per estimate part


def plan(sizes, catalogs, repeats, truth_runs, resamples, seed, dr_repeats, dr_sizes):
    """Split the run into independent parts, each with its own seeds.

    Returns (truth_parts, estimate_parts). A truth part is a list of truth jobs. An estimate
    part is ((world, catalog, n, index), jobs) with at most ``PART_SIZE`` datasets of one
    (world, catalog, size) block. Every dataset keeps the seed it would get in one big run,
    so splitting doesn't change any number.
    """
    ws = worlds()
    policy_names = [p.name for p in target_policies(Catalog.generate(SimConfig()))]
    truth_seeds, estimate_seeds = np.random.SeedSequence(seed).spawn(2)
    truth_keys = [(w, c, p) for w in ws for c in range(catalogs) for p in policy_names]
    truth_jobs = [(*k, truth_runs, s) for k, s in zip(truth_keys, truth_seeds.spawn(len(truth_keys)))]
    truth_parts = [truth_jobs[i : i + TRUTH_PART_SIZE] for i in range(0, len(truth_jobs), TRUTH_PART_SIZE)]
    estimate_keys = [
        (w, c, n, i < dr_repeats and n in dr_sizes)
        for w in ws
        for c in range(catalogs)
        for n in sizes
        for i in range(repeats)
    ]
    seeds = estimate_seeds.spawn(len(estimate_keys))
    jobs = [(w, c, n, resamples, dr, s) for (w, c, n, dr), s in zip(estimate_keys, seeds)]
    blocks: dict[tuple, list] = {}
    for job in jobs:
        blocks.setdefault(job[:3], []).append(job)
    parts = []
    for (w, c, n), block_jobs in blocks.items():
        for k in range(0, len(block_jobs), PART_SIZE):
            parts.append(((w, c, n, k // PART_SIZE), block_jobs[k : k + PART_SIZE]))
    return truth_parts, parts


def part_cost(part) -> float:
    """Rough relative cost of an estimate part: DR's model fits dominate."""
    (world, _, n, _), jobs = part
    fits = 2 * len(models_for(world))
    return sum(n * (1 + 20 * fits * job[4]) for job in jobs)


def _part_path(output_dir, key) -> str:
    world, c, n, k = key
    return os.path.join(output_dir, "blocks", f"a{world[0]:g}_s{world[1]:g}_c{c}_n{n}_p{k}.csv")


def _truth_part_path(output_dir, i) -> str:
    return os.path.join(output_dir, "truth", f"part{i}.csv")


def _write_rows(path, header, rows) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    os.replace(tmp, path)


def _read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)
        return [[r[0], r[1], r[2], r[3], *map(float, r[4:])] for r in reader]


def run(
    sizes,
    catalogs,
    repeats,
    truth_runs,
    resamples,
    seed,
    workers,
    output_dir,
    dr_repeats=None,
    dr_sizes=None,
    truth_part=None,
    part=None,
    no_compute=False,
):
    """Run everything that isn't saved yet, then summarize. Returns the Markdown report.

    DR needs two model fits per target and kind, about 40 times the cost of the weighted
    estimators, so it can run on the first ``dr_repeats`` datasets of the ``dr_sizes`` only.

    Every part is saved as soon as it is done, and a rerun with the same arguments reuses
    it. With ``truth_part`` or ``part`` set, only that one part is computed (used to spread
    the run over many machines) and None is returned. With ``no_compute``, a missing part
    is an error instead of being computed.
    """
    dr_repeats = repeats if dr_repeats is None else dr_repeats
    dr_sizes = sizes if dr_sizes is None else dr_sizes
    for sub in ("truth", "blocks"):
        os.makedirs(os.path.join(output_dir, sub), exist_ok=True)
    truth_parts, parts = plan(sizes, catalogs, repeats, truth_runs, resamples, seed, dr_repeats, dr_sizes)
    fields = ["world", "catalog", "n", "policy", "kind", "estimator", "model", "value"]
    fields += [f"{m}_{side}" for m in METHODS for side in ("low", "high")]
    started = time.time()

    def check_allowed(path, what):
        if no_compute:
            raise FileNotFoundError(f"{what} is missing: {path}")

    with ProcessPoolExecutor(max_workers=workers) as pool:
        if part is not None:
            key, jobs = parts[part]
            path = _part_path(output_dir, key)
            if not os.path.exists(path):
                rows = [row for _, job_rows in pool.map(estimate_job, jobs, chunksize=1) for row in job_rows]
                _write_rows(path, fields[3:], rows)
            print(f"part {part} {key} done in {time.time() - started:.0f} s", flush=True)
            return None
        truths = {}
        for i, tjobs in enumerate(truth_parts):
            if truth_part is not None and i != truth_part:
                continue
            path = _truth_part_path(output_dir, i)
            loaded = _read_truth(path)
            if loaded is None:
                check_allowed(path, f"truth part {i}")
                loaded = dict(pool.map(truth_job, tjobs))
                _write_truth(path, loaded)
            truths.update(loaded)
        if truth_part is not None:
            print(f"truth part {truth_part} done in {time.time() - started:.0f} s", flush=True)
            return None
        _write_truth(os.path.join(output_dir, "truth.csv"), truths)

        groups: dict[tuple, list[tuple]] = {}
        for i, (key, jobs) in enumerate(parts):
            world, c, n, _ = key
            path = _part_path(output_dir, key)
            if os.path.exists(path):
                rows = _read_rows(path)
            else:
                check_allowed(path, f"part {i}")
                rows = [row for _, job_rows in pool.map(estimate_job, jobs, chunksize=2) for row in job_rows]
                _write_rows(path, fields[3:], rows)
                print(f"part {i + 1}/{len(parts)} done: {key}, {time.time() - started:.0f} s", flush=True)
            for policy, kind, estimator, model, value, *bounds in rows:
                t = truths[(world, c, policy)]
                truth = t.reward if kind == "reward" else t.cost
                groups.setdefault((world, model, n, policy, kind, estimator), []).append((value, truth, *bounds))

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
    parser.add_argument("--list-parts", action="store_true", help="Print the part ids as JSON and exit (for a CI matrix)")
    parser.add_argument("--truth-part", type=int, default=None, help="Compute only this truth part")
    parser.add_argument("--part", type=int, default=None, help="Compute only this estimate part")
    parser.add_argument("--no-compute", action="store_true", help="Only summarize saved parts; a missing part is an error")
    args = parser.parse_args()
    # One thread per worker: with a multithreaded BLAS, every worker otherwise starts a thread per core.
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    dr_repeats = args.repeats if args.dr_repeats is None else args.dr_repeats
    dr_sizes = args.sizes if args.dr_sizes is None else args.dr_sizes
    if args.list_parts:
        truth_parts, parts = plan(
            args.sizes, args.catalogs, args.repeats, args.truth, args.resamples, args.seed, dr_repeats, dr_sizes
        )
        # most expensive first, so the long parts start early
        order = sorted(range(len(parts)), key=lambda i: -part_cost(parts[i]))
        print(json.dumps({"truth": list(range(len(truth_parts))), "estimate": order}))
        return
    report = run(
        args.sizes, args.catalogs, args.repeats, args.truth, args.resamples, args.seed, args.workers, args.output_dir,
        dr_repeats, dr_sizes, args.truth_part, args.part, args.no_compute,
    )
    if report is not None:
        print(report)

if __name__ == "__main__":
    main()
