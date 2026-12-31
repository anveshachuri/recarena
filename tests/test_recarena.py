import itertools

import gymnasium as gym
import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

from recarena import BatchSimulator, Catalog, LoggedData, SimConfig, SlateRecEnv, SoftmaxPolicy, UniformMixturePolicy, collect, true_value
from recarena.estimators import (
    FittedQ,
    direct_and_dr,
    dr_with_model,
    importance_ratios,
    ips,
    pdis,
    snips,
    snpdis,
)

SMALL = SimConfig(n_items=4, n_topics=2, slate_size=2, horizon=1, catalog_seed=3, fixed_interest=(0.7, 0.3))
SHORT = SimConfig(n_items=8, n_topics=3, slate_size=2, horizon=3, catalog_seed=5)


def exact_one_step_value(config, catalog, policy):
    """Enumerates every slate by hand, sharing no code path with the simulator's step."""
    obs = np.zeros((1, config.n_topics + 2))
    interest = np.asarray(config.fixed_interest)
    click = 1.0 / (1.0 + np.exp(-(config.click_slope * catalog.topics @ interest + config.click_offset)))
    total = 0.0
    for slate in itertools.permutations(range(config.n_items), config.slate_size):
        p = np.exp(policy.log_prob(obs, np.array([slate])))[0]
        no_click_yet, value = 1.0, 0.0
        for slot, item in enumerate(slate):
            chance = config.examine_decay**slot * click[item]
            value += no_click_yet * chance * catalog.quality[item]
            no_click_yet *= 1.0 - chance
        total += p * value
    return total


def within(estimate, truth, stderr, sigmas=4.0):
    return abs(estimate - truth) <= sigmas * stderr


def test_env_passes_gymnasium_checks():
    check_env(SlateRecEnv(SHORT), skip_render_check=True)


def test_env_is_reproducible_and_ends_on_time():
    def rollout():
        env = SlateRecEnv(SHORT)
        env.reset(seed=9)
        env.action_space.seed(9)
        out = []
        for _ in range(SHORT.horizon):
            _, r, terminated, truncated, info = env.step(env.action_space.sample())
            out.append((r, info["cost"]))
            if terminated or truncated:
                break
        return out, terminated or truncated

    a, ended = rollout()
    assert a == rollout()[0]
    assert ended


def test_env_rejects_step_before_reset():
    with pytest.raises(RuntimeError):
        SlateRecEnv(SHORT).step(np.zeros(2, dtype=int))


def test_slate_probabilities_sum_to_one():
    config = SimConfig(n_items=5, n_topics=2, slate_size=3)
    catalog = Catalog.generate(config)
    policy = SoftmaxPolicy(catalog, history_weight=2.0, sponsored_weight=0.5, temperature=0.7)
    obs = np.tile(np.array([0.2, 0.1, 0.0, 0.5]), (60, 1))
    slates = np.array(list(itertools.permutations(range(5), 3)))
    assert np.exp(policy.log_prob(obs, slates)).sum() == pytest.approx(1.0)


def test_sampling_matches_stated_probabilities():
    config = SimConfig(n_items=4, n_topics=2, slate_size=2)
    catalog = Catalog.generate(config)
    policy = SoftmaxPolicy(catalog, sponsored_weight=1.0, temperature=0.5)
    n = 200_000
    obs = np.zeros((n, 4))
    slates = policy.sample(obs, 2, np.random.default_rng(1))
    for slate in itertools.permutations(range(4), 2):
        expected = np.exp(policy.log_prob(obs[:1], np.array([slate])))[0]
        seen = np.mean(np.all(slates == slate, axis=1))
        assert seen == pytest.approx(expected, abs=4 * np.sqrt(expected * (1 - expected) / n))


def test_uniform_mixture_probabilities_match_hand_calculation_and_sum_to_one():
    config = SimConfig(n_items=5, n_topics=2, slate_size=3)
    catalog = Catalog.generate(config)
    base = SoftmaxPolicy(catalog, history_weight=2.0, sponsored_weight=0.5, temperature=0.7)
    policy = UniformMixturePolicy(base, epsilon=0.25)
    obs = np.tile(np.array([0.2, 0.1, 0.0, 0.5]), (60, 1))
    slates = np.array(list(itertools.permutations(range(5), 3)))
    expected = 0.75 * np.exp(base.log_prob(obs, slates)) + 0.25 / (5 * 4 * 3)
    assert np.exp(policy.log_prob(obs, slates)) == pytest.approx(expected)
    assert np.exp(policy.log_prob(obs, slates)).sum() == pytest.approx(1.0)


def test_uniform_mixture_endpoints_are_the_base_and_uniform_policies():
    config = SimConfig(n_items=5, n_topics=2, slate_size=3)
    catalog = Catalog.generate(config)
    base = SoftmaxPolicy(catalog, sponsored_weight=1.0)
    obs = np.zeros((60, 4))
    slates = np.array(list(itertools.permutations(range(5), 3)))
    assert UniformMixturePolicy(base, 0.0).log_prob(obs, slates) == pytest.approx(base.log_prob(obs, slates))
    assert UniformMixturePolicy(base, 1.0).log_prob(obs, slates) == pytest.approx(np.full(60, -np.log(60.0)))


def test_uniform_mixture_sampling_matches_stated_probabilities():
    config = SimConfig(n_items=4, n_topics=2, slate_size=2)
    catalog = Catalog.generate(config)
    policy = UniformMixturePolicy(SoftmaxPolicy(catalog, sponsored_weight=1.0, temperature=0.5), epsilon=0.3)
    n = 200_000
    obs = np.zeros((n, 4))
    slates = policy.sample(obs, 2, np.random.default_rng(1))
    for slate in itertools.permutations(range(4), 2):
        expected = np.exp(policy.log_prob(obs[:1], np.array([slate])))[0]
        seen = np.mean(np.all(slates == slate, axis=1))
        assert seen == pytest.approx(expected, abs=4 * np.sqrt(expected * (1 - expected) / n))


@pytest.mark.parametrize("epsilon", [-0.1, 1.5])
def test_uniform_mixture_rejects_epsilon_outside_zero_to_one(epsilon):
    catalog = Catalog.generate(SMALL)
    with pytest.raises(ValueError, match="epsilon"):
        UniformMixturePolicy(SoftmaxPolicy(catalog), epsilon)


def test_pdis_is_unbiased_with_a_uniform_mixture_logging_policy():
    catalog = Catalog.generate(SHORT)
    behavior = UniformMixturePolicy(SoftmaxPolicy(catalog), epsilon=0.2)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    truth = true_value(SHORT, catalog, target, 400_000, np.random.default_rng(9))
    data = collect(SHORT, catalog, behavior, 400_000, np.random.default_rng(13))
    ratios = importance_ratios(data, target)
    scores = np.sum(np.cumprod(ratios, axis=1) * data.rewards, axis=1)
    stderr = np.hypot(scores.std() / np.sqrt(data.n), truth.reward_stderr)
    assert within(pdis(data, data.rewards, ratios), truth.reward, 2 * stderr)


def test_low_temperature_stays_numerically_stable():
    config = SimConfig()
    catalog = Catalog.generate(config)
    policy = SoftmaxPolicy(catalog, temperature=0.001)
    obs = np.zeros((5, config.n_topics + 2))
    slates = policy.sample(obs, config.slate_size, np.random.default_rng(0))
    assert np.all(np.isfinite(policy.log_prob(obs, slates)))


def test_simconfig_rejects_slate_larger_than_catalog():
    with pytest.raises(ValueError, match="slate_size"):
        SimConfig(n_items=4, slate_size=6)


def test_simconfig_rejects_non_positive_horizon():
    with pytest.raises(ValueError, match="horizon"):
        SimConfig(horizon=0)


def test_simconfig_rejects_fixed_interest_wrong_length():
    with pytest.raises(ValueError, match="fixed_interest"):
        SimConfig(n_topics=5, fixed_interest=(1.0,))


def test_softmax_rejects_non_positive_temperature():
    catalog = Catalog.generate(SimConfig())
    with pytest.raises(ValueError, match="temperature"):
        SoftmaxPolicy(catalog, temperature=0.0)
    with pytest.raises(ValueError, match="temperature"):
        SoftmaxPolicy(catalog, temperature=-1.0)


def test_true_value_matches_hand_calculation():
    catalog = Catalog.generate(SMALL)
    policy = SoftmaxPolicy(catalog, quality_weight=2.0)
    truth = true_value(SMALL, catalog, policy, 400_000, np.random.default_rng(2))
    assert within(truth.reward, exact_one_step_value(SMALL, catalog, policy), truth.reward_stderr)


def test_repeated_item_in_a_slate_counts_once():
    catalog = Catalog.generate(SMALL)
    n = 300_000
    def mean_reward(slate):
        sim = BatchSimulator(SMALL, catalog, n, np.random.default_rng(4))
        sim.reset()
        rewards, _, _ = sim.step(np.tile(slate, (n, 1)))
        return rewards.mean(), rewards.std() / np.sqrt(n)
    # Repeating item 0 in slot two must give the same value as showing it once.
    single = SimConfig(**{**SMALL.__dict__, "slate_size": 1})
    sim = BatchSimulator(single, catalog, n, np.random.default_rng(5))
    sim.reset()
    alone = sim.step(np.zeros((n, 1), dtype=int))[0]
    repeated, stderr = mean_reward(np.array([0, 0]))
    assert abs(repeated - alone.mean()) <= 4 * np.hypot(stderr, alone.std() / np.sqrt(n))


def test_gym_env_and_batch_simulator_agree():
    catalog = Catalog.generate(SHORT)
    action = np.array([0, 1])
    env = SlateRecEnv(SHORT)
    total, n = [], 6000
    for episode in range(n):
        env.reset(seed=episode)
        ret, done = 0.0, False
        while not done:
            _, r, terminated, truncated, _ = env.step(action)
            ret += r
            done = terminated or truncated
        total.append(ret)
    sim = BatchSimulator(SHORT, catalog, 200_000, np.random.default_rng(6))
    sim.reset()
    batch = np.zeros(200_000)
    alive = np.ones(200_000, dtype=bool)
    for _ in range(SHORT.horizon):
        rewards, _, next_alive = sim.step(np.tile(action, (200_000, 1)))
        batch += rewards * alive
        alive = next_alive
    stderr = np.hypot(np.std(total) / np.sqrt(n), batch.std() / np.sqrt(200_000))
    assert abs(np.mean(total) - batch.mean()) <= 4 * stderr


def test_showing_a_topic_tires_users_of_it():
    config = SimConfig(n_items=4, n_topics=2, slate_size=1, horizon=10, catalog_seed=3, fixed_interest=(0.7, 0.3))
    catalog = Catalog.generate(config)
    n = 50_000
    sim = BatchSimulator(config, catalog, n, np.random.default_rng(16))
    sim.reset()
    item = np.zeros(n, dtype=int)
    before = sim.click_probability(item).mean()
    for _ in range(5):
        sim.step(np.zeros((n, 1), dtype=int))
    assert np.all(sim.fatigue >= 0)
    assert sim.fatigue[:, np.argmax(catalog.topics[0])].mean() > 0
    fresh = BatchSimulator(config, catalog, n, np.random.default_rng(17))
    fresh.reset()
    fresh.interest = sim.interest.copy()
    assert sim.click_probability(item).mean() < fresh.click_probability(item).mean()
    assert before > 0


def test_clicks_pull_interest_toward_the_clicked_topic_and_update_history():
    config = SimConfig(n_items=4, n_topics=2, slate_size=1, horizon=10, catalog_seed=3, fixed_interest=(0.5, 0.5))
    catalog = Catalog.generate(config)
    n = 50_000
    sim = BatchSimulator(config, catalog, n, np.random.default_rng(18))
    obs = sim.reset()
    assert np.all(obs == 0)
    rewards, _, _ = sim.step(np.zeros((n, 1), dtype=int))
    clicked = rewards > 0
    assert clicked.any() and (~clicked).any()
    expected = 0.9 * 0.5 + 0.1 * catalog.topics[0]
    assert np.allclose(sim.interest[clicked], expected)
    assert np.allclose(sim.interest[~clicked], 0.5)
    assert np.allclose(sim.history[clicked], 0.2 * catalog.topics[0])
    assert np.all(sim.history[~clicked] == 0)
    assert np.all(sim.misses[clicked] == 0) and np.all(sim.misses[~clicked] == 1)


def test_users_only_leave_after_a_miss_and_more_after_several():
    config = SimConfig(n_items=4, n_topics=2, slate_size=1, horizon=10, catalog_seed=3)
    catalog = Catalog.generate(config)
    n = 100_000
    sim = BatchSimulator(config, catalog, n, np.random.default_rng(19))
    sim.reset()
    rewards, _, alive = sim.step(np.zeros((n, 1), dtype=int))
    assert np.all(alive[rewards > 0])
    missed = rewards == 0
    first_rate = 1 - alive[missed].mean()
    assert first_rate == pytest.approx(config.leave_base + config.leave_per_miss, abs=0.005)
    # A departed user stays gone and earns nothing more.
    gone = ~alive
    rewards, costs, alive = sim.step(np.zeros((n, 1), dtype=int))
    assert np.all(~alive[gone]) and np.all(costs[gone] == 0) and np.all(rewards[gone] == 0)


