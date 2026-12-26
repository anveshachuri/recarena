import itertools

import numpy as np
import pytest

from recarena import Catalog, SimConfig, SoftmaxPolicy, collect
from recarena.data import with_slot_log_prob
from recarena.estimators import estimate_all_detailed
from recarena.independent_ips_bias import (
    BiasRow,
    bias_rows,
    expected_slot_rewards,
    render,
    run,
    slot_marginals,
    temperature_note,
    temperature_targets,
    top_mass,
)

# Four items and one fixed user, so every slate can be enumerated by hand.
SMALL = SimConfig(n_items=4, n_topics=2, slate_size=2, horizon=1, catalog_seed=3, fixed_interest=(0.7, 0.3))


def enumerate_slates(config, catalog, behavior, target):
    """Exact truth, independent IPS value, its second moment, and CascadePDIS's second moment.

    Shares no code with the module: probabilities from ``log_prob`` over every slate, slot
    chances by summing them, and slot rewards from a plain loop.
    """
    obs = np.zeros((1, config.n_topics + 2))
    interest = np.asarray(config.fixed_interest)
    click = 1.0 / (1.0 + np.exp(-(config.click_slope * catalog.topics @ interest + config.click_offset)))
    slates = list(itertools.permutations(range(config.n_items), config.slate_size))
    mu = {s: np.exp(behavior.log_prob(obs, np.array([s])))[0] for s in slates}
    pi = {s: np.exp(target.log_prob(obs, np.array([s])))[0] for s in slates}

    def marginal(p, j, i):
        return sum(p[s] for s in slates if s[j] == i)

    def prefix(p, s, j):
        return sum(p[t] for t in slates if t[: j + 1] == s[: j + 1])

    truth = independent = second_i = second_c = 0.0
    for s in slates:
        no_click_yet = 1.0
        for j, item in enumerate(s):
            chance = config.examine_decay**j * click[item]
            reward = no_click_yet * chance * catalog.quality[item]
            no_click_yet *= 1.0 - chance
            w_i = marginal(pi, j, item) / marginal(mu, j, item)
            w_c = prefix(pi, s, j) / prefix(mu, s, j)
            truth += pi[s] * reward
            independent += mu[s] * w_i * reward
            second_i += mu[s] * w_i**2 * catalog.quality[item] * reward
            second_c += mu[s] * w_c**2 * catalog.quality[item] * reward
    return truth, independent, second_i, second_c


def test_slot_marginals_match_brute_force():
    catalog = Catalog.generate(SMALL)
    obs = np.zeros((1, SMALL.n_topics + 2))
    for policy in [SoftmaxPolicy(catalog), SoftmaxPolicy(catalog, quality_weight=-3.0, sponsored_weight=1.0)]:
        brute = np.zeros((SMALL.slate_size, SMALL.n_items))
        for s in itertools.permutations(range(SMALL.n_items), SMALL.slate_size):
            p = np.exp(policy.log_prob(obs, np.array([s])))[0]
            for j, item in enumerate(s):
                brute[j, item] += p
        assert slot_marginals(policy, SMALL) == pytest.approx(brute, abs=1e-10)


def test_expected_slot_rewards_by_hand():
    """Looks 1, 0.5, 0.25; hits 0.5, 0.2, 0.25; no click before 1, 0.5, 0.4; times quality 1, 2, 3."""
    out = expected_slot_rewards(np.array([[0.5, 0.4, 1.0]]), np.array([[1.0, 2.0, 3.0]]), 0.5)
    assert out == pytest.approx(np.array([[0.5, 0.2, 0.3]]))


