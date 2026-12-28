import itertools
from dataclasses import replace

import numpy as np
import pytest

from recarena import BatchSimulator, CascadeUsers, Catalog, ChoiceUsers, SimConfig, SlateRecEnv, SoftmaxPolicy, collect, true_value
from recarena.estimators import importance_ratios, pdis
from recarena.independent_ips_bias import draw

SMALL = SimConfig(n_items=4, n_topics=2, slate_size=2, horizon=1, catalog_seed=3, fixed_interest=(0.7, 0.3))
SHORT = SimConfig(n_items=8, n_topics=3, slate_size=2, horizon=3, catalog_seed=5)


# For each setting: active steps, clicks, and the sums of rewards, costs and observations.
GOLDEN = [
    ({}, [4227, 801, 410.5192100990995, 728.3333333333333, 12516.103564892872]),
    (
        dict(hidden_appeal=1.0, sponsored_annoyance=0.3, slate_size=5),
        [3614, 879, 435.99871755262626, 642.2, 12604.194190709968],
    ),
]


def click_chances(config, catalog):
    """Each item's click chance for the fixed interest, without the simulator."""
    interest = np.asarray(config.fixed_interest)
    return 1.0 / (1.0 + np.exp(-(config.click_slope * catalog.topics @ interest + config.click_offset)))


def choice_chances(config, click, slate):
    """Chance that ``ChoiceUsers`` pick each slot, by hand."""
    odds = [click[item] / (1.0 - click[item]) * config.examine_decay**slot for slot, item in enumerate(slate)]
    return [o / (1.0 + sum(odds)) for o in odds]


def test_default_users_give_the_same_logs_as_before_user_models():
    # Totals from the code before user models existed (4cc5b7b), for the same seeds.
    for extra, expected in GOLDEN:
        config = replace(SimConfig(), **extra)
        catalog = Catalog.generate(config)
        data = collect(config, catalog, SoftmaxPolicy(catalog, "logging"), 500, np.random.default_rng(7))
        assert [int(data.active.sum()), int((data.rewards > 0).sum())] == expected[:2]
        np.testing.assert_allclose([data.rewards.sum(), data.costs.sum(), data.obs.sum()], expected[2:], rtol=1e-10)


def test_choice_users_match_hand_calculated_click_shares_and_value():
    config = replace(SMALL, user_model=ChoiceUsers())
    catalog = Catalog.generate(config)
    click = click_chances(config, catalog)
    n = 200_000
    for seed, slate in enumerate([(0, 1), (3, 2)]):
        sim = BatchSimulator(config, catalog, n, np.random.default_rng(seed))
        sim.reset()
        sim.step(np.tile(slate, (n, 1)))
        for slot, p in enumerate(choice_chances(config, click, slate)):
            share = np.mean(sim.last_slot_rewards[:, slot] > 0)
            assert abs(share - p) < 4 * np.sqrt(p * (1 - p) / n)

    policy = SoftmaxPolicy(catalog, "p")
    exact = 0.0
    for slate in itertools.permutations(range(config.n_items), config.slate_size):
        p = np.exp(policy.log_prob(np.zeros((1, config.n_topics + 2)), np.array([slate])))[0]
        exact += p * np.dot(choice_chances(config, click, slate), catalog.quality[list(slate)])
    truth = true_value(config, catalog, policy, n, np.random.default_rng(2))
    assert abs(truth.reward - exact) < 4 * truth.reward_stderr


def test_lower_items_draw_clicks_from_the_first_only_for_choice_users():
    # The difference that breaks CascadePDIS's assumption.
    catalog = Catalog.generate(SMALL)
    worst, middle, best = np.argsort(click_chances(SMALL, catalog))[[0, 1, -1]]
    n = 200_000

    def first_slot_clicks(model, second, seed):
        sim = BatchSimulator(replace(SMALL, user_model=model), catalog, n, np.random.default_rng(seed))
        sim.reset()
        sim.step(np.tile([middle, second], (n, 1)))
        return np.mean(sim.last_slot_rewards[:, 0] > 0)

    for model, drawn_away in [(CascadeUsers(), False), (ChoiceUsers(), True)]:
        with_worst, with_best = first_slot_clicks(model, worst, 10), first_slot_clicks(model, best, 11)
        stderr = np.sqrt((with_worst * (1 - with_worst) + with_best * (1 - with_best)) / n)
        assert (with_worst - with_best > 4 * stderr) == drawn_away
        assert drawn_away or abs(with_worst - with_best) < 4 * stderr