def test_later_slots_are_seen_less_and_first_click_stops_the_user():
    catalog = Catalog.generate(SMALL)
    n = 300_000
    # Every user shares the fixed interest, so one probe user per item gives
    # each item's click chance if looked at.
    probe = BatchSimulator(SMALL, catalog, SMALL.n_items, np.random.default_rng(20))
    probe.reset()
    click = probe.click_probability(np.arange(SMALL.n_items))
    target, blocker = int(np.argmax(click)), int(np.argmin(click))

    # The same target in slot one, then in slot two behind the blocker.
    rates = []
    for seed, slate in [(21, [target, blocker]), (22, [blocker, target])]:
        sim = BatchSimulator(SMALL, catalog, n, np.random.default_rng(seed))
        sim.reset()
        rewards, _, _ = sim.step(np.tile(slate, (n, 1)))
        rates.append(np.mean(sim.last_slot_rewards[:, slate.index(target)] > 0))
        # At most one click, so each reward is one item's quality or zero.
        allowed = np.array([0.0, catalog.quality[target], catalog.quality[blocker]])
        assert np.all(np.min(np.abs(rewards[:, None] - allowed), axis=1) < 1e-12)

    # Slot one is always looked at. Slot two pays off only when the blocker
    # was not clicked and the user looks that far, with chance examine_decay.
    expected = [
        click[target],
        (1.0 - click[blocker]) * SMALL.examine_decay * click[target],
    ]
    for rate, want in zip(rates, expected):
        assert within(rate, want, np.sqrt(want * (1.0 - want) / n))


def test_cost_is_the_sponsored_share_and_repeats_count_once():
    catalog = Catalog.generate(SHORT)
    sponsored = np.flatnonzero(catalog.sponsored)
    plain = np.flatnonzero(~catalog.sponsored)
    assert len(sponsored) and len(plain)
    def cost(slate):
        sim = BatchSimulator(SHORT, catalog, 1, np.random.default_rng(22))
        sim.reset()
        return sim.step(np.array([slate]))[1][0]
    assert cost([sponsored[0], plain[0]]) == pytest.approx(0.5)
    assert cost([plain[0], plain[1]]) == 0.0
    assert cost([sponsored[0], sponsored[0]]) == pytest.approx(0.5)


def handmade_data():
    # Two sessions over three steps. The second ends after step one.
    return LoggedData(
        obs=np.zeros((2, 3, 5)),
        slates=np.zeros((2, 3, 2), dtype=int),
        rewards=np.array([[1.0, 2.0, 3.0], [4.0, 0.0, 0.0]]),
        costs=np.zeros((2, 3)),
        active=np.array([[True, True, True], [True, False, False]]),
        behavior_log_prob=np.zeros((2, 3)),
    ), np.array([[2.0, 0.5, 3.0], [0.5, 1.0, 1.0]])


def test_estimators_match_hand_calculations():
    data, ratios = handmade_data()
    r = data.rewards
    assert ips(data, r, ratios) == pytest.approx((3.0 * 6.0 + 0.5 * 4.0) / 2)
    assert snips(data, r, ratios) == pytest.approx((3.0 * 6.0 + 0.5 * 4.0) / 3.5)
    assert pdis(data, r, ratios) == pytest.approx(((2 * 1 + 1 * 2 + 3 * 3) + 0.5 * 4) / 2)
    step_one = (2 * 1 + 0.5 * 4) / 2.5
    step_two = (1 * 2 + 0.5 * 0) / 1.5
    step_three = (3 * 3 + 0.5 * 0) / 3.5
    assert snpdis(data, r, ratios) == pytest.approx(step_one + step_two + step_three)


def test_doubly_robust_matches_hand_calculation():
    data, ratios = handmade_data()

    class Constant:
        def action_value(self, t, obs, slates):
            return np.full(len(obs), 1.0)

        def state_value(self, t, obs, rng):
            return np.full(len(obs), 2.0)

    scores = dr_with_model(data, data.rewards, ratios, Constant(), np.random.default_rng(0))
    # Worked backward from the last step: dr = v + ratio * (reward + next - q).
    step3 = 2 + 3 * (3 + 0 - 1)
    step2 = 2 + 0.5 * (2 + step3 - 1)
    step1 = 2 + 2 * (1 + step2 - 1)
    assert scores[0] == pytest.approx(step1)
    assert scores[1] == pytest.approx(2 + 0.5 * (4 + 0 - 1))


def test_ratios_stay_one_after_a_session_ends():
    catalog = Catalog.generate(SHORT)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 2000, np.random.default_rng(23))
    ended = ~data.active
    assert ended.any()
    ratios = importance_ratios(data, SoftmaxPolicy(catalog, history_weight=3.0))
    assert np.all(ratios[ended] == 1.0)
    assert np.any(ratios[data.active] != 1.0)


def test_ratios_are_one_when_target_is_the_logging_policy():
    catalog = Catalog.generate(SHORT)
    policy = SoftmaxPolicy(catalog)
    data = collect(SHORT, catalog, policy, 500, np.random.default_rng(7))
    ratios = importance_ratios(data, policy)
    assert np.allclose(ratios, 1.0)
    on_policy = data.rewards.sum(axis=1).mean()
    for estimator in (ips, snips, pdis, snpdis):
        assert estimator(data, data.rewards, ratios) == pytest.approx(on_policy)


@pytest.mark.parametrize("name,estimator", [("ips", ips), ("pdis", pdis)])
def test_unbiased_estimators_recover_exact_one_step_value(name, estimator):
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, quality_weight=2.0)
    data = collect(SMALL, catalog, behavior, 400_000, np.random.default_rng(8))
    ratios = importance_ratios(data, target)
    scores = ratios.prod(axis=1) * data.rewards.sum(axis=1)
    stderr = scores.std() / np.sqrt(data.n)
    assert within(estimator(data, data.rewards, ratios), exact_one_step_value(SMALL, catalog, target), stderr)


@pytest.mark.parametrize("name,estimator", [("ips", ips), ("pdis", pdis)])
def test_unbiased_estimators_recover_multi_step_truth(name, estimator):
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    truth = true_value(SHORT, catalog, target, 400_000, np.random.default_rng(9))
    data = collect(SHORT, catalog, behavior, 400_000, np.random.default_rng(10))
    ratios = importance_ratios(data, target)
    scores = np.sum(np.cumprod(ratios, axis=1) * data.rewards, axis=1)
    stderr = np.hypot(scores.std() / np.sqrt(data.n), truth.reward_stderr)
    assert within(estimator(data, data.rewards, ratios), truth.reward, 2 * stderr)


class WrongModel:
    """A deliberately bad Q model. Doubly robust must stay unbiased despite it."""

    def action_value(self, t, obs, slates):
        return 5.0 + 3.0 * obs[:, 0] + 0.1 * slates[:, 0]

    def state_value(self, t, obs, rng):
        # Exact expectation over the first slot needs the policy, so sample it.
        repeated = np.repeat(obs, 64, axis=0)
        slates = self.policy.sample(repeated, self.size, rng)
        return self.action_value(t, repeated, slates).reshape(len(obs), 64).mean(axis=1)


def test_doubly_robust_is_unbiased_even_with_a_wrong_model():
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    truth = true_value(SHORT, catalog, target, 400_000, np.random.default_rng(11))
    rng = np.random.default_rng(12)
    data = collect(SHORT, catalog, behavior, 60_000, rng)
    model = WrongModel()
    model.policy, model.size = target, SHORT.slate_size
    scores = dr_with_model(data, data.rewards, importance_ratios(data, target), model, rng)
    stderr = np.hypot(scores.std() / np.sqrt(data.n), truth.reward_stderr)
    assert within(scores.mean(), truth.reward, stderr)


def test_fitted_model_makes_doubly_robust_steadier_than_pdis():
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    rng = np.random.default_rng(13)
    data = collect(SHORT, catalog, behavior, 20_000, rng)
    ratios = importance_ratios(data, target)
    train, test = data.subset(np.arange(10_000)), data.subset(np.arange(10_000, 20_000))
    model = FittedQ(target, SHORT.examine_decay).fit(train, train.rewards, rng)
    test_ratios = importance_ratios(test, target)
    dr = dr_with_model(test, test.rewards, test_ratios, model, rng)
    per_decision = np.sum(np.cumprod(test_ratios, axis=1) * test.rewards, axis=1)
    assert dr.std() < per_decision.std()
    direct, doubly = direct_and_dr(data, data.rewards, ratios, target, SHORT.examine_decay, rng)
    assert np.isfinite(direct) and np.isfinite(doubly)


def test_cost_estimate_uses_the_same_machinery():
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, sponsored_weight=1.0)
    truth = true_value(SHORT, catalog, target, 300_000, np.random.default_rng(14))
    data = collect(SHORT, catalog, behavior, 300_000, np.random.default_rng(15))
    ratios = importance_ratios(data, target)
    scores = np.sum(np.cumprod(ratios, axis=1) * data.costs, axis=1)
    assert within(scores.mean(), truth.cost, np.hypot(scores.std() / np.sqrt(data.n), truth.cost_stderr))


def test_new_settings_change_nothing_when_off():
    config = SimConfig()
    catalog = Catalog.generate(config)
    assert len(catalog.appeal) == config.n_items
    before = Catalog.generate(SimConfig(hidden_appeal=1.0, sponsored_annoyance=0.3))
    assert np.array_equal(catalog.topics, before.topics)
    assert np.array_equal(catalog.quality, before.quality)
    sim = BatchSimulator(config, catalog, 3, np.random.default_rng(0))
    sim.reset()
    items = np.arange(3)
    affinity = np.sum(sim.interest * catalog.topics[items], axis=1)
    expected = 1 / (1 + np.exp(-(config.click_slope * affinity + config.click_offset)))
    assert sim.click_probability(items) == pytest.approx(expected)


def test_hidden_appeal_moves_the_click_chance_by_the_stated_amount():
    config = SimConfig(hidden_appeal=1.0)
    catalog = Catalog.generate(config)
    sim = BatchSimulator(config, catalog, 4, np.random.default_rng(1))
    sim.reset()
    items = np.arange(4)
    affinity = np.sum(sim.interest * catalog.topics[items], axis=1)
    logit = config.click_slope * affinity + config.click_offset + catalog.appeal[items]
    assert sim.click_probability(items) == pytest.approx(1 / (1 + np.exp(-logit)))
    policy = SoftmaxPolicy(catalog)
    assert "appeal" not in policy.__dataclass_fields__


def test_sponsored_slates_make_users_leave_more():
    config = SimConfig(slate_size=1, sponsored_annoyance=0.3)
    catalog = Catalog.generate(config)
    item = np.flatnonzero(catalog.sponsored)[0]
    plain = np.flatnonzero(~catalog.sponsored)[0]
    n = 200_000

    def leave_rate(chosen):
        sim = BatchSimulator(config, catalog, n, np.random.default_rng(2))
        sim.reset()
        rewards, _, alive = sim.step(np.full((n, 1), chosen))
        return 1 - alive[rewards == 0].mean()

    base = config.leave_base + config.leave_per_miss
    assert leave_rate(plain) == pytest.approx(base, abs=0.005)
    assert leave_rate(item) == pytest.approx(base + 0.3, abs=0.005)


def test_uninformed_model_cannot_see_quality_or_sponsorship():
    from recarena.estimators import _features

    catalog = Catalog.generate(SHORT)
    policy = SoftmaxPolicy(catalog)
    obs = np.random.default_rng(3).random((10, SHORT.n_topics + 2))
    slates = np.tile([0, 1], (10, 1))
    other = Catalog(catalog.topics, 1 - catalog.quality, ~catalog.sponsored, catalog.appeal)
    a = _features(obs, slates, policy, SHORT.examine_decay, informed=False)
    b = _features(obs, slates, SoftmaxPolicy(other), SHORT.examine_decay, informed=False)
    assert np.array_equal(a, b)
    c = _features(obs, slates, policy, SHORT.examine_decay, informed=True)
    d = _features(obs, slates, SoftmaxPolicy(other), SHORT.examine_decay, informed=True)
    assert not np.array_equal(c, d)


def test_weighted_estimators_stay_unbiased_when_the_world_has_hidden_effects():
    config = SimConfig(
        n_items=8, n_topics=3, slate_size=2, horizon=3, catalog_seed=5, hidden_appeal=1.0, sponsored_annoyance=0.3
    )
    catalog = Catalog.generate(config)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    truth = true_value(config, catalog, target, 400_000, np.random.default_rng(24))
    data = collect(config, catalog, SoftmaxPolicy(catalog), 400_000, np.random.default_rng(25))
    ratios = importance_ratios(data, target)
    scores = np.sum(np.cumprod(ratios, axis=1) * data.rewards, axis=1)
    assert within(pdis(data, data.rewards, ratios), truth.reward, np.hypot(scores.std() / np.sqrt(data.n), truth.reward_stderr))


def test_doubly_robust_stays_unbiased_with_an_uninformed_model_and_hidden_effects():
    config = SimConfig(
        n_items=8, n_topics=3, slate_size=2, horizon=3, catalog_seed=5, hidden_appeal=1.0, sponsored_annoyance=0.3
    )
    catalog = Catalog.generate(config)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    truth = true_value(config, catalog, target, 400_000, np.random.default_rng(26))
    rng = np.random.default_rng(27)
    fit_data = collect(config, catalog, SoftmaxPolicy(catalog), 20_000, rng)
    test_data = collect(config, catalog, SoftmaxPolicy(catalog), 100_000, rng)
    model = FittedQ(target, config.examine_decay, informed=False).fit(fit_data, fit_data.rewards, rng)
    scores = dr_with_model(test_data, test_data.rewards, importance_ratios(test_data, target), model, rng)
    assert within(scores.mean(), truth.reward, np.hypot(scores.std() / np.sqrt(test_data.n), truth.reward_stderr))


def test_budget_decisions_count_correct_answers():
    from recarena.stress import budget_decisions_correct

    assert budget_decisions_correct(1.0, 1.0) == 2  # Accurate: fits +10%, misses -10%.
    assert budget_decisions_correct(1.05, 1.0) == 2
    assert budget_decisions_correct(0.85, 1.0) == 1  # Too low: wrongly fits the tight budget.
    assert budget_decisions_correct(1.15, 1.0) == 1  # Too high: wrongly misses the loose budget.