def test_bias_rows_match_enumeration():
    """A target that prefers low quality items, where #37's test found a clear bias."""
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, "low quality", quality_weight=-3.0)
    truth, independent, second_i, second_c = enumerate_slates(SMALL, catalog, behavior, target)
    (row,) = bias_rows(SMALL, catalog, behavior, [target], 40_000, 10, np.random.default_rng(60))
    assert abs(row.truth - truth) <= 4 * row.truth_se
    assert abs(row.bias - (independent - truth)) <= 4 * row.bias_se
    assert abs(row.cascade_gap) <= 4 * row.cascade_gap_se
    assert abs(independent - truth) > 6 * row.bias_se  # The bias is real here, and resolved.
    # Second moments are means of bounded terms over 40,000 slates, so they are known to well under 1%.
    assert row.independent_sd == pytest.approx(np.sqrt(second_i - independent**2), rel=0.03)
    assert row.cascade_sd == pytest.approx(np.sqrt(second_c - truth**2), rel=0.03)


def test_enumerated_value_is_what_the_estimator_averages():
    """Ties the formula to the IndependentIPS code itself, on simulated logs."""
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, quality_weight=-3.0)
    _, independent, _, _ = enumerate_slates(SMALL, catalog, behavior, target)
    data = collect(SMALL, catalog, behavior, 200_000, np.random.default_rng(61))
    data = with_slot_log_prob(data, behavior, data.slot_rewards != 0)
    estimate = estimate_all_detailed(
        data, data.rewards, target, SMALL.examine_decay, np.random.default_rng(0), estimators=["IndependentIPS"]
    )["IndependentIPS"]
    assert abs(estimate.value - independent) <= 4 * estimate.standard_error()


def test_same_target_has_no_bias():
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    (row,) = bias_rows(SMALL, catalog, behavior, [SoftmaxPolicy(catalog, "same")], 20_000, 10, np.random.default_rng(62))
    assert abs(row.bias) <= 4 * row.bias_se
    # The same per-session terms, centered on two estimates of the same mean.
    assert row.independent_sd == pytest.approx(row.cascade_sd, rel=0.01)
    assert row.crossover()[0] != "at"  # No resolved crossover when there is no bias.


def test_crossover_by_hand():
    row = BiasRow("t", 1.0, 0.0, 1.1, 0.1, 0.01, 0.0, 0.0, independent_sd=3.0, cascade_sd=5.0)
    # Variance saved 25 - 9 = 16, bias squared 0.01: behind above 1,600 sessions.
    assert row.crossover() == ("at", pytest.approx(1600))
    assert row.rmse(1600)[0] == pytest.approx(row.rmse(1600)[1])
    unresolved = BiasRow("t", 1.0, 0.0, 1.0, 0.01, 0.01, 0.0, 0.0, independent_sd=3.0, cascade_sd=5.0)
    assert unresolved.crossover() == ("above", pytest.approx(16 / 0.03**2))
    report = render({2: [row, unresolved]}, 100, 10, 1, 1.0, "cmd")
    assert "| t | 1.0000 ± 0.0000 | +10.00% ± 1.00 |" in report
    assert "| 1,600 |" in report and "| over 17,778 |" in report


def test_bias_of_a_near_greedy_target_matches_enumeration():
    """The slot probabilities used to refuse this target (issue #57)."""
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    (target,) = temperature_targets(catalog, [0.1])
    assert top_mass(target, SMALL) > 0.6
    truth, independent, second_i, second_c = enumerate_slates(SMALL, catalog, behavior, target)
    (row,) = bias_rows(SMALL, catalog, behavior, [target], 40_000, 10, np.random.default_rng(63))
    assert abs(row.truth - truth) <= 4 * row.truth_se
    assert abs(row.bias - (independent - truth)) <= 4 * row.bias_se
    assert row.independent_sd == pytest.approx(np.sqrt(second_i - independent**2), rel=0.03)
    assert row.cascade_sd == pytest.approx(np.sqrt(second_c - truth**2), rel=0.03)


def test_run_with_temperatures_scores_only_those_targets():
    results = run([2], 20_000, 2, 1, [0.25, 0.05])
    assert [r.target for r in results[2]] == ["temperature 0.25", "temperature 0.05"]
    note = temperature_note([2], [0.25, 0.05])
    assert "temperatures 0.25, 0.05" in note
    assert note in render(results, 20_000, 2, 1, 1.0, "cmd", (note,))
