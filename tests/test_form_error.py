import numpy as np
import pytest

from recarena import Catalog, SimConfig, SoftmaxPolicy, collect
from recarena.estimators import FittedQ, dr_with_model, importance_ratios
from recarena.form_error import (
    FORMS,
    ItemBoostPolicy,
    active_log_prob,
    adjusted_z,
    dr_estimates,
    logging_policy,
    ratios_from,
    run,
)
from recarena.propensity_check import z_statistic

SHORT = SimConfig(n_items=8, n_topics=3, slate_size=2, horizon=3, catalog_seed=5)


def test_ratios_match_importance_ratios():
    catalog = Catalog.generate(SHORT)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 200, np.random.default_rng(1))
    target = SoftmaxPolicy(catalog, history_weight=3.0)
    assert not data.active.all()  # Some sessions ended early, so the padding is tested too.
    ratios = ratios_from(active_log_prob(data, target), np.where(data.active, data.behavior_log_prob, 0.0))
    np.testing.assert_allclose(ratios, importance_ratios(data, target))


def test_item_boost_changes_the_scores_by_the_boost():
    catalog = Catalog.generate(SHORT)
    boost = np.arange(8.0)
    obs = np.random.default_rng(2).random((5, 5))
    plain = SoftmaxPolicy(catalog, temperature=0.5)
    boosted = ItemBoostPolicy(catalog, temperature=0.5, item_boost=boost)
    np.testing.assert_allclose(boosted.scores(obs) - plain.scores(obs), np.tile(2.0 * boost, (5, 1)))


def test_logging_forms_are_what_their_names_say():
    catalog = Catalog.generate(SHORT)
    policies = {f.name: logging_policy(f, catalog) for f in FORMS}
    assert type(policies["right form (control)"]) is SoftmaxPolicy
    assert [policies[f"{e}% uniform"].epsilon for e in (10, 30, 50)] == [0.1, 0.3, 0.5]
    assert policies["sponsored boost left out of the fit"].sponsored_weight == 1.0
    assert np.ptp(policies["hidden item boost"].item_boost) > 0


def test_adjusted_z_takes_out_the_part_linear_in_the_scores():
    rng = np.random.default_rng(3)
    scores = rng.standard_normal((500, 2))
    scores -= scores.mean(axis=0)  # As at a maximum likelihood fit.
    rest = rng.standard_normal(500) + 0.1
    rest -= scores @ np.linalg.lstsq(scores, rest - rest.mean(), rcond=None)[0]
    sums = rest + scores @ np.array([5.0, -3.0])
    assert adjusted_z(sums, scores) == pytest.approx(z_statistic(rest))
    assert abs(z_statistic(sums)) < abs(adjusted_z(sums, scores))


def test_dr_matches_dr_with_model_exactly():
    catalog = Catalog.generate(SHORT)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 400, np.random.default_rng(4))
    target = SoftmaxPolicy(catalog, history_weight=3.0)
    ratios = importance_ratios(data, target)
    sources = {"a": ratios, "b": ratios**2}
    ours = dr_estimates(data, target, sources, SHORT.examine_decay, 7)
    for name, r in sources.items():
        rng = np.random.default_rng(7)
        a, b = np.array_split(rng.permutation(data.n), 2)
        scores = []
        for held_out, fit_on in ((a, b), (b, a)):
            model = FittedQ(target, SHORT.examine_decay).fit(data.subset(fit_on), data.rewards[fit_on], rng)
            scores.append(dr_with_model(data.subset(held_out), data.rewards[held_out], r[held_out], model, rng))
        assert ours[name] == pytest.approx(np.concatenate(scores).mean(), rel=1e-12)


def test_report_runs_and_does_not_depend_on_workers():
    args = dict(sizes=[60], repeats=2, truth_runs=500, seed=0, forms=FORMS[::3])
    report = run(workers=1, **args)
    assert "| adjusted, 6 probes |" in report and "| DR | much greedier |" in report
    assert report == run(workers=2, **args)