# ---------------------------------------------------------------------------
# Pluggable estimators (issue #6)
# ---------------------------------------------------------------------------

from recarena import Estimate, EstimationTask, available_estimators, estimate_all, estimate_all_detailed, register_estimator  # noqa: E402
from recarena.estimators import _REGISTRY, resolve_estimators, snips  # noqa: E402


def task_with_ratios(data, ratios, values=None):
    task = EstimationTask(data, data.rewards if values is None else values, None, 1.0, np.random.default_rng(0))
    task.ratios = ratios
    return task


def test_influence_values_match_hand_calculations():
    data, ratios = handmade_data()
    task = task_with_ratios(data, ratios)
    from recarena.estimators import _ips, _pdis, _snips, _snpdis

    ips_result = _ips(task)
    assert ips_result.value == pytest.approx(10.0)
    assert ips_result.influence == pytest.approx([8.0, -8.0])

    value = 20.0 / 3.5
    snips_result = _snips(task)
    assert snips_result.value == pytest.approx(value)
    assert snips_result.influence == pytest.approx([3.0 * (6.0 - value) / 1.75, 0.5 * (4.0 - value) / 1.75])

    pdis_result = _pdis(task)
    assert pdis_result.influence == pytest.approx([13.0 - 7.5, 2.0 - 7.5])

    weights = np.array([[2.0, 1.0, 3.0], [0.5, 0.5, 0.5]])
    step = [(2 * 1 + 0.5 * 4) / 2.5, (1 * 2) / 1.5, (3 * 3) / 3.5]
    expected = [
        sum(weights[i, t] * (data.rewards[i, t] - step[t]) / weights[:, t].mean() for t in range(3)) for i in range(2)
    ]
    snpdis_result = _snpdis(task)
    assert snpdis_result.value == pytest.approx(sum(step))
    assert snpdis_result.influence == pytest.approx(expected)
    for result in (ips_result, snips_result, pdis_result, snpdis_result):
        assert result.influence.sum() == pytest.approx(0.0, abs=1e-12)


def test_built_in_estimates_are_unchanged():
    """The pluggable path must give exactly the old numbers, using the random stream in the same order."""
    catalog = Catalog.generate(SHORT)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 3000, np.random.default_rng(30))
    new = estimate_all(data, data.rewards, target, SHORT.examine_decay, np.random.default_rng(31))
    rng = np.random.default_rng(31)
    ratios = importance_ratios(data, target)
    direct, doubly = direct_and_dr(data, data.rewards, ratios, target, SHORT.examine_decay, rng)
    old = {
        "IPS": ips(data, data.rewards, ratios),
        "SNIPS": snips(data, data.rewards, ratios),
        "PDIS": pdis(data, data.rewards, ratios),
        "SNPDIS": snpdis(data, data.rewards, ratios),
        "Direct": direct,
        "DR": doubly,
    }
    assert list(new) == list(old)
    for name in old:
        assert new[name] == old[name], name


@pytest.mark.parametrize("name", ["SNIPS", "SNPDIS"])
def test_delta_method_standard_error_matches_the_bootstrap(name):
    catalog = Catalog.generate(SHORT)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 5000, np.random.default_rng(32))
    rng = np.random.default_rng(33)
    result = estimate_all_detailed(data, data.rewards, target, SHORT.examine_decay, rng, estimators=[name])[name]
    ratios = importance_ratios(data, target)
    estimator = {"SNIPS": snips, "SNPDIS": snpdis}[name]
    boot = []
    for _ in range(400):
        index = rng.integers(0, data.n, data.n)
        boot.append(estimator(data.subset(index), data.rewards[index], ratios[index]))
    boot_se = np.std(boot, ddof=1)
    # A standard deviation from 400 draws has a relative standard error of about 1/sqrt(800), 3.5%.
    assert result.standard_error() == pytest.approx(boot_se, rel=4 / np.sqrt(800))


def clipped_ips(task):
    weights = np.minimum(task.ratios.prod(axis=1), 2.0)
    return Estimate(float(np.mean(weights * task.values.sum(axis=1))))


def test_custom_estimators_by_mapping_and_by_registration():
    catalog = Catalog.generate(SHORT)
    target = SoftmaxPolicy(catalog, history_weight=2.0)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 2000, np.random.default_rng(34))
    ratios = importance_ratios(data, target)
    expected = float(np.mean(np.minimum(ratios.prod(axis=1), 2.0) * data.rewards.sum(axis=1)))

    by_mapping = estimate_all(
        data, data.rewards, target, SHORT.examine_decay, np.random.default_rng(0), estimators={"Clipped": clipped_ips}
    )
    assert by_mapping == {"Clipped": pytest.approx(expected)}

    # A plain number is accepted as the value.
    plain = estimate_all(
        data, data.rewards, target, SHORT.examine_decay, np.random.default_rng(0), estimators={"Half": lambda t: 0.5}
    )
    assert plain == {"Half": 0.5}

    register_estimator("Clipped IPS", clipped_ips)
    try:
        assert "Clipped IPS" in available_estimators()
        both = estimate_all(
            data, data.rewards, target, SHORT.examine_decay, np.random.default_rng(0), estimators=["IPS", "Clipped IPS"]
        )
        assert list(both) == ["IPS", "Clipped IPS"]
        assert both["Clipped IPS"] == pytest.approx(expected)
        with pytest.raises(ValueError, match="already registered"):
            register_estimator("Clipped IPS", clipped_ips)
        register_estimator("Clipped IPS", clipped_ips, overwrite=True)
    finally:
        _REGISTRY.pop("Clipped IPS", None)

    with pytest.raises(ValueError, match="built-in"):
        register_estimator("IPS", clipped_ips, overwrite=True)
    with pytest.raises(ValueError, match="unknown estimators"):
        resolve_estimators(["IPS", "Nope"])
    with pytest.raises(TypeError):
        register_estimator("Bad", 3)
    with pytest.raises(TypeError):
        resolve_estimators({"Bad": 3})


def test_benchmark_runs_with_a_subset_of_estimators():
    from recarena.benchmark import run

    report = run([100], 1, 2000, 1.25, 1, 1, estimators=["IPS", "DR"])
    header = next(line for line in report.splitlines() if line.startswith("| Target policy | Sessions logged"))
    assert header == "| Target policy | Sessions logged | IPS | DR |"


def test_effective_sample_share_matches_hand_calculation():
    from recarena.exploration import effective_sample_share

    assert effective_sample_share(np.ones(10)) == pytest.approx(1.0)
    # (1 + 1 + 2)^2 / (1 + 1 + 4) / 3 = 16 / 18
    assert effective_sample_share(np.array([1.0, 1.0, 2.0])) == pytest.approx(16 / 18)


def test_exploration_experiment_runs_and_reports_every_logging_policy():
    from recarena.exploration import run

    report = run([100], 2, 2000, 1, 1)
    for name in ["temperature 0.5", "temperature 4", "default + 10% uniform", "default + 30% uniform"]:
        assert f"| {name} |" in report
    assert "## Does effective sample size track the error?" in report


# ---------------------------------------------------------------------------
# Slate-aware estimators (issue #13)
# ---------------------------------------------------------------------------

from recarena import with_slot_log_prob  # noqa: E402
from recarena.estimators import SLATE_AWARE_NAMES, _cascade_pdis, _sn_cascade_pdis, prefix_ratios  # noqa: E402


def test_prefix_probabilities_match_hand_calculation():
    catalog = Catalog.generate(SMALL)
    policy = SoftmaxPolicy(catalog, quality_weight=2.0)
    obs = np.zeros((1, SMALL.n_topics + 2))
    weights = np.exp(policy.scores(obs)[0])
    slate = np.array([[2, 0]])
    first = weights[2] / weights.sum()
    second = weights[0] / (weights.sum() - weights[2])
    assert np.exp(policy.prefix_log_prob(obs, slate)[0]) == pytest.approx([first, first * second])

    mixture = UniformMixturePolicy(policy, 0.25)
    expected = [0.75 * first + 0.25 / 4, 0.75 * first * second + 0.25 / (4 * 3)]
    assert np.exp(mixture.prefix_log_prob(obs, slate)[0]) == pytest.approx(expected)


@pytest.mark.parametrize("kind", ["softmax", "mixture"])
def test_whole_prefix_is_the_slate_probability_and_first_slots_sum_to_one(kind):
    config = SimConfig(n_items=6, n_topics=2, slate_size=3, horizon=1, catalog_seed=4)
    catalog = Catalog.generate(config)
    policy = SoftmaxPolicy(catalog, temperature=0.5)
    if kind == "mixture":
        policy = UniformMixturePolicy(policy, 0.3)
    obs = np.random.default_rng(0).random((5, config.n_topics + 2))
    slates = np.array(list(itertools.permutations(range(config.n_items), config.slate_size)))
    for row in obs:
        repeated = np.tile(row, (len(slates), 1))
        prefix = policy.prefix_log_prob(repeated, slates)
        assert prefix[:, -1] == pytest.approx(policy.log_prob(repeated, slates))
        firsts = dict(zip(slates[:, 0], np.exp(prefix[:, 0])))
        assert sum(firsts.values()) == pytest.approx(1.0)


def test_collect_logs_where_each_reward_and_cost_came_from():
    catalog = Catalog.generate(SHORT)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 3000, np.random.default_rng(40))
    assert np.allclose(data.slot_rewards.sum(axis=2), data.rewards)
    assert np.allclose(data.slot_costs.sum(axis=2), data.costs)
    assert np.allclose(data.behavior_prefix_log_prob[:, :, -1], data.behavior_log_prob)
    # At most one slot pays off per step, and its reward is the clicked item's quality.
    paid = data.slot_rewards > 0
    assert paid.sum(axis=2).max() == 1
    assert data.slot_rewards[paid] == pytest.approx(catalog.quality[data.slates[paid]])
    assert np.all(data.slot_costs[~data.active] == 0)
    first_ten = data.subset(np.arange(10))
    assert np.array_equal(first_ten.slot_costs, data.slot_costs[:10])


def test_recording_slots_draws_no_extra_random_numbers():
    """Replays the simulator by hand with the same seed. Any extra draw would change the logs."""
    catalog = Catalog.generate(SHORT)
    policy = SoftmaxPolicy(catalog)
    data = collect(SHORT, catalog, policy, 200, np.random.default_rng(41))
    rng = np.random.default_rng(41)
    sim = BatchSimulator(SHORT, catalog, 200, rng)
    obs = sim.reset()
    for t in range(SHORT.horizon):
        slates = policy.sample(obs, SHORT.slate_size, rng)
        rewards, costs, _ = sim.step(slates)
        assert np.array_equal(slates, data.slates[:, t])
        assert np.array_equal(rewards, data.rewards[:, t])
        assert np.array_equal(costs, data.costs[:, t])
        obs = sim.observe()


def handmade_slot_task():
    data, ratios = handmade_data()
    slot_rewards = np.zeros((2, 3, 2))
    slot_rewards[0, 0, 0], slot_rewards[0, 1, 1], slot_rewards[0, 2, 0] = 1.0, 2.0, 3.0
    slot_rewards[1, 0, 1] = 4.0
    task = EstimationTask(data, data.rewards, None, 1.0, np.random.default_rng(0), slot_values=slot_rewards)
    task.ratios = ratios
    # Ratios for the first slot only. The second slot's ratio is the whole slate's.
    first = np.array([[4.0, 1.0, 1.5], [0.25, 1.0, 1.0]])
    task.prefix_ratios = np.stack([first, ratios], axis=2)
    return task, slot_rewards


def test_cascade_estimators_match_hand_calculations():
    task, values = handmade_slot_task()
    # Session one: 1 * 4 * 1 (step 1, slot 1) + 2 * 0.5 * 2 (step 2, slot 2) + (2 * 0.5) * 1.5 * 3 (step 3, slot 1).
    # Session two: 1 * 0.5 * 4 (step 1, slot 2).
    result = _cascade_pdis(task)
    assert result.value == pytest.approx((10.5 + 2.0) / 2)
    assert result.influence == pytest.approx([4.25, -4.25])

    weights = np.array(
        [
            [[4.0, 2.0], [2.0, 1.0], [1.5, 3.0]],
            [[0.25, 0.5], [0.5, 0.5], [0.5, 0.5]],
        ]
    )
    cells = (weights * values).sum(axis=0) / weights.sum(axis=0)
    assert cells.sum() == pytest.approx(4 / 4.25 + 2 / 2.5 + 2 / 1.5 + 4.5 / 2)
    expected = (weights * (values - cells) / weights.mean(axis=0)).sum(axis=(1, 2))
    sn = _sn_cascade_pdis(task)
    assert sn.value == pytest.approx(cells.sum())
    assert sn.influence == pytest.approx(expected)


def test_cascade_pdis_is_pdis_when_every_value_sits_in_the_last_slot():
    from recarena.estimators import _pdis, _snpdis

    task, _ = handmade_slot_task()
    last_slot = np.zeros((2, 3, 2))
    last_slot[:, :, -1] = task.values
    task.slot_values = last_slot
    assert _cascade_pdis(task).value == pytest.approx(_pdis(task).value)
    assert _sn_cascade_pdis(task).value == pytest.approx(_snpdis(task).value)


def test_cascade_estimators_are_on_policy_means_when_target_is_logging():
    catalog = Catalog.generate(SHORT)
    policy = SoftmaxPolicy(catalog)
    data = with_slot_log_prob(collect(SHORT, catalog, policy, 500, np.random.default_rng(42)), policy)
    assert np.allclose(prefix_ratios(data, policy), 1.0)
    results = estimate_all(data, data.costs, policy, SHORT.examine_decay, np.random.default_rng(0), estimators=SLATE_AWARE_NAMES)
    for value in results.values():
        assert value == pytest.approx(data.costs.sum(axis=1).mean())


