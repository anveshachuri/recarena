import itertools
from dataclasses import replace

import numpy as np
import pytest

from recarena import Catalog, SimConfig, SoftmaxPolicy, collect
from recarena.data import with_slot_log_prob
from recarena.estimators import estimate_all_detailed
from recarena.independent_ips_bias import (
    BiasRow,
    batch_stats,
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
    assert row.rmse(1600)[0] == pytest.approx(row.rmse(1600)[1])
    # With the bias 2 standard errors either way: 16 / 0.12**2 and 16 / 0.08**2.
    assert row.crossover() == ("at", pytest.approx(1111.1, abs=0.1), pytest.approx(2500))
    unresolved = BiasRow("t", 1.0, 0.0, 1.0, 0.01, 0.01, 0.0, 0.0, independent_sd=3.0, cascade_sd=5.0)
    assert unresolved.crossover() == ("above", pytest.approx(16 / 0.03**2), np.inf)
    # The error of the variances counts too: z = 0.1 / 4 = 0.025, and 1 / (0.025 + 2 * 0.005)**2 = 816.
    assert replace(row, z_se=0.005).crossover() == ("at", pytest.approx(816.3, abs=0.1), pytest.approx(4444.4, abs=0.1))
    assert replace(row, z_se=0.0125).crossover()[0] == "above"
    assert replace(row, sd_gap_se=1.0).crossover() == ("unclear", 0.0, np.inf)
    assert replace(row, sd_gap_se=0.9).crossover()[0] == "at"
    assert replace(row, cascade_sd=2.0).crossover()[0] == "never"
    report = render({2: [row, unresolved]}, 100, 10, 1, 1.0, "cmd")
    assert "| t | 1.0000 ± 0.0000 | +10.00% ± 1.00 |" in report
    # Rounded outward to two digits.
    assert "| 1,100 to 2,500 |" in report and "| over 17,000 |" in report
    assert "10 sessions) |" not in report
    assert "(12% from 10 sessions) |" in render({2: [replace(row, top_share=0.12)]}, 100, 10, 1, 1.0, "cmd")


def exact_crossover(catalog, behavior, target):
    truth, independent, second_i, second_c = enumerate_slates(SMALL, catalog, behavior, target)
    return ((second_c - truth**2) - (second_i - independent**2)) / (independent - truth) ** 2


def test_crossover_range_contains_the_enumerated_one():
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, quality_weight=-3.0)
    (row,) = bias_rows(SMALL, catalog, behavior, [target], 40_000, 20, np.random.default_rng(64))
    kind, low, high = row.crossover()
    assert kind == "at"
    assert low < exact_crossover(catalog, behavior, target) < high < 1.5 * low


@pytest.mark.parametrize("target", [{"quality_weight": -3.0}, {"temperature": 0.1}])
def test_jackknife_errors_match_the_spread_across_runs(target):
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, **target)
    rng = np.random.default_rng(65)
    rows = [bias_rows(SMALL, catalog, behavior, [target], 4_000, 20, rng)[0] for _ in range(150)]
    for name in ("independent_sd", "cascade_sd"):
        spread = np.std([getattr(r, name) for r in rows], ddof=1)
        # A standard deviation from 150 runs is itself known to about 6%.
        assert np.mean([getattr(r, name + "_se") for r in rows]) == pytest.approx(spread, rel=0.24)
    # Two standard errors either way should contain it in about 95% of runs; 88% is 4 standard errors below.
    exact = exact_crossover(catalog, behavior, target)
    assert np.mean([low <= exact <= high for _, low, high in (r.crossover() for r in rows)]) > 0.88


def test_top_share_counts_the_largest_sessions_of_all_batches():
    """Ten in all, not ten for each batch."""
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, quality_weight=-3.0)
    (row,) = bias_rows(SMALL, catalog, behavior, [target], 4_000, 4, np.random.default_rng(66))
    rng = np.random.default_rng(66)
    stats = np.stack([batch_stats(SMALL, catalog, behavior, [target], 1_000, rng)[0] for _ in range(4)])
    largest = sorted(stats[:, 5:].ravel())[-10:]
    assert row.top_share == pytest.approx(sum(largest) / (1_000 * stats[:, 4].sum()))
    assert 0 < row.top_share < 0.1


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
