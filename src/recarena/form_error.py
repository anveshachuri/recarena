"""Can any check see a fitted logging policy of the wrong form? (issue #41)

Outside a simulator the logged probabilities often come from a model fitted to the logs.
At the maximum likelihood fit the score is 0, so the score test from
``propensity_check`` can't flag the fit, even when the logging policy isn't a softmax.
This logs with policies a fitted softmax can't match:

- the default policy mixed with 10%, 30% or 50% uniform slates;
- a softmax that also boosts sponsored items, fitted without the sponsored feature;
- a softmax with a fixed random boost per item that neither the fit nor any probe knows about;

and with the default policy, where the softmax has the right form, as a control. For each it
measures how far the fitted probabilities move SNPDIS, PDIS and DR, compared with the exact
ones on the same data, and how often each check flags them:

- each target policy as a probe, the score test, and Bonferroni over all eight probes, as in #29;
- two probes that are not targets: uniform slates, and the fitted policy at half its temperature;
- the score test with the fit made on half the sessions and the test on the other half;
- an adjusted test. Fitting absorbs part of a probe's noise, so its plain z is too small
  when the form is right. This takes out the part of each probe's session sums that is
  linear in the scores of the fitted weights (the usual correction for a moment test at a
  maximum likelihood fit), then applies Bonferroni over the six probes that aren't near the
  logging policy itself.

python -m recarena.form_error --sizes 1000 5000 --repeats 60 --truth 300000 --workers 4
"""

from __future__ import annotations

import argparse
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
from statistics import NormalDist

import numpy as np

from .benchmark import target_policies
from .data import LoggedData, collect
from .estimators import FittedQ, pdis, snpdis
from .policies import SoftmaxPolicy, UniformMixturePolicy
from .propensity_check import (
    CHI2_95,
    LEVEL,
    SCORE_WEIGHTS,
    bonferroni_critical,
    chi_square_statistic,
    score_probes,
    z_statistic,
)
from .propensity_error import FEATURES, fit_softmax_policy, truth_job
from .simulator import Catalog, SimConfig

ESTIMATORS = ("SNPDIS", "PDIS", "DR")
BOOST_SEED = 41  # Fixes the hidden item boost, separately from the catalog and the sessions.


@dataclass(frozen=True)
class ItemBoostPolicy(SoftmaxPolicy):
    """A softmax policy with a fixed extra score per item, on top of its usual features."""

    item_boost: np.ndarray = field(default_factory=lambda: np.zeros(1))

    def scores(self, obs: np.ndarray) -> np.ndarray:
        return super().scores(obs) + self.item_boost / self.temperature


@dataclass(frozen=True)
class Form:
    """How the logs are made, and which features the fitted softmax gets."""

    name: str
    uniform: float = 0.0
    sponsored_weight: float = 0.0
    boost_sd: float = 0.0
    fit: tuple[str, ...] = FEATURES


FORMS = (
    Form("right form (control)"),
    Form("10% uniform", uniform=0.1),
    Form("30% uniform", uniform=0.3),
    Form("50% uniform", uniform=0.5),
    Form("sponsored boost left out of the fit", sponsored_weight=1.0, fit=("history", "quality")),
    Form("hidden item boost", boost_sd=0.5),
)


def logging_policy(form: Form, catalog: Catalog):
    base = SoftmaxPolicy(catalog, form.name, sponsored_weight=form.sponsored_weight)
    if form.boost_sd:
        boost = form.boost_sd * np.random.default_rng(BOOST_SEED).standard_normal(len(catalog.quality))
        base = ItemBoostPolicy(catalog, form.name, sponsored_weight=form.sponsored_weight, item_boost=boost)
    return UniformMixturePolicy(base, form.uniform, form.name) if form.uniform else base


def active_log_prob(data: LoggedData, policy) -> np.ndarray:
    """``policy``'s log probability of each logged slate, (n, horizon), and 0 after a session ends."""
    out = np.zeros((data.n, data.horizon))
    out[data.active] = policy.log_prob(data.obs[data.active], data.slates[data.active])
    return out


def ratios_from(log_prob: np.ndarray, logged: np.ndarray) -> np.ndarray:
    """Same as ``importance_ratios``, from log probabilities that are already computed."""
    return np.exp(log_prob - logged)


def sums_from(log_prob: np.ndarray, logged: np.ndarray) -> np.ndarray:
    return (ratios_from(log_prob, logged) - 1.0).sum(axis=1)


def adjusted_z(sums: np.ndarray, scores: np.ndarray) -> float:
    """z of a probe's session sums after taking out their linear part in the fitted weights' scores.

    ``scores`` is (n, weights) and has mean (almost) 0 at the fit, so this hardly moves the
    mean. It shrinks the spread to what is left once the weights are fitted.
    """
    centered = scores - scores.mean(axis=0)
    slope = np.linalg.lstsq(centered, sums - sums.mean(), rcond=None)[0]
    return z_statistic(sums - scores @ slope)