def test_cascade_pdis_recovers_exact_one_step_value_with_less_noise_than_pdis():
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, quality_weight=2.0)
    data = collect(SMALL, catalog, behavior, 400_000, np.random.default_rng(43))
    results = estimate_all_detailed(
        data, data.rewards, target, SMALL.examine_decay, np.random.default_rng(0), estimators=["PDIS", "CascadePDIS"]
    )
    cascade = results["CascadePDIS"]
    assert within(cascade.value, exact_one_step_value(SMALL, catalog, target), cascade.standard_error())
    assert cascade.standard_error() < results["PDIS"].standard_error()


@pytest.mark.parametrize("which", ["reward", "cost"])
def test_cascade_pdis_recovers_multi_step_truth(which):
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5, sponsored_weight=1.0)
    truth = true_value(SHORT, catalog, target, 400_000, np.random.default_rng(44))
    data = collect(SHORT, catalog, behavior, 400_000, np.random.default_rng(45))
    values = data.rewards if which == "reward" else data.costs
    estimate = estimate_all_detailed(
        data, values, target, SHORT.examine_decay, np.random.default_rng(0), estimators=["CascadePDIS"]
    )["CascadePDIS"]
    true = truth.reward if which == "reward" else truth.cost
    true_stderr = truth.reward_stderr if which == "reward" else truth.cost_stderr
    assert within(estimate.value, true, np.hypot(estimate.standard_error(), true_stderr))


def test_slate_aware_estimators_are_opt_in_and_protected():
    assert set(SLATE_AWARE_NAMES) <= set(available_estimators())
    assert not set(SLATE_AWARE_NAMES) & set(resolve_estimators(None))
    with pytest.raises(ValueError, match="can't be replaced"):
        register_estimator("CascadePDIS", lambda task: 0.0, overwrite=True)


def test_cascade_estimators_need_per_slot_values():
    catalog = Catalog.generate(SHORT)
    policy = SoftmaxPolicy(catalog)
    data = collect(SHORT, catalog, policy, 200, np.random.default_rng(46))
    other = data.rewards + data.costs
    rng = np.random.default_rng(0)
    with pytest.raises(ValueError, match="per-slot values"):
        estimate_all(data, other, policy, SHORT.examine_decay, rng, estimators=["CascadePDIS"])
    with pytest.raises(ValueError, match="sum over slots"):
        estimate_all(data, other, policy, SHORT.examine_decay, rng, estimators=["CascadePDIS"], slot_values=data.slot_rewards)
    # Matching per-slot values work for any combination of outcomes.
    combined = estimate_all(
        data, other, policy, SHORT.examine_decay, rng, estimators=["CascadePDIS"], slot_values=data.slot_rewards + data.slot_costs
    )
    assert combined["CascadePDIS"] == pytest.approx(other.sum(axis=1).mean())


def test_slate_estimator_experiment_runs_and_reports_every_world():
    from recarena.slate_estimators import run

    report = run([2, 3], [1, 2], [100], 2, 2000, 1, 1)
    for k, h in [(2, 1), (2, 2), (3, 1), (3, 2)]:
        assert f"### Slates of {k}, sessions up to {h} steps, 100 sessions logged" in report
    assert (
        "| Target policy | PDIS | SNPDIS | CascadePDIS | SNCascadePDIS | IndependentIPS | SNIndependentIPS "
        "| StepSNIndependentIPS |" in report
    )
    assert "## Cost bias" in report and "## True values (cost)" in report


def test_sn_cascade_delta_method_standard_error_matches_the_bootstrap():
    catalog = Catalog.generate(SHORT)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 5000, np.random.default_rng(47))
    rng = np.random.default_rng(48)
    full = EstimationTask(data, data.rewards, target, SHORT.examine_decay, rng)
    result = _sn_cascade_pdis(full)
    boot = []
    for _ in range(400):
        index = rng.integers(0, data.n, data.n)
        part = data.subset(index)
        task = EstimationTask(part, part.rewards, target, SHORT.examine_decay, rng)
        task.ratios, task.prefix_ratios = full.ratios[index], full.prefix_ratios[index]
        boot.append(_sn_cascade_pdis(task).value)
    # A standard deviation from 400 draws has a relative standard error of about 1/sqrt(800), 3.5%.
    assert result.standard_error() == pytest.approx(np.std(boot, ddof=1), rel=4 / np.sqrt(800))


def test_appeal_quality_link_matches_hand_calculation_and_keeps_the_rest_of_the_catalog():
    """Issue #9: linked appeal mixes standardized quality with the same unlinked draws."""
    plain = Catalog.generate(SimConfig(catalog_seed=3))
    linked = Catalog.generate(SimConfig(catalog_seed=3, appeal_quality_link=0.6))
    standardized = (plain.quality - plain.quality.mean()) / plain.quality.std()
    np.testing.assert_allclose(linked.appeal, 0.6 * standardized + 0.8 * plain.appeal)
    np.testing.assert_array_equal(linked.topics, plain.topics)
    np.testing.assert_array_equal(linked.quality, plain.quality)
    np.testing.assert_array_equal(linked.sponsored, plain.sponsored)
    full = Catalog.generate(SimConfig(catalog_seed=3, appeal_quality_link=-1.0))
    np.testing.assert_allclose(np.corrcoef(full.appeal, full.quality)[0, 1], -1.0)


def test_appeal_sponsored_shift_moves_only_sponsored_items():
    plain = Catalog.generate(SimConfig(catalog_seed=3))
    shifted = Catalog.generate(SimConfig(catalog_seed=3, appeal_sponsored_shift=1.5))
    assert plain.sponsored.any() and not plain.sponsored.all()
    np.testing.assert_allclose(shifted.appeal - plain.appeal, 1.5 * plain.sponsored)


@pytest.mark.parametrize("link", [-1.01, 1.5])
def test_simconfig_rejects_appeal_quality_link_outside_minus_one_to_one(link):
    with pytest.raises(ValueError, match="appeal_quality_link"):
        SimConfig(appeal_quality_link=link)


def test_linked_appeal_experiment_runs_and_reports_every_world():
    from recarena.linked_appeal import WORLDS, run

    report = run(catalogs=1, sizes=[100], repeats=2, truth_runs=500, seed=0, workers=1, estimators=["SNPDIS", "Direct"])
    for w in WORLDS:
        assert f"## {w.name} (100 sessions)" in report
        assert f"| {w.name} | Direct |" in report


def test_direct_reports_no_plug_in_standard_error():
    """Issue #22: Direct's per-session scores barely vary, so a plug-in standard error was about 30 times too small."""
    catalog = Catalog.generate(SHORT)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 2000, np.random.default_rng(40))
    results = estimate_all_detailed(data, data.rewards, target, SHORT.examine_decay, np.random.default_rng(41))
    assert results["Direct"].influence is None
    assert np.isnan(results["Direct"].standard_error())
    assert np.isfinite(results["Direct"].value)
    for name in ("IPS", "SNIPS", "PDIS", "SNPDIS", "DR"):
        assert results[name].influence is not None, name
        assert np.isfinite(results[name].standard_error()), name


def test_collect_with_logged_policy_keeps_sessions_and_records_its_probabilities():
    """Issue #20: logs whose probabilities come from a different policy than the one that acted."""
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    wrong = SoftmaxPolicy(catalog, temperature=1.3, history_weight=0.5)
    plain = collect(SHORT, catalog, behavior, 300, np.random.default_rng(9))
    relogged = collect(SHORT, catalog, behavior, 300, np.random.default_rng(9), logged_policy=wrong)
    for name in ("obs", "slates", "rewards", "costs", "active", "slot_rewards", "slot_costs"):
        np.testing.assert_array_equal(getattr(relogged, name), getattr(plain, name), err_msg=name)
    n, h, k = plain.slates.shape
    flat_obs, flat_slates = plain.obs.reshape(n * h, -1), plain.slates.reshape(n * h, k)
    np.testing.assert_allclose(relogged.behavior_log_prob, wrong.log_prob(flat_obs, flat_slates).reshape(n, h))
    np.testing.assert_allclose(relogged.behavior_prefix_log_prob, wrong.prefix_log_prob(flat_obs, flat_slates).reshape(n, h, k))
    assert not np.allclose(relogged.behavior_log_prob, plain.behavior_log_prob)


def test_relog_with_the_acting_policy_reproduces_the_logs():
    from recarena import relog

    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    data = collect(SHORT, catalog, behavior, 200, np.random.default_rng(10))
    again = relog(data, behavior)
    np.testing.assert_array_equal(again.behavior_log_prob, data.behavior_log_prob)
    np.testing.assert_array_equal(again.behavior_prefix_log_prob, data.behavior_prefix_log_prob)


def test_plackett_luce_likelihood_matches_softmax_policy_log_prob():
    from recarena.propensity_error import FEATURES, _item_features, _plackett_luce

    catalog = Catalog.generate(SHORT)
    policy = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5, sponsored_weight=-0.5)
    data = collect(SHORT, catalog, policy, 200, np.random.default_rng(11))
    obs, slates = data.obs.reshape(-1, data.obs.shape[2]), data.slates.reshape(-1, SHORT.slate_size)
    loglik, _, _ = _plackett_luce(_item_features(catalog, obs, FEATURES), slates, np.array([2.0, 1.5, -0.5]))
    assert loglik == pytest.approx(policy.log_prob(obs, slates).sum())


def test_fit_softmax_policy_finds_the_maximum_likelihood_weights():
    from recarena.propensity_error import FEATURES, _item_features, _plackett_luce, fit_softmax_policy

    catalog = Catalog.generate(SHORT)
    truth = np.array([2.0, 1.5, -0.5])
    policy = SoftmaxPolicy(catalog, history_weight=truth[0], quality_weight=truth[1], sponsored_weight=truth[2])
    data = collect(SHORT, catalog, policy, 4000, np.random.default_rng(12))
    fitted = fit_softmax_policy(catalog, data)
    theta = np.array([fitted.history_weight, fitted.quality_weight, fitted.sponsored_weight])
    active = data.active.reshape(-1)
    x = _item_features(catalog, data.obs.reshape(-1, data.obs.shape[2])[active], FEATURES)
    slates = data.slates.reshape(-1, SHORT.slate_size)[active]
    loglik, grad, hess = _plackett_luce(x, slates, theta)
    assert loglik >= _plackett_luce(x, slates, truth)[0]
    np.testing.assert_allclose(grad, 0.0, atol=1e-6)
    # The inverse of the negative Hessian is the usual standard error of a maximum likelihood fit.
    se = np.sqrt(np.diag(np.linalg.inv(-hess)))
    assert np.all(np.abs(theta - truth) < 4 * se), (theta, truth, se)
    quality_only = fit_softmax_policy(catalog, data, ("quality",))
    assert quality_only.history_weight == 0.0 and quality_only.sponsored_weight == 0.0
    with pytest.raises(ValueError, match="unknown features"):
        fit_softmax_policy(catalog, data, ("appeal",))


def test_flag_statistic_is_quiet_with_exact_probabilities_and_flags_a_wrong_temperature():
    from recarena import relog
    from recarena.propensity_error import flag_statistic

    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    data = collect(SHORT, catalog, behavior, 3000, np.random.default_rng(13))
    assert abs(flag_statistic(data, target)) < 3
    assert flag_statistic(data, behavior) == 0.0
    wrong = relog(data, SoftmaxPolicy(catalog, temperature=1.5))
    assert abs(flag_statistic(wrong, target)) > 3


def test_propensity_error_experiment_runs_and_reports_every_kind_of_error():
    from recarena.propensity_error import ERRORS, run

    report = run(sizes=[100], repeats=2, truth_runs=500, seed=0, workers=1, estimators=["SNPDIS", "Direct"])
    for e in ERRORS:
        assert f"| {e.name} |" in report
    assert "## Warning sign: share of datasets flagged (100 sessions)" in report


# Probes for the wrong-probability check (issue #29).


def test_score_probes_raise_one_weight_of_softmax_and_mixture_policies():
    from recarena.propensity_check import SCORE_STEP, score_probes

    catalog = Catalog.generate(SHORT)
    softmax = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5, sponsored_weight=-0.5, temperature=0.8)
    probes = score_probes(softmax)
    assert [(p.history_weight, p.quality_weight, p.sponsored_weight) for p in probes] == [
        (2.0 + SCORE_STEP, 1.5, -0.5),
        (2.0, 1.5 + SCORE_STEP, -0.5),
        (2.0, 1.5, -0.5 + SCORE_STEP),
    ]
    assert all(p.temperature == 0.8 for p in probes)
    mixture = UniformMixturePolicy(softmax, 0.1)
    probes = score_probes(mixture)
    assert all(isinstance(p, UniformMixturePolicy) and p.epsilon == 0.1 for p in probes)
    assert [p.base.quality_weight for p in probes] == [1.5, 1.5 + SCORE_STEP, 1.5]


def test_chi_square_statistic_matches_hand_calculation():
    from recarena.propensity_check import chi_square_statistic

    sums = np.array([[1.0, 0.0], [2.0, 1.0], [0.0, -1.0], [3.0, 2.0], [-1.0, 1.0]])
    mean = sums.mean(axis=0)
    cov = np.cov(sums, rowvar=False)
    stat, df = chi_square_statistic(sums)
    assert df == 2
    assert stat == pytest.approx(5 * mean @ np.linalg.solve(cov, mean))
    # A repeated column adds no information: same statistic as the first column alone, 1 degree of freedom.
    stat, df = chi_square_statistic(np.column_stack([sums[:, 0], sums[:, 0]]))
    assert df == 1
    assert stat == pytest.approx(5 * mean[0] ** 2 / sums[:, 0].var(ddof=1))
    assert chi_square_statistic(np.zeros((5, 3))) == (0.0, 0)