def test_choice_users_never_click_repeats_or_after_leaving():
    config = replace(SimConfig(), user_model=ChoiceUsers())
    catalog = Catalog.generate(config)
    sim = BatchSimulator(config, catalog, 5000, np.random.default_rng(3))
    sim.reset()
    slates = np.tile([4, 4, 9], (5000, 1))
    left = 0
    for _ in range(config.horizon):
        gone = ~sim.alive
        left += gone.sum()
        sim.step(slates)
        assert np.all(sim.last_slot_rewards[:, 1] == 0)
        assert np.all(sim.last_slot_rewards[gone] == 0)
        assert np.all((sim.last_slot_rewards > 0).sum(axis=1) <= 1)
    assert left > 0


def test_pdis_recovers_the_true_value_with_choice_users():
    config = replace(SHORT, user_model=ChoiceUsers())
    catalog = Catalog.generate(config)
    behavior = SoftmaxPolicy(catalog, "logging")
    target = SoftmaxPolicy(catalog, "target", history_weight=1.5, quality_weight=1.2)
    data = collect(config, catalog, behavior, 100_000, np.random.default_rng(4))
    ratios = importance_ratios(data, target)
    scores = (np.cumprod(ratios, axis=1) * data.rewards).sum(axis=1)
    truth = true_value(config, catalog, target, 200_000, np.random.default_rng(5))
    stderr = np.hypot(scores.std() / np.sqrt(data.n), truth.reward_stderr)
    estimate = pdis(data, data.rewards, ratios)
    assert estimate == pytest.approx(scores.mean())
    assert abs(estimate - truth.reward) < 4 * stderr


class StuckUsers(CascadeUsers):
    """Never tire, never change their minds, never leave."""

    def update(self, sim, slates, clicked_item):
        pass

    def leave_chance(self, sim, clicked, sponsored_share):
        return np.zeros(len(clicked))


def test_a_custom_model_can_change_interests_and_leaving():
    config = replace(SHORT, horizon=15, user_model=StuckUsers())
    catalog = Catalog.generate(config)
    data = collect(config, catalog, SoftmaxPolicy(catalog, "p"), 500, np.random.default_rng(6))
    assert data.active.all()
    sim = BatchSimulator(config, catalog, 500, np.random.default_rng(6))
    sim.reset()
    before = sim.interest.copy()
    sim.step(np.tile([0, 1], (500, 1)))
    assert np.array_equal(sim.interest, before) and not sim.fatigue.any()

    env = SlateRecEnv(config)
    env.reset(seed=0)
    ends = [env.step(np.array([0, 1]))[2] for _ in range(config.horizon)]
    assert ends == [False] * (config.horizon - 1) + [True]


@pytest.mark.parametrize("bad", [2, -2, 0.0, "repeat", "left", "shape"])
def test_impossible_clicks_are_refused(bad):
    class Bad(CascadeUsers):
        def choose(self, sim, slates, repeated):
            if bad == "shape":
                return np.array([0])
            return np.full(len(slates), {"repeat": 1, "left": 0}.get(bad, bad))

    config = replace(SHORT, user_model=Bad())
    sim = BatchSimulator(config, Catalog.generate(config), 3, np.random.default_rng(0))
    sim.reset()
    if bad == "left":
        sim.alive[0] = False
    slates = np.tile([0, 0] if bad == "repeat" else [0, 1], (3, 1))
    with pytest.raises(ValueError, match="user_model.choose"):
        sim.step(slates)


@pytest.mark.parametrize("chance", [-0.1, 1.1, np.nan])
def test_impossible_leave_chances_are_refused(chance):
    class Bad(CascadeUsers):
        def leave_chance(self, sim, clicked, sponsored_share):
            return np.full(len(clicked), chance)

    config = replace(SHORT, user_model=Bad())
    sim = BatchSimulator(config, Catalog.generate(config), 3, np.random.default_rng(0))
    sim.reset()
    with pytest.raises(ValueError, match="user_model.leave_chance"):
        sim.step(np.tile([0, 1], (3, 1)))


def test_the_bias_calculation_refuses_other_user_models():
    config = replace(SMALL, user_model=ChoiceUsers())
    catalog = Catalog.generate(config)
    with pytest.raises(ValueError, match="CascadeUsers"):
        draw(config, catalog, [SoftmaxPolicy(catalog, "p")], 10, np.random.default_rng(0))
