"""Checks on the user-model comparison in issue #70."""

import numpy as np
import pytest

from recarena.data import collect, true_value
from recarena.policies import SoftmaxPolicy
from recarena.simulator import Catalog, SimConfig
from recarena.slate_estimators import estimate_job, run, truth_job
from recarena.user_models import CascadeUsers, ChoiceUsers


def test_both_jobs_use_the_requested_user_model():
    config = SimConfig(slate_size=2, horizon=3, user_model=ChoiceUsers())
    catalog = Catalog.generate(config)
    policy = SoftmaxPolicy(catalog, "same as logging")
    n, seed = 100, 42
    _, truth = truth_job((2, 3, policy.name, n, seed), user_model=config.user_model)
    assert truth == true_value(config, catalog, policy, n, np.random.default_rng(seed))

    _, estimates = estimate_job((2, 3, n, seed), user_model=config.user_model, reward_only=True)
    logged = collect(config, catalog, policy, n, np.random.default_rng(seed))
    for value in estimates[policy.name]["reward"].values():
        assert value == pytest.approx(logged.rewards.sum(axis=1).mean())


def test_choice_report_describes_the_changed_assumption():
    report = run([2], [1], [50], 2, 500, 42, 1, user_model=ChoiceUsers())
    assert "ChoiceUsers" in report
    assert "unbiased here" not in report
    assert "## Cost bias" in report


def test_choice_clicks_depend_on_the_item_below():
    from recarena.choice_bias import slot_rewards

    # First slot has odds 1. An alternative with odds 1 or 3 changes the denominator.
    click = np.array([[0.5, 0.5], [0.5, 0.75]])
    quality = np.array([[1.0, 0.5], [1.0, 0.5]])
    choice = slot_rewards(ChoiceUsers(), click, quality, 1.0)
    np.testing.assert_allclose(choice, [[1 / 3, 1 / 6], [1 / 5, 3 / 10]])
    cascade = slot_rewards(CascadeUsers(), click, quality, 1.0)
    np.testing.assert_allclose(cascade, [[0.5, 0.125], [0.5, 0.1875]])


def test_enumeration_has_zero_error_when_the_prefix_is_enough():
    from recarena.choice_bias import one_step

    for _, bias in one_step(CascadeUsers(), 3, users=7, seed=42).values():
        np.testing.assert_allclose(bias, 0.0, atol=1e-14)
    for _, bias in one_step(ChoiceUsers(), 1, users=7, seed=42).values():
        np.testing.assert_allclose(bias, 0.0, atol=1e-14)
    rows = one_step(ChoiceUsers(), 3, users=7, seed=42)
    np.testing.assert_allclose(rows["same as logging"][1], 0.0, atol=1e-14)
    assert np.any(np.abs(rows["much greedier"][1]) > 1e-6)


def test_enumeration_matches_simulated_choice_reward():
    from recarena.benchmark import target_policies
    from recarena.choice_bias import one_step, se

    config = SimConfig(n_items=8, slate_size=2, horizon=1, user_model=ChoiceUsers())
    catalog = Catalog.generate(config)
    policy = next(p for p in target_policies(catalog) if p.name == "much greedier")
    reference = true_value(config, catalog, policy, 30_000, np.random.default_rng(101))
    value, _ = one_step(config.user_model, 2, users=500, seed=42)[policy.name]
    assert abs(value.mean() - reference.reward) < 5 * np.hypot(se(value), reference.reward_stderr)


def test_rmse_difference_accounts_for_pairing_and_shared_truth():
    from recarena.choice_bias import paired_rmse

    x = np.array([1.0, 2.0, 3.0])
    assert paired_rmse(x, x, truth_se=0.4) == pytest.approx((0.0, 0.0))
    # Equal squared errors, opposite slopes with respect to the reference.
    assert paired_rmse(np.ones(3), -np.ones(3), truth_se=0.4) == pytest.approx((0.0, 0.8))