def test_check_is_quiet_with_exact_or_fitted_probabilities_and_flags_a_wrong_temperature():
    from recarena import relog
    from recarena.benchmark import target_policies
    from recarena.propensity_check import SCORE_STEP, SCORE_WEIGHTS, check
    from recarena.propensity_error import fit_softmax_policy

    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog, "logging")
    targets = target_policies(catalog)
    data = collect(SHORT, catalog, behavior, 3000, np.random.default_rng(29))
    exact = check(data, behavior, targets)
    assert all(abs(v) < 3 for v in exact.values() if not isinstance(v, bool))
    wrong = SoftmaxPolicy(catalog, temperature=1.5)
    flags = check(relog(data, wrong), wrong, targets)
    assert flags["score test"] and flags["all probes, Bonferroni"]
    # At the maximum likelihood fit the score is 0, so the score probes can't see a fitted policy.
    fitted = fit_softmax_policy(catalog, data)
    flags = check(relog(data, fitted), fitted, targets)
    assert all(abs(flags[f"{w} +{SCORE_STEP:g}"]) < 0.1 for w in SCORE_WEIGHTS)
    assert not flags["score test"]


def test_propensity_check_experiment_runs_for_both_logging_policies():
    from recarena.propensity_check import LOGGING, run

    report = run(sizes=[100], repeats=2, truth_runs=500, seed=0, workers=1)
    for kind in LOGGING:
        assert f"## Logging: {kind}, 100 sessions" in report
    assert "| fitted, quality only |" in report and "score test" in report


# Discount factor (issue #5).


def test_discounted_estimators_match_hand_calculations():
    from recarena.estimators import _cascade_pdis, _ips, _pdis, _sn_cascade_pdis, _snips, _snpdis

    data, ratios = handmade_data()
    r = data.rewards
    # gamma = 0.5 turns session one's rewards (1, 2, 3) into (1, 1, 0.75). Session two only has step one.
    assert ips(data, r, ratios, gamma=0.5) == pytest.approx((3.0 * 2.75 + 0.5 * 4.0) / 2)
    assert snips(data, r, ratios, gamma=0.5) == pytest.approx((3.0 * 2.75 + 0.5 * 4.0) / 3.5)
    assert pdis(data, r, ratios, gamma=0.5) == pytest.approx(((2 * 1 + 1 * 1 + 3 * 0.75) + 0.5 * 4) / 2)
    steps = [(2 * 1 + 0.5 * 4) / 2.5, (1 * 1) / 1.5, (3 * 0.75) / 3.5]
    assert snpdis(data, r, ratios, gamma=0.5) == pytest.approx(sum(steps))

    task = task_with_ratios(data, ratios)
    task.gamma = 0.5
    assert _ips(task).value == pytest.approx(ips(data, r, ratios, gamma=0.5))
    assert _snips(task).value == pytest.approx(snips(data, r, ratios, gamma=0.5))
    assert _pdis(task).value == pytest.approx(pdis(data, r, ratios, gamma=0.5))
    assert _pdis(task).influence == pytest.approx([5.25 - 3.625, 2.0 - 3.625])
    snpdis_result = _snpdis(task)
    weights = np.array([[2.0, 1.0, 3.0], [0.5, 0.5, 0.5]])
    discounted_rewards = r * np.array([1.0, 0.5, 0.25])
    expected = [
        sum(weights[i, t] * (discounted_rewards[i, t] - steps[t]) / weights[:, t].mean() for t in range(3))
        for i in range(2)
    ]
    assert snpdis_result.value == pytest.approx(sum(steps))
    assert snpdis_result.influence == pytest.approx(expected)

    slot_task, slot_values = handmade_slot_task()
    slot_task.gamma = 0.5
    # Session one: 1 * 4 * 1 + 0.5 * (2 * 0.5 * 2) + 0.25 * ((2 * 0.5) * 1.5 * 3). Session two: 0.5 * 4.
    assert _cascade_pdis(slot_task).value == pytest.approx((4.0 + 1.0 + 1.125 + 2.0) / 2)
    cell_weights = np.array(
        [
            [[4.0, 2.0], [2.0, 1.0], [1.5, 3.0]],
            [[0.25, 0.5], [0.5, 0.5], [0.5, 0.5]],
        ]
    )
    cells = (cell_weights * slot_values).sum(axis=0) / cell_weights.sum(axis=0)
    assert _sn_cascade_pdis(slot_task).value == pytest.approx(np.sum(cells * np.array([1.0, 0.5, 0.25])[:, None]))


def test_discounted_doubly_robust_matches_hand_calculation():
    data, ratios = handmade_data()

    class Constant:
        def action_value(self, t, obs, slates):
            return np.full(len(obs), 1.0)

        def state_value(self, t, obs, rng):
            return np.full(len(obs), 2.0)

    scores = dr_with_model(data, data.rewards, ratios, Constant(), np.random.default_rng(0), gamma=0.5)
    # dr = v + ratio * (reward + gamma * next - q), worked backward.
    step3 = 2 + 3 * (3 + 0 - 1)
    step2 = 2 + 0.5 * (2 + 0.5 * step3 - 1)
    step1 = 2 + 2 * (1 + 0.5 * step2 - 1)
    assert scores[0] == pytest.approx(step1)
    assert scores[1] == pytest.approx(2 + 0.5 * (4 + 0 - 1))


def test_fitted_q_discounts_the_next_step_value():
    from recarena.estimators import _features

    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=2.0)
    data = collect(SHORT, catalog, behavior, 2000, np.random.default_rng(50))
    model = FittedQ(target, SHORT.examine_decay, gamma=0.5).fit(data, data.rewards, np.random.default_rng(51))

    # Redo step 1's regression by hand, with the fitted step 2 model and the same random draws.
    rng = np.random.default_rng(51)
    here = data.active[:, 1]
    still_here = data.active[here, 2]
    future = np.zeros(int(here.sum()))
    future[still_here] = model.state_value(2, data.obs[here, 2][still_here], rng)
    x = _features(data.obs[here, 1], data.slates[here, 1], target, SHORT.examine_decay)
    y = data.rewards[here, 1] + 0.5 * future
    expected = np.linalg.solve(x.T @ x + np.eye(x.shape[1]), x.T @ y)
    assert model.weights[1] == pytest.approx(expected)

    # gamma = 0 fits the first step's reward alone, as if nothing came after it.
    first_only = np.zeros_like(data.rewards)
    first_only[:, 0] = data.rewards[:, 0]
    zero = FittedQ(target, SHORT.examine_decay, gamma=0.0).fit(data, data.rewards, np.random.default_rng(52))
    plain = FittedQ(target, SHORT.examine_decay).fit(data, first_only, np.random.default_rng(52))
    assert zero.weights[0] == pytest.approx(plain.weights[0])


def test_true_value_with_gamma_zero_is_the_first_step_value():
    config = SimConfig(n_items=4, n_topics=2, slate_size=2, horizon=3, catalog_seed=3, fixed_interest=(0.7, 0.3))
    catalog = Catalog.generate(config)
    policy = SoftmaxPolicy(catalog)
    truth = true_value(config, catalog, policy, 400_000, np.random.default_rng(53), gamma=0.0)
    assert within(truth.reward, exact_one_step_value(config, catalog, policy), truth.reward_stderr)
    full = true_value(config, catalog, policy, 100_000, np.random.default_rng(53))
    assert full.reward > truth.reward + 10 * full.reward_stderr


def test_discounted_estimators_recover_discounted_truth():
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5, sponsored_weight=1.0)
    gamma = 0.7
    truth = true_value(SHORT, catalog, target, 400_000, np.random.default_rng(54), gamma=gamma)
    undiscounted = true_value(SHORT, catalog, target, 400_000, np.random.default_rng(54))
    assert undiscounted.reward - truth.reward > 10 * undiscounted.reward_stderr
    data = collect(SHORT, catalog, behavior, 400_000, np.random.default_rng(55))
    cases = ((data.rewards, truth.reward, truth.reward_stderr), (data.costs, truth.cost, truth.cost_stderr))
    for values, true, true_stderr in cases:
        results = estimate_all_detailed(
            data,
            values,
            target,
            SHORT.examine_decay,
            np.random.default_rng(0),
            estimators=["IPS", "PDIS", "CascadePDIS"],
            gamma=gamma,
        )
        for name, result in results.items():
            assert within(result.value, true, np.hypot(result.standard_error(), true_stderr)), name


def test_discounted_doubly_robust_is_unbiased_with_a_wrong_model():
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5)
    truth = true_value(SHORT, catalog, target, 400_000, np.random.default_rng(56), gamma=0.7)
    rng = np.random.default_rng(57)
    data = collect(SHORT, catalog, behavior, 60_000, rng)
    model = WrongModel()
    model.policy, model.size = target, SHORT.slate_size
    scores = dr_with_model(data, data.rewards, importance_ratios(data, target), model, rng, gamma=0.7)
    stderr = np.hypot(scores.std() / np.sqrt(data.n), truth.reward_stderr)
    assert within(scores.mean(), truth.reward, stderr)
    fitted = estimate_all_detailed(
        data, data.rewards, target, SHORT.examine_decay, np.random.default_rng(58), estimators=["DR"], gamma=0.7
    )["DR"]
    assert within(fitted.value, truth.reward, np.hypot(fitted.standard_error(), truth.reward_stderr))


@pytest.mark.parametrize("gamma", [-0.1, 1.5])
def test_gamma_outside_zero_to_one_is_rejected(gamma):
    catalog = Catalog.generate(SHORT)
    policy = SoftmaxPolicy(catalog)
    data, ratios = handmade_data()
    with pytest.raises(ValueError):
        true_value(SHORT, catalog, policy, 10, np.random.default_rng(0), gamma=gamma)
    with pytest.raises(ValueError):
        ips(data, data.rewards, ratios, gamma=gamma)
    with pytest.raises(ValueError):
        FittedQ(policy, SHORT.examine_decay, gamma=gamma)
    with pytest.raises(ValueError):
        EstimationTask(data, data.rewards, policy, 1.0, np.random.default_rng(0), gamma=gamma)


# ---------------------------------------------------------------------------
# Safer budget decisions (issue #16)
# ---------------------------------------------------------------------------


def test_budget_errors_separate_the_two_mistakes():
    from recarena.budget import budget_errors

    assert budget_errors(1.0, 1.0) == (False, False)  # Accurate: fits +10%, misses -10%.
    assert budget_errors(0.85, 1.0) == (True, False)  # Too low: approves the budget it breaks.
    assert budget_errors(1.15, 1.0) == (False, True)  # Too high: rejects the budget it fits.
    assert budget_errors(0.9, 1.0) == (True, False)  # On the tight budget: approved, as in the stress test.
    assert budget_errors(1.1, 1.0) == (False, False)  # On the loose budget: approved.


def test_point_estimate_decisions_match_the_stress_test():
    from recarena.budget import budget_errors, upper_bound
    from recarena.stress import budget_decisions_correct

    rng = np.random.default_rng(16)
    for estimate, true_cost in zip(rng.uniform(0.5, 1.5, 500), rng.uniform(0.5, 1.5, 500)):
        fa, fr = budget_errors(upper_bound(estimate, float("nan"), 0.5), true_cost)
        assert 2 - fa - fr == budget_decisions_correct(estimate, true_cost)


def test_upper_bound_uses_the_normal_quantile_and_trades_one_mistake_for_the_other():
    from recarena.budget import LEVELS, budget_errors, upper_bound

    assert upper_bound(1.0, 0.1, 0.95) == pytest.approx(1.0 + 1.6448536 * 0.1)
    assert upper_bound(1.0, 0.1, 0.5) == 1.0
    assert np.isnan(upper_bound(1.0, float("nan"), 0.9))
    with pytest.raises(ValueError):
        upper_bound(1.0, 0.1, 0.4)
    rng = np.random.default_rng(17)
    for estimate, se, true_cost in zip(rng.uniform(0.5, 1.5, 200), rng.uniform(0, 0.3, 200), rng.uniform(0.5, 1.5, 200)):
        decisions = [budget_errors(upper_bound(estimate, se, lv), true_cost) for lv in LEVELS]
        approvals = [fa for fa, _ in decisions]
        rejections = [fr for _, fr in decisions]
        assert approvals == sorted(approvals, reverse=True)  # Higher levels approve less...
        assert rejections == sorted(rejections)  # ...and reject more.


def test_budget_experiment_runs_and_reports_every_scenario():
    from recarena.budget import run
    from recarena.stress import SCENARIOS

    report = run(catalogs=1, sizes=[100], repeats=2, truth_runs=500, seed=0, workers=1, estimators=["SNPDIS", "Direct"])
    assert "## Far targets: false approvals / false rejections (100 sessions)" in report
    for s in SCENARIOS:
        assert f"| {s.name} | SNPDIS |" in report
        assert f"| {s.name} | Direct |" in report
    direct_rows = [line for line in report.splitlines() if "| Direct |" in line]
    assert all(line.count("n/a") == 4 for line in direct_rows)  # Only the point row has numbers.


# ---------------------------------------------------------------------------
# Session weight diagnostics (issue #24)
# ---------------------------------------------------------------------------


def test_weight_diagnostics_match_hand_calculation():
    from recarena import weight_diagnostics

    _, ratios = handmade_data()
    d = weight_diagnostics(ratios)
    # Session weights 2 * 0.5 * 3 = 3 and 0.5 (ratios are 1 after the second session ends).
    assert d.mean_session_weight == pytest.approx(1.75)
    assert d.session_weight_stderr == pytest.approx(np.std([3.0, 0.5], ddof=1) / np.sqrt(2))
    # Cumulative weights (2, 1, 3) and (0.5, 0.5, 0.5).
    assert d.step_mean_weights == pytest.approx([1.25, 0.75, 1.75])
    assert d.lowest_step_mean_weight == pytest.approx(0.75)
    with pytest.raises(ValueError):
        weight_diagnostics(np.ones(3))