def _score_test(scores: np.ndarray) -> bool:
    stat, df = chi_square_statistic(scores)
    return bool(df > 0 and stat > CHI2_95[df])


def checks(data: LoggedData, fitted: SoftmaxPolicy, form: Form, targets: list, target_log_prob: dict) -> dict:
    """Whether each check flags ``fitted`` as the source of the logged probabilities."""
    single = NormalDist().inv_cdf(1 - LEVEL / 2)
    logged = active_log_prob(data, fitted)
    sums = {p.name: sums_from(target_log_prob[p.name], logged) for p in targets}
    scores = np.column_stack([sums_from(active_log_prob(data, p), logged) for p in score_probes(fitted)])
    uniform = SoftmaxPolicy(fitted.catalog, "uniform slates", 0.0, 0.0, 0.0)
    sharper = replace(fitted, name="half temperature", temperature=fitted.temperature / 2)
    far = {p.name: sums_from(active_log_prob(data, p), logged) for p in (uniform, sharper)}

    out = {name: abs(z_statistic(s)) > single for name, s in {**sums, **far}.items()}
    out["score test"] = _score_test(scores)
    zs = [abs(z_statistic(s)) for s in [*sums.values(), *scores.T]]
    out["Bonferroni, 8 probes"] = max(zs) > bonferroni_critical(len(zs))

    first, second = np.arange(data.n // 2), np.arange(data.n // 2, data.n)
    half_fit = fit_softmax_policy(fitted.catalog, data.subset(first), form.fit)
    held_out = data.subset(second)
    half_logged = active_log_prob(held_out, half_fit)
    out["score test, half split"] = _score_test(
        np.column_stack([sums_from(active_log_prob(held_out, p), half_logged) for p in score_probes(half_fit)])
    )

    fitted_scores = scores[:, [SCORE_WEIGHTS.index(f) for f in form.fit]]
    probes = [s for name, s in sums.items() if name != "same as logging"] + list(far.values())
    zs = [abs(adjusted_z(s, fitted_scores)) for s in probes]
    out["adjusted, 6 probes"] = max(zs) > bonferroni_critical(len(zs))
    return {name: bool(v) for name, v in out.items()}


def dr_estimates(data: LoggedData, target, ratios: dict, examine_decay: float, seed) -> dict:
    """DR with each set of ratios, cross-fitted on two folds.

    The fitted Q models and their values don't use the logged probabilities, so they are
    computed once. The scores equal ``dr_with_model``'s for each set.
    """
    rng = np.random.default_rng(seed)
    a, b = np.array_split(rng.permutation(data.n), 2)
    q, v = np.zeros((data.n, data.horizon)), np.zeros((data.n, data.horizon))
    for held_out, fit_on in ((a, b), (b, a)):
        model = FittedQ(target, examine_decay).fit(data.subset(fit_on), data.rewards[fit_on], rng)
        for t in range(data.horizon - 1, -1, -1):  # The order dr_with_model draws in.
            here = held_out[data.active[held_out, t]]
            if len(here):
                q[here, t] = model.action_value(t, data.obs[here, t], data.slates[here, t])
                v[here, t] = model.state_value(t, data.obs[here, t], rng)
    out = {}
    for source, ratio in ratios.items():
        score = np.zeros(data.n)
        for t in range(data.horizon - 1, -1, -1):
            # After a session ends q, v and the reward are 0 and the ratio is 1, so the score stays 0.
            score = v[:, t] + ratio[:, t] * (data.rewards[:, t] + score - q[:, t])
        out[source] = float(score.mean())
    return out


def form_job(job):
    """One logged dataset: flags, and each estimate with exact and with fitted probabilities.

    Seeded per job, so the worker count doesn't matter.
    """
    config, form, n, seed, with_dr = job
    catalog = Catalog.generate(config)
    targets = target_policies(catalog)
    log_seed, model_seed = seed.spawn(2)
    data = collect(config, catalog, logging_policy(form, catalog), n, np.random.default_rng(log_seed))
    fitted = fit_softmax_policy(catalog, data, form.fit)
    target_log_prob = {p.name: active_log_prob(data, p) for p in targets}
    logged = {"exact": np.where(data.active, data.behavior_log_prob, 0.0), "fitted": active_log_prob(data, fitted)}
    estimates = {}
    for p in targets:
        ratios = {source: ratios_from(target_log_prob[p.name], log_prob) for source, log_prob in logged.items()}
        dr = dr_estimates(data, p, ratios, config.examine_decay, model_seed) if with_dr else None
        for source, ratio in ratios.items():
            values = {"SNPDIS": snpdis(data, data.rewards, ratio), "PDIS": pdis(data, data.rewards, ratio)}
            if with_dr:
                values["DR"] = dr[source]
            estimates[source, p.name] = values
    return checks(data, fitted, form, targets, target_log_prob), estimates


def _spread(values) -> str:
    """Median and 90th percentile. A few huge weights can make the mean of these meaningless."""
    return f"{np.median(values):.1f} ({np.quantile(values, 0.9):.1f})"


def _rate(flags) -> str:
    rate = float(np.mean(flags))
    return f"{100 * rate:.0f}% ± {100 * np.sqrt(rate * (1 - rate) / len(flags)):.0f}"


def run(sizes: list[int], repeats: int, truth_runs: int, seed: int, workers: int, forms=FORMS, with_dr: bool = True) -> str:
    config = SimConfig()
    names = [p.name for p in target_policies(Catalog.generate(config))]
    truth_seeds = np.random.SeedSequence([seed, 0]).spawn(len(names))
    all_names = [f.name for f in FORMS]
    jobs = [
        (config, form, n, s, with_dr)
        for n in sizes
        for form in forms
        for s in np.random.SeedSequence([seed, 1, all_names.index(form.name), n]).spawn(repeats)
    ]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        truths = dict(pool.map(truth_job, [(config, p, truth_runs, s) for p, s in zip(names, truth_seeds)]))
        results = list(pool.map(form_job, jobs))

    lines = [
        "# Fitted logging probabilities of the wrong form (issue #41)",
        "",
        f"Default world, one catalog, rewards. {repeats} logged datasets per form and size. A softmax is fitted to each "
        f"dataset by maximum likelihood and its probabilities replace the exact ones. ± is a Monte Carlo standard error over "
        f"the datasets (a rate of 0% or 100% shows 0, which understates it). Shifts and errors are in percent of the true value, "
        f"from {truth_runs:,} sessions per target. Each check aims to flag {100 * LEVEL:.0f}% of datasets when the form is right.",
        "",
    ]
    for i, n in enumerate(sizes):
        cells = {
            form: results[(i * len(forms) + j) * repeats : (i * len(forms) + j + 1) * repeats]
            for j, form in enumerate(forms)
        }
        tests = list(next(iter(cells.values()))[0][0])
        lines += [
            f"## {n:,} sessions",
            "",
            "### Share of datasets flagged",
            "",
            "| Check | " + " | ".join(f.name for f in forms) + " |",
            "|---|" + "---:|" * len(forms),
        ]
        lines += [f"| {t} | " + " | ".join(_rate([r[0][t] for r in cells[f]]) for f in forms) + " |" for t in tests]
        lines += [
            "",
            "### Shift from using the fitted probabilities (median absolute change, 90th percentile in brackets)",
            "",
            "| Estimator | Target | " + " | ".join(f.name for f in forms) + " |",
            "|---|---|" + "---:|" * len(forms),
        ]
        errors = []
        for estimator in ESTIMATORS if with_dr else ESTIMATORS[:2]:
            for target in names:
                truth = truths[target].reward
                shift_cells, error_cells = [], []
                for f in forms:
                    exact = np.array([r[1]["exact", target][estimator] for r in cells[f]])
                    fitted = np.array([r[1]["fitted", target][estimator] for r in cells[f]])
                    shift = 100 * (fitted - exact) / truth
                    shift_cells.append(_spread(np.abs(shift)))
                    before, after = (100 * np.median(np.abs(e - truth)) / truth for e in (exact, fitted))
                    error_cells.append(f"{before:.1f} / {after:.1f}")
                lines.append(f"| {estimator} | {target} | " + " | ".join(shift_cells) + " |")
                errors.append(f"| {estimator} | {target} | " + " | ".join(error_cells) + " |")
        lines += [
            "",
            "### Median absolute error, exact / fitted probabilities",
            "",
            "| Estimator | Target | " + " | ".join(f.name for f in forms) + " |",
            "|---|---|" + "---:|" * len(forms),
            *errors,
            "",
        ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sizes", type=int, nargs="+", default=[2000])
    parser.add_argument("--repeats", type=int, default=50)
    parser.add_argument("--truth", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=4004)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--no-dr", action="store_true", help="skip DR, which takes most of the time")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    command = (
        f"python -m recarena.form_error --sizes {' '.join(map(str, args.sizes))} --repeats {args.repeats} "
        f"--truth {args.truth} --seed {args.seed} --workers {args.workers}"
        + (" --no-dr" if args.no_dr else "")
        + (f" --output {args.output}" if args.output else "")
    )
    start = time.time()
    report = run(args.sizes, args.repeats, args.truth, args.seed, args.workers, with_dr=not args.no_dr)
    report += f"\nCommand: `{command}`\n\nFinished in {time.time() - start:.0f} s with seed {args.seed}.\n"
    print(report)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)


if __name__ == "__main__":
    main()