def test_self_normalized_estimators_divide_by_the_weight_diagnostics():
    from recarena import weight_diagnostics

    catalog = Catalog.generate(SHORT)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 2000, np.random.default_rng(24))
    ratios = importance_ratios(data, SoftmaxPolicy(catalog, quality_weight=0.25))
    d = weight_diagnostics(ratios)
    r = data.rewards
    assert snips(data, r, ratios) == pytest.approx(ips(data, r, ratios) / d.mean_session_weight)
    per_step_pdis = np.mean(np.cumprod(ratios, axis=1) * r, axis=0)
    assert snpdis(data, r, ratios) == pytest.approx(np.sum(per_step_pdis / d.step_mean_weights))


def test_weight_diagnostics_average_to_one_under_the_logging_policy():
    from recarena import weight_diagnostics

    catalog = Catalog.generate(SHORT)
    data = collect(SHORT, catalog, SoftmaxPolicy(catalog), 200_000, np.random.default_rng(25))
    for target in (SoftmaxPolicy(catalog, quality_weight=1.5, history_weight=1.5), SoftmaxPolicy(catalog, sponsored_weight=1.0)):
        ratios = importance_ratios(data, target)
        d = weight_diagnostics(ratios)
        assert within(d.mean_session_weight, 1.0, d.session_weight_stderr)
        cumulative = np.cumprod(ratios, axis=1)
        step_se = cumulative.std(axis=0, ddof=1) / np.sqrt(data.n)
        for mean, se in zip(d.step_mean_weights, step_se):
            assert within(mean, 1.0, se)
    # The logging policy itself has every weight exactly 1.
    d = weight_diagnostics(importance_ratios(data, SoftmaxPolicy(catalog)))
    assert d.mean_session_weight == pytest.approx(1.0)
    assert d.step_mean_weights == pytest.approx(np.ones(SHORT.horizon))


def test_weight_mass_experiment_runs_and_reports_every_world():
    from recarena.weight_mass import run, world_name, worlds

    report = run(catalogs=1, size=100, repeats=2, truth_runs=500, seed=0, workers=1)
    assert len(worlds()) == 4
    for w in worlds():
        assert f"| {world_name(w)} | much greedier |" in report
    assert "### SNPDIS, cost" in report
    assert "| mean session weight below 0.5 |" in report


# Independent IPS (issue #27)

from recarena.data import relog  # noqa: E402
from recarena.estimators import slot_ratios  # noqa: E402
from recarena.policies import plackett_luce_slot_log_prob  # noqa: E402


def brute_force_slot_probabilities(policy, obs, n_items, slate_size):
    """P(item i in slot j) by summing every slate's probability. Shares no code with the quadrature."""
    slates = np.array(list(itertools.permutations(range(n_items), slate_size)))
    probs = np.exp(policy.log_prob(np.tile(obs, (len(slates), 1)), slates))
    table = np.zeros((slate_size, n_items))
    for j in range(slate_size):
        np.add.at(table[j], slates[:, j], probs)
    return slates, table


@pytest.mark.parametrize("kind", ["softmax", "greedy softmax", "mixture"])
def test_slot_probabilities_match_brute_force(kind):
    config = SimConfig(n_items=10, n_topics=2, slate_size=4, horizon=1, catalog_seed=6)
    catalog = Catalog.generate(config)
    policy = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5, sponsored_weight=0.5)
    if kind == "greedy softmax":
        policy = SoftmaxPolicy(catalog, quality_weight=1.0, temperature=0.5)
    if kind == "mixture":
        policy = UniformMixturePolicy(policy, 0.3)
    for row in np.random.default_rng(1).random((3, config.n_topics + 2)):
        slates, table = brute_force_slot_probabilities(policy, row[None, :], config.n_items, config.slate_size)
        got = np.exp(policy.slot_log_prob(np.tile(row, (len(slates), 1)), slates))
        expected = table[np.arange(config.slate_size)[None, :], slates]
        assert got == pytest.approx(expected, rel=1e-9)


def test_slot_probabilities_sum_to_one_over_items_for_every_target_policy():
    from recarena.benchmark import target_policies

    config = SimConfig(slate_size=5)
    catalog = Catalog.generate(config)
    rng = np.random.default_rng(2)
    obs = np.column_stack([rng.dirichlet(np.ones(config.n_topics), 4) * 0.8, rng.random((4, 2))])
    items = np.arange(config.n_items)
    for policy in target_policies(catalog):
        for row in obs:
            for j in range(config.slate_size):
                # Item i in slot j. The other slots hold any other items, which don't change the answer.
                slates = []
                for i in items:
                    rest = items[items != i][: config.slate_size - 1]
                    slates.append(np.insert(rest, j, i))
                got = np.exp(policy.slot_log_prob(np.tile(row, (config.n_items, 1)), np.array(slates))[:, j])
                assert got.sum() == pytest.approx(1.0, abs=1e-10)


@pytest.mark.parametrize("slate_size", [2, 3, 4])
@pytest.mark.parametrize("rest", [0.35, 0.1, 0.01, 1e-4, 1e-10])
def test_peaked_slot_probabilities_match_brute_force(slate_size, rest):
    """``rest`` is the probability outside the top ``slate_size - 1`` items, so the mass is 0.65 and up."""
    n_items = 7
    rng = np.random.default_rng(57)
    top = rng.dirichlet(np.ones(slate_size - 1)) * (1.0 - rest)
    p = rng.permutation(np.concatenate([top, rng.dirichlet(np.ones(n_items - slate_size + 1)) * rest]))
    table = np.zeros((slate_size, n_items))
    for slate in itertools.permutations(range(n_items), slate_size):
        chance, left = 1.0, list(range(n_items))
        for item in slate:
            chance *= p[item] / sum(sorted(p[left]))  # Smallest first, so small sums keep their digits.
            left.remove(item)
        for j, item in enumerate(slate):
            table[j, item] += chance
    slates = np.repeat(np.arange(n_items)[:, None], slate_size, axis=1)
    got = np.exp(plackett_luce_slot_log_prob(np.tile(np.log(p), (n_items, 1)), slates))
    assert got.T == pytest.approx(table, rel=1e-9, abs=0)


def test_peaked_and_flat_rows_can_be_mixed():
    """Each row must get the same answer as on its own, in any order and with ``where``."""
    scores = np.array([[8.0, 7.5, 0.0, 0.0, 0.0], [0.1, 0.0, 0.2, 0.0, 0.3], [12.0, 0.0, 3.0, 1.0, 0.0], [0.0, 0.3, 0.0, 0.1, 0.0]])
    slates = np.array([[2, 0, 1], [0, 3, 4], [0, 2, 1], [4, 1, 0]])
    where = np.array([[True, False, True], [True, True, True], [False, True, False], [False, False, True]])
    alone = np.concatenate([plackett_luce_slot_log_prob(scores[[r]], slates[[r]]) for r in range(4)])
    assert plackett_luce_slot_log_prob(scores, slates) == pytest.approx(alone, rel=1e-12)
    some = plackett_luce_slot_log_prob(scores, slates, where)
    assert some[where] == pytest.approx(alone[where], rel=1e-12)
    assert np.isnan(some[~where]).all()


def test_the_two_slot_integrals_agree_where_they_meet(monkeypatch):
    """Rows with a mass just under the switch, done both ways."""
    from recarena import policies

    p = np.array([0.35, 0.24, 0.2, 0.1, 0.06, 0.05])  # The top two hold 0.59.
    slates = np.repeat(np.arange(6)[:, None], 3, axis=1)
    scores = np.tile(np.log(p), (6, 1))
    flat = plackett_luce_slot_log_prob(scores, slates)
    monkeypatch.setattr(policies, "_PEAKED_MASS", 0.5)
    peaked = plackett_luce_slot_log_prob(scores, slates)
    assert np.abs(np.exp(flat - peaked) - 1.0).max() < 1e-8
    assert not np.array_equal(flat, peaked)  # The switch did move these rows to the other integral.


def test_slot_probabilities_sum_to_one_for_near_greedy_policies():
    config = SimConfig(slate_size=5)
    catalog = Catalog.generate(config)
    items = np.arange(config.n_items)
    slates = np.repeat(items[:, None], config.slate_size, axis=1)
    obs = np.zeros((config.n_items, config.n_topics + 2))
    for temperature in (0.1, 0.05):
        got = np.exp(SoftmaxPolicy(catalog, temperature=temperature).slot_log_prob(obs, slates))
        assert got.sum(axis=0) == pytest.approx(np.ones(config.slate_size), abs=1e-10)


def test_slot_probabilities_refuse_policies_with_almost_nothing_outside_the_top():
    scores = np.array([[40.0, 39.5, 0.0, 0.0, 0.0]])
    with pytest.raises(ValueError, match="too peaked"):
        plackett_luce_slot_log_prob(scores, np.array([[2, 3, 4]]))
    # The first slot needs no quadrature, and where= can skip the rest.
    first_only = plackett_luce_slot_log_prob(scores, np.array([[2, 3, 4]]), np.array([[True, False, False]]))
    assert np.isnan(first_only[0, 1:]).all()
    assert np.exp(first_only[0, 0]) == pytest.approx(1.0 / (np.exp(40.0) + np.exp(39.5) + 3.0))


def handmade_independent_logs():
    """Two sessions of two steps from the 4-item catalog, with slot values set by hand."""
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, quality_weight=2.0)
    obs = np.zeros((2, 2, SMALL.n_topics + 2))
    slates = np.array([[[2, 0], [1, 3]], [[0, 1], [3, 2]]])
    slot_values = np.zeros((2, 2, 2))
    slot_values[0, 0, 1] = 0.5  # Session one, step one, slot two.
    slot_values[0, 1, 0] = 0.25  # Session one, step two, slot one.
    slot_values[1, 1, 1] = 1.0  # Session two, step two, slot two.
    active = np.ones((2, 2), dtype=bool)
    flat_obs, flat_slates = obs.reshape(4, -1), slates.reshape(4, 2)
    data = LoggedData(
        obs,
        slates,
        slot_values.sum(axis=2),
        np.zeros((2, 2)),
        active,
        behavior.log_prob(flat_obs, flat_slates).reshape(2, 2),
        slot_rewards=slot_values,
        slot_costs=np.zeros((2, 2, 2)),
        behavior_prefix_log_prob=behavior.prefix_log_prob(flat_obs, flat_slates).reshape(2, 2, 2),
    )
    return catalog, behavior, target, data


def test_independent_ips_matches_hand_calculation():
    catalog, behavior, target, data = handmade_independent_logs()
    data = with_slot_log_prob(data, behavior)

    def softmax(policy):
        w = np.exp(policy.quality_weight * catalog.quality)
        return w / w.sum()

    def in_slot(p, item, slot):
        # Slot one: p_i. Slot two: sum over the first item m of p_m * p_i / (1 - p_m).
        if slot == 0:
            return p[item]
        return sum(p[m] * p[item] / (1 - p[m]) for m in range(len(p)) if m != item)

    def slate(p, items):
        return p[items[0]] * p[items[1]] / (1 - p[items[0]])

    pb, pt = softmax(behavior), softmax(target)
    # Session one: 0.5 * (slot ratio of item 0 in slot two at step one)
    #   + 0.25 * (whole slate ratio at step one) * (slot ratio of item 1 in slot one at step two).
    one = 0.5 * in_slot(pt, 0, 1) / in_slot(pb, 0, 1) + 0.25 * slate(pt, [2, 0]) / slate(pb, [2, 0]) * pt[1] / pb[1]
    # Session two: 1.0 * (whole slate ratio at step one) * (slot ratio of item 2 in slot two at step two).
    two = 1.0 * slate(pt, [0, 1]) / slate(pb, [0, 1]) * in_slot(pt, 2, 1) / in_slot(pb, 2, 1)
    result = estimate_all_detailed(
        data, data.rewards, target, SMALL.examine_decay, np.random.default_rng(0), estimators=["IndependentIPS"]
    )["IndependentIPS"]
    assert result.value == pytest.approx((one + two) / 2)
    assert result.influence == pytest.approx([(one - two) / 2, (two - one) / 2])
    assert np.exp(data.behavior_slot_log_prob[0, 0]) == pytest.approx([pb[2], in_slot(pb, 0, 1)])


def test_independent_ips_needs_slot_probabilities_where_values_are_not_zero():
    catalog, behavior, target, bare = handmade_independent_logs()
    rng = np.random.default_rng(0)
    with pytest.raises(ValueError, match="with_slot_log_prob"):
        estimate_all(bare, bare.rewards, target, 1.0, rng, estimators=["IndependentIPS"])
    only_some = with_slot_log_prob(bare, behavior, bare.slot_rewards == 0)
    with pytest.raises(ValueError, match="missing for some slots"):
        estimate_all(only_some, only_some.rewards, target, 1.0, rng, estimators=["IndependentIPS"])
    enough = with_slot_log_prob(bare, behavior, bare.slot_rewards != 0)
    full = with_slot_log_prob(bare, behavior)
    assert estimate_all(enough, enough.rewards, target, 1.0, rng, estimators=["IndependentIPS"]) == pytest.approx(
        estimate_all(full, full.rewards, target, 1.0, rng, estimators=["IndependentIPS"])
    )
    # Slots it skipped have ratio 1.
    assert np.all(slot_ratios(enough, target, enough.slot_rewards != 0)[enough.slot_rewards == 0] == 1.0)


def test_slot_probabilities_follow_subset_and_relog():
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    other = SoftmaxPolicy(catalog, quality_weight=2.0)
    data = with_slot_log_prob(collect(SHORT, catalog, behavior, 50, np.random.default_rng(47)), behavior)
    assert np.isnan(data.behavior_slot_log_prob[~data.active]).all()
    assert np.array_equal(data.subset(np.arange(5)).behavior_slot_log_prob, data.behavior_slot_log_prob[:5], equal_nan=True)
    first = data.behavior_slot_log_prob[:, :, 0][data.active]
    assert np.allclose(first, data.behavior_prefix_log_prob[:, :, 0][data.active])
    relogged = relog(data, other)
    assert np.allclose(relogged.behavior_slot_log_prob, with_slot_log_prob(data, other).behavior_slot_log_prob, equal_nan=True)


def test_independent_ips_recovers_multi_step_cost_truth():
    """Costs depend only on each slot's own item, so independent IPS is unbiased for them."""
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5, sponsored_weight=1.0)
    truth = true_value(SHORT, catalog, target, 300_000, np.random.default_rng(48))
    data = collect(SHORT, catalog, behavior, 300_000, np.random.default_rng(49))
    data = with_slot_log_prob(data, behavior, data.slot_costs != 0)
    estimate = estimate_all_detailed(
        data, data.costs, target, SHORT.examine_decay, np.random.default_rng(0), estimators=["IndependentIPS"]
    )["IndependentIPS"]
    assert within(estimate.value, truth.cost, np.hypot(estimate.standard_error(), truth.cost_stderr))


def handmade_independent_ratios():
    """Slot ratios and full slate ratios of the handmade logs, by hand (issue #39)."""
    catalog, behavior, target, data = handmade_independent_logs()

    def softmax(policy):
        w = np.exp(policy.quality_weight * catalog.quality)
        return w / w.sum()

    def in_slot(p, item, slot):
        if slot == 0:
            return p[item]
        return sum(p[m] * p[item] / (1 - p[m]) for m in range(len(p)) if m != item)

    def slate(p, items):
        return p[items[0]] * p[items[1]] / (1 - p[items[0]])

    pb, pt = softmax(behavior), softmax(target)
    slot = np.array(
        [[[in_slot(pt, i, j) / in_slot(pb, i, j) for j, i in enumerate(step)] for step in session] for session in data.slates]
    )
    whole = np.array([[slate(pt, step) / slate(pb, step) for step in session] for session in data.slates])
    return catalog, behavior, target, with_slot_log_prob(data, behavior), slot, whole


def test_sn_independent_ips_matches_hand_calculation():
    catalog, behavior, target, data, r, w = handmade_independent_ratios()
    v = data.slot_rewards
    # Weight of slot j at step t: full slate ratio of step one (for step two only) times the slot ratio.
    weights = np.stack([r[:, 0], w[:, :1] * r[:, 1]], axis=1)
    # Cells with a value: (step one, slot two), (step two, slot one), (step two, slot two).
    c01 = weights[0, 0, 1] * 0.5 / weights[:, 0, 1].sum()
    c10 = weights[0, 1, 0] * 0.25 / weights[:, 1, 0].sum()
    c11 = weights[1, 1, 1] * 1.0 / weights[:, 1, 1].sum()
    cells = np.zeros((2, 2))
    cells[0, 1], cells[1, 0], cells[1, 1] = c01, c10, c11
    influence = [np.sum(weights[s] * (v[s] - cells) / weights.mean(axis=0)) for s in range(2)]
    result = estimate_all_detailed(
        data, data.rewards, target, SMALL.examine_decay, np.random.default_rng(0), estimators=["SNIndependentIPS"]
    )["SNIndependentIPS"]
    assert result.value == pytest.approx(c01 + c10 + c11)
    assert result.influence == pytest.approx(influence)


def test_step_sn_independent_ips_matches_hand_calculation():
    catalog, behavior, target, data, r, w = handmade_independent_ratios()
    # Step one: the earlier steps' weight is 1, so it is the plain mean of the slot-weighted values.
    step_one = 0.5 * r[0, 0, 1] / 2
    # Step two: session one's 0.25 in slot one and session two's 1.0 in slot two, each times its
    # session's step one slate ratio, over the sum of those slate ratios.
    terms = np.array([w[0, 0] * r[0, 1, 0] * 0.25, w[1, 0] * r[1, 1, 1] * 1.0])
    step_two = terms.sum() / w[:, 0].sum()
    first = np.array([0.5 * r[0, 0, 1], 0.0])
    influence = (first - step_one) + (terms - w[:, 0] * step_two) / w[:, 0].mean()
    result = estimate_all_detailed(
        data, data.rewards, target, SMALL.examine_decay, np.random.default_rng(0), estimators=["StepSNIndependentIPS"]
    )["StepSNIndependentIPS"]
    assert result.value == pytest.approx(step_one + step_two)
    assert result.influence == pytest.approx(influence)


def test_step_sn_independent_ips_is_independent_ips_in_one_step_sessions():
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, quality_weight=2.0)
    data = collect(SMALL, catalog, behavior, 2000, np.random.default_rng(51))
    data = with_slot_log_prob(data, behavior, data.slot_rewards != 0)
    names = ["IndependentIPS", "StepSNIndependentIPS"]
    results = estimate_all_detailed(data, data.rewards, target, SMALL.examine_decay, np.random.default_rng(0), estimators=names)
    assert results["StepSNIndependentIPS"].value == pytest.approx(results["IndependentIPS"].value)
    assert results["StepSNIndependentIPS"].influence == pytest.approx(results["IndependentIPS"].influence)


def test_sn_independent_ips_needs_every_slot_probability():
    catalog, behavior, target, bare = handmade_independent_logs()
    rng = np.random.default_rng(0)
    enough_for_plain = with_slot_log_prob(bare, behavior, bare.slot_rewards != 0)
    with pytest.raises(ValueError, match="missing for some slots"):
        estimate_all(enough_for_plain, enough_for_plain.rewards, target, 1.0, rng, estimators=["SNIndependentIPS"])
    # The step-normalized version doesn't.
    estimate_all(enough_for_plain, enough_for_plain.rewards, target, 1.0, rng, estimators=["StepSNIndependentIPS"])


def test_normalized_independent_ips_recover_multi_step_cost_truth():
    """Both normalized versions are consistent for costs, where independent IPS's assumption holds."""
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=2.0, quality_weight=1.5, sponsored_weight=1.0)
    truth = true_value(SHORT, catalog, target, 300_000, np.random.default_rng(48))
    data = with_slot_log_prob(collect(SHORT, catalog, behavior, 100_000, np.random.default_rng(52)), behavior)
    names = ["SNIndependentIPS", "StepSNIndependentIPS"]
    results = estimate_all_detailed(data, data.costs, target, SHORT.examine_decay, np.random.default_rng(0), estimators=names)
    for name in names:
        estimate = results[name]
        assert within(estimate.value, truth.cost, np.hypot(estimate.standard_error(), truth.cost_stderr)), name


def test_independent_ips_is_biased_for_cascade_rewards():
    """Rewards break its assumption: a slot only pays off if nothing above it was clicked."""
    catalog = Catalog.generate(SMALL)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, quality_weight=-3.0)
    data = collect(SMALL, catalog, behavior, 400_000, np.random.default_rng(50))
    data = with_slot_log_prob(data, behavior, data.slot_rewards != 0)
    estimate = estimate_all_detailed(
        data, data.rewards, target, SMALL.examine_decay, np.random.default_rng(0), estimators=["IndependentIPS"]
    )["IndependentIPS"]
    truth = exact_one_step_value(SMALL, catalog, target)
    assert not within(estimate.value, truth, estimate.standard_error(), sigmas=6.0)


# Per-step error and truncation (issue #31)

from recarena.late_steps import step_terms, step_weights, true_step_values, variant_estimates  # noqa: E402


def test_step_terms_match_hand_calculation():
    values = np.array([[1.0, 2.0], [3.0, 0.0]])
    ratios = np.array([[2.0, 0.5], [1.0, 1.0]])
    # Cumulative weights [[2, 1], [1, 1]].
    assert np.allclose(step_terms(values, ratios), [(2 * 1 + 1 * 3) / 2, (1 * 2 + 1 * 0) / 2])
    assert np.allclose(step_terms(values, ratios, normalized=True), [(2 + 3) / 3, (2 + 0) / 2])


def test_step_terms_add_up_to_pdis_and_snpdis():
    rng = np.random.default_rng(31)
    values = rng.random((50, 6))
    ratios = rng.lognormal(0.0, 0.5, (50, 6))
    assert np.isclose(step_terms(values, ratios).sum(), pdis(None, values, ratios))
    assert np.isclose(step_terms(values, ratios, normalized=True).sum(), snpdis(None, values, ratios))


def test_true_step_values_add_up_to_true_value_with_the_same_seed():
    catalog = Catalog.generate(SHORT)
    policy = SoftmaxPolicy(catalog, temperature=0.5)
    steps = true_step_values(SHORT, catalog, policy, 3_000, np.random.default_rng(7), chunk=1_000)
    total = true_value(SHORT, catalog, policy, 3_000, np.random.default_rng(7), chunk=1_000)
    assert steps.reward.shape == (SHORT.horizon,)
    assert np.isclose(steps.reward.sum(), total.reward)
    assert np.isclose(steps.cost.sum(), total.cost)
    discounted = true_value(SHORT, catalog, policy, 3_000, np.random.default_rng(7), chunk=1_000, gamma=0.5)
    assert np.isclose(steps.weighted(step_weights(SHORT.horizon, 0.5, SHORT.horizon))[0], discounted.reward)
    # The added per-step standard errors bound the full one.
    assert steps.weighted(np.ones(SHORT.horizon))[1] >= total.reward_stderr


def test_variant_estimates_truncate_ips_to_the_kept_steps():
    values = np.array([[1.0, 2.0, 4.0], [3.0, 0.0, 1.0]])
    ratios = np.array([[2.0, 0.5, 3.0], [1.0, 1.0, 0.5]])
    first_two = variant_estimates(values, ratios, 1.0, 2)
    # IPS on two steps: weights 1 and 1, returns 3 and 3.
    assert np.isclose(first_two["IPS"], (1 * 3 + 1 * 3) / 2)
    assert np.isclose(first_two["PDIS"], step_terms(values, ratios)[:2].sum())
    discounted = variant_estimates(values, ratios, 0.5, 3)
    assert np.isclose(discounted["PDIS"], step_terms(values, ratios) @ (0.5 ** np.arange(3)))
    assert np.isclose(discounted["IPS"], ips(None, values, ratios, 0.5))


def test_pdis_step_terms_recover_each_step_truth():
    catalog = Catalog.generate(SHORT)
    behavior = SoftmaxPolicy(catalog)
    target = SoftmaxPolicy(catalog, history_weight=1.5, quality_weight=1.2)
    truth = true_step_values(SHORT, catalog, target, 200_000, np.random.default_rng(60))
    data = collect(SHORT, catalog, behavior, 200_000, np.random.default_rng(61))
    weighted = np.cumprod(importance_ratios(data, target), axis=1) * data.rewards
    terms = weighted.mean(axis=0)
    stderr = weighted.std(axis=0, ddof=1) / np.sqrt(data.n)
    assert np.allclose(step_terms(data.rewards, importance_ratios(data, target)), terms)
    for t in range(SHORT.horizon):
        assert within(terms[t], truth.reward[t], np.hypot(stderr[t], truth.reward_stderr[t]))


def test_late_steps_experiment_runs_and_reports_far_targets():
    from recarena.late_steps import run

    report = run(catalogs=1, sizes=[100], repeats=3, truth_runs=500, seed=0, workers=1)
    assert "## PDIS, reward: signed error of each block of steps" in report
    assert "## SNPDIS, cost: signed error of each block of steps" in report
    assert "| default + 10% uniform | 100 | much greedier | first 5 steps |" in report
    assert "## Step by step reward error for pushes sponsored" in report


# ---------------------------------------------------------------------------
# Picking a policy under a budget from logs (issue #33)
# ---------------------------------------------------------------------------


def test_pick_takes_the_best_estimated_reward_that_passes_the_budget():
    from recarena.pick import pick

    reward = [0.5, 0.9, 0.7, 1.0, float("nan")]
    bound = [1.0, 3.0, 1.5, float("nan"), 0.0]
    assert pick(reward, bound, budget=2.0, fallback=0) == 2  # 0.9 breaks the bound, 1.0 has no bound.
    assert pick(reward, bound, budget=3.0, fallback=0) == 1
    assert pick(reward, bound, budget=0.5, fallback=4) == 4  # Nothing passes (the NaN reward never does).
    assert pick([0.7, 0.7], [1.0, 1.0], budget=2.0, fallback=1) == 0  # Ties go to the first.
    assert pick(reward, bound, budget=1.5, fallback=0) == 2  # A bound equal to the budget passes.


def test_pick_candidates_include_the_logging_policy():
    from recarena.pick import LOGGING, candidate_policies

    catalog = Catalog.generate(SimConfig())
    candidates = candidate_policies(catalog)
    names = [p.name for p in candidates]
    assert len(names) == len(set(names)) == 16
    logging = candidates[names.index(LOGGING)]
    default = SoftmaxPolicy(catalog, "logging")
    obs = np.random.default_rng(0).random((4, catalog.topics.shape[1] + 2))
    np.testing.assert_allclose(logging.scores(obs), default.scores(obs))


def test_pick_experiment_runs_and_true_costs_never_break_the_budget():
    from recarena.pick import ESTIMATORS, run

    report = run(catalogs=1, sizes=[100], repeats=3, truth_runs=500, seed=0, workers=1)
    assert "## Budget 2× the logging policy's cost, 100 sessions" in report
    assert "## Budget 2.5× the logging policy's cost, 100 sessions" in report
    for e in ESTIMATORS:
        assert f"| {e} | point |" in report
        assert f"| {e} | 95% |" in report
        # With the true costs as the bound, the pick always fits the budget.
        rows = [line for line in report.splitlines() if line.startswith(f"| {e} | true cost |")]
        assert len(rows) == 2 and all(line.split("|")[3].strip() == "0 ± 0%" for line in rows)


def test_benchmark_json_holds_settings_and_every_run(tmp_path):
    import json

    from recarena.benchmark import run

    names = ["IPS", "SNIPS"]
    path = tmp_path / "results.json"
    report = run([40, 80], seeds=2, truth_runs=2000, budget_ratio=1.25, seed=7, workers=1, estimators=names, json_path=str(path))
    saved = json.loads(path.read_text(encoding="utf-8"))

    assert saved["experiment"] == "benchmark"
    assert saved["settings"] == {
        "sizes": [40, 80],
        "seeds": 2,
        "truth_runs": 2000,
        "budget_ratio": 1.25,
        "seed": 7,
        "estimators": names,
    }
    truths = {t["policy"]: t for t in saved["truths"]}
    assert len(truths) == 5
    assert saved["budget"] == pytest.approx(1.25 * truths["same as logging"]["cost"])
    # One record per target, size, repeat and estimator.
    keys = {(r["policy"], r["sessions"], r["repeat"], r["estimator"]) for r in saved["runs"]}
    assert keys == set(itertools.product(truths, [40, 80], [0, 1], names))
    assert len(saved["runs"]) == len(keys)
    for r in saved["runs"]:
        t = truths[r["policy"]]
        assert r["reward_error"] == pytest.approx(r["reward_estimate"] - t["reward"])
        assert r["estimated_within_budget"] == (r["cost_estimate"] <= saved["budget"])
        assert r["decision_correct"] == (r["estimated_within_budget"] == t["within_budget"])
    # The file is extra: the Markdown report is the same with and without it.
    assert report == run([40, 80], seeds=2, truth_runs=2000, budget_ratio=1.25, seed=7, workers=1, estimators=names)


def test_stress_json_holds_settings_and_every_run(tmp_path):
    import json

    from recarena.stress import BUDGET_MARGIN, SCENARIOS, budget_decisions_correct, run

    names = ["IPS", "SNIPS"]
    path = tmp_path / "results.json"
    report = run([40], catalogs=1, repeats=2, truth_runs=1000, seed=7, workers=1, estimators=names, json_path=str(path))
    saved = json.loads(path.read_text(encoding="utf-8"))

    assert saved["experiment"] == "stress"
    assert saved["settings"] == {
        "sizes": [40],
        "catalogs": 1,
        "repeats": 2,
        "truth_runs": 1000,
        "seed": 7,
        "estimators": names,
        "budget_margin": BUDGET_MARGIN,
    }
    worlds = {(s.hidden_appeal, s.sponsored_annoyance) for s in SCENARIOS}
    truths = {(t["hidden_appeal"], t["sponsored_annoyance"], t["catalog"], t["policy"]): t for t in saved["truths"]}
    assert len(truths) == len(worlds) * 5
    policies = {t["policy"] for t in saved["truths"]}
    keys = {(r["scenario"], r["catalog"], r["sessions"], r["repeat"], r["policy"], r["estimator"]) for r in saved["runs"]}
    assert keys == set(itertools.product([s.name for s in SCENARIOS], [0], [40], [0, 1], policies, names))
    assert len(saved["runs"]) == len(keys)
    by_name = {s.name: s for s in SCENARIOS}
    for r in saved["runs"]:
        s = by_name[r["scenario"]]
        t = truths[(s.hidden_appeal, s.sponsored_annoyance, r["catalog"], r["policy"])]
        assert r["reward_error_percent"] == pytest.approx(100 * (r["reward_estimate"] - t["reward"]) / t["reward"])
        assert r["budget_decisions_correct"] == budget_decisions_correct(r["cost_estimate"], t["cost"])
    assert report == run([40], catalogs=1, repeats=2, truth_runs=1000, seed=7, workers=1, estimators=names)


def test_json_writes_nan_and_infinity_as_null(tmp_path):
    import json

    from recarena.benchmark import write_json

    path = tmp_path / "results.json"
    write_json(str(path), {"runs": [{"reward_estimate": float("nan"), "cost_estimate": np.float64("inf"), "n": 3}], "x": (1.5, float("-inf"))})
    text = path.read_text(encoding="utf-8")
    assert "NaN" not in text and "Infinity" not in text
    data = json.loads(text)
    assert data == {"runs": [{"reward_estimate": None, "cost_estimate": None, "n": 3}], "x": [1.5, None]}


# ---------------------------------------------------------------------------
# Signals from the logs alone that might warn of a large error (issue #10)
# ---------------------------------------------------------------------------


def test_warning_signals_by_hand():
    from recarena.warning_signs import signals

    estimates = {"IPS": 1.0, "SNIPS": 1.2, "PDIS": 0.9, "SNPDIS": 1.1, "Direct": 0.9, "DR": 1.0}
    # Session weights 1, 1, 2, 0. Step means: (1 + 0.5 + 2 + 0) / 4 = 0.875, then 1.
    ratios = np.array([[1.0, 1.0], [0.5, 2.0], [2.0, 1.0], [0.0, 1.0]])
    s = signals(estimates, ratios, 3.0)
    assert s["gap"] == pytest.approx(0.2)  # |0.9 - 1.1| / 1.0
    assert s["spread"] == pytest.approx(0.3)  # (1.2 - 0.9) / median 1.0
    assert s["mean_weight"] == pytest.approx(1.0)
    assert s["lowest_step"] == pytest.approx(0.875)
    assert s["ess"] == pytest.approx(16 / (4 * 6))  # (sum w)^2 / (n sum w^2)
    assert s["max_share"] == pytest.approx(0.5)
    assert s["probe"] == 3.0


def test_auc_and_rates_by_hand():
    from recarena.warning_signs import auc, rates

    # Large cases score 0.35 and 0.8; others 0.1 and 0.4. Three of the four pairs are ordered right.
    assert auc(np.array([0.1, 0.4, 0.35, 0.8]), np.array([False, False, True, True])) == pytest.approx(0.75)
    assert auc(np.array([1.0, 1.0]), np.array([True, False])) == pytest.approx(0.5)  # A tie counts half.
    assert auc(np.array([3.0, 1.0, 2.0]), np.array([True, False, True])) == pytest.approx(1.0)
    assert np.isnan(auc(np.array([1.0, 2.0]), np.array([False, False])))
    rng = np.random.default_rng(3)
    scores = rng.integers(0, 4, 60).astype(float)
    large = rng.random(60) < 0.4
    pairs = [(a > b) + 0.5 * (a == b) for a in scores[large] for b in scores[~large]]
    assert auc(scores, large) == pytest.approx(np.mean(pairs))
    caught, false_alarm = rates(np.array([True, False, True, False]), np.array([True, True, False, False]))
    assert (caught, false_alarm) == (0.5, 0.5)


def test_auc_of_a_signal_independent_of_the_error_is_one_half():
    from recarena.warning_signs import auc, bootstrap_se

    rng = np.random.default_rng(10)
    n = 3000
    score = rng.normal(size=n)
    large = rng.random(n) < 0.3
    groups = np.repeat(np.arange(n // 3), 3)  # Three rows per dataset, as with near targets.
    value = auc(score, large)
    se = bootstrap_se(groups, lambda i: auc(score[i], large[i]), 200, np.random.default_rng(0))
    # The usual standard error of an AUC of 0.5 is about sqrt((1/k + 1/m) / 12).
    k = large.sum()
    assert se == pytest.approx(np.sqrt((1 / k + 1 / (n - k)) / 12), rel=0.25)
    assert abs(value - 0.5) < 3 * se
    # A signal that is the error itself ranks every large error first.
    assert auc(large + 0.1 * rng.random(n), large) == 1.0


def test_warning_signs_report_runs_and_is_reproducible():
    from recarena.warning_signs import run

    report = run([60], catalogs=1, repeats=2, truth_runs=500, seed=0, workers=1)
    assert "## AUC of each signal" in report
    assert "### SNPDIS" in report and "### Direct" in report
    assert "| ESS share of n (low warns) |" in report
    assert "| score test statistic above 7.81473 |" in report
    assert "fired on" in report and "of 10 datasets" in report
    assert report == run([60], catalogs=1, repeats=2, truth_runs=500, seed=0, workers=2)


def test_warning_signs_header_matches_costs_flag():
    from recarena.warning_signs import run

    with_costs = run(
        [60], catalogs=1, repeats=2, truth_runs=500, seed=0, workers=1, costs=True
    )
    assert "Rewards, then costs in the sections below." in with_costs
    assert "Rewards only." not in with_costs
    without_costs = run(
        [60], catalogs=1, repeats=2, truth_runs=500, seed=0, workers=1, costs=False
    )
    assert "Rewards only." in without_costs


def test_logistic_fit_recovers_known_coefficients():
    from recarena.warning_signs import fit_logistic

    rng = np.random.default_rng(11)
    n = 20_000
    x = rng.normal(2.0, 3.0, size=(n, 1))
    y = rng.random(n) < 1 / (1 + np.exp(-(-1.0 + 0.5 * x[:, 0])))
    score = fit_logistic(x, y, ridge=0.0)
    # On standardized features the true coefficients are (-1 + 0.5 * mean, 0.5 * sd).
    mean, sd = x.mean(), x.std()
    truth = np.array([-1.0 + 0.5 * mean, 0.5 * sd])
    z = np.column_stack([np.ones(n), (x[:, 0] - mean) / sd])
    p = 1 / (1 + np.exp(-z @ score.beta))
    se = np.sqrt(np.diag(np.linalg.inv((z * (p * (1 - p))[:, None]).T @ z)))
    assert np.all(np.abs(score.beta - truth) < 4 * se)
    # At the fitted coefficients the gradient of the log likelihood is zero.
    assert np.abs(z.T @ (p - y)).max() < 1e-6 * n
    # The scoring function is the fitted log odds.
    assert score(np.array([[mean]]))[0] == pytest.approx(score.beta[0])


def test_catching_threshold_by_hand():
    from recarena.warning_signs import catching_threshold

    scores = np.array([5.0, 1.0, 4.0, 2.0, 3.0, 9.0])
    large = np.array([True, True, True, True, True, False])
    # Warning at 2 or above catches 4 of the 5 large errors, the fewest that reach 80%.
    assert catching_threshold(scores, large, 0.8) == 2.0
    assert catching_threshold(scores, large, 1.0) == 1.0
    assert catching_threshold(scores, large, 0.2) == 5.0
    assert catching_threshold(scores, np.zeros(6, dtype=bool)) == float("inf")


def test_held_out_rules_never_see_the_world_they_are_scored_on():
    from recarena.warning_signs import held_out

    rng = np.random.default_rng(12)
    n = 400
    worlds = np.repeat(np.arange(4), n // 4)
    x = rng.normal(size=(n, 3))
    large = rng.random(n) < 1 / (1 + np.exp(-x[:, 0]))
    flipped = large.copy()
    flipped[worlds == 0] = ~flipped[worlds == 0]
    for combined, features in ((True, x), (False, x[:, 0])):
        score, warn = held_out(features, large, worlds, combined)
        score2, warn2 = held_out(features, flipped, worlds, combined)
        # Changing world 0's outcomes leaves its held-out scores and warnings alone...
        assert np.array_equal(score[worlds == 0], score2[worlds == 0])
        assert np.array_equal(warn[worlds == 0], warn2[worlds == 0])
        # ...but changes the rules tuned on it for the other worlds.
        assert not np.array_equal(warn[worlds != 0], warn2[worlds != 0])


def test_within_world_auc_ignores_a_signal_that_only_tells_worlds_apart():
    from recarena.warning_signs import auc, within_world_auc

    rng = np.random.default_rng(13)
    worlds = np.repeat(np.arange(4), 500)
    # Large errors are more common in later worlds, and the signal is just the world.
    large = rng.random(len(worlds)) < 0.2 + 0.2 * worlds
    signal = worlds.astype(float)
    assert auc(signal, large) > 0.65
    assert within_world_auc(signal, large, worlds) == 0.5


def test_cost_estimates_leave_the_reward_results_unchanged():
    from recarena.stress import SCENARIOS
    from recarena.warning_signs import estimate_job

    seed = np.random.SeedSequence(5)
    _, rewards_only = estimate_job((SCENARIOS[2], 0, 80, seed))
    _, with_costs = estimate_job((SCENARIOS[2], 0, 80, seed, True))
    for p, (estimates, sig) in rewards_only.items():
        assert with_costs[p][0] == estimates and with_costs[p][1] == sig
        assert set(with_costs[p][2]) == set(estimates)
        assert with_costs[p][3]["mean_weight"] == sig["mean_weight"]


def test_warning_signs_costs_and_held_out_sections_extend_the_report():
    from recarena.warning_signs import run

    base = run([60], catalogs=1, repeats=2, truth_runs=500, seed=0, workers=1)
    full = run([60], catalogs=1, repeats=2, truth_runs=500, seed=0, workers=1, costs=True, held_out_worlds=True)
    assert full.replace("Rewards, then costs in the sections below. ", "Rewards only. ", 1).startswith(base)
    assert "## Costs" in full and "### AUC for DR's cost" in full
    assert "## Held-out worlds (rewards, far targets)" in full and "## Held-out worlds (costs, far targets)" in full
    assert "| combined, held out |" in full and "| appeal 1, annoyance 0.3 |" in full


def test_warning_signs_summary_only_quotes_numbers_from_the_generated_reports():
    # results/warning_signs_summary.md is written by hand; every AUC-style number in it
    # (with its standard error when one is given) must appear in a generated report.
    import re
    from pathlib import Path

    results = Path(__file__).resolve().parents[1] / "results"
    summary = (results / "warning_signs_summary.md").read_text(encoding="utf-8")
    sources = "\n".join(
        (results / name).read_text(encoding="utf-8") for name in ("warning_signs.md", "warning_signs_first_run.md")
    )
    quoted = re.findall(r"\d\.\d\d(?: ± \d\.\d\d)?", summary)
    assert len(quoted) > 50
    missing = sorted({number for number in quoted if number not in sources})
    assert not missing, missing
