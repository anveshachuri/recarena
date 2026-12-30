import numpy as np

from recarena.intervals import SessionStats
from recarena.truncation import crossing_step, lower_median, pick_k, prefix_estimates, run, step_signals


def test_step_signals_match_hand_calculation():
    ratios = np.array([[2.0, 0.5], [1.0, 2.0], [0.5, 1.0]])
    # Cumulative weights [[2, 1], [1, 2], [0.5, 0.5]].
    signals = step_signals(ratios)
    assert np.allclose(signals["mean weight"], [3.5 / 3, 3.5 / 3])
    ess = 3.5**2 / np.array([4 + 1 + 0.25, 1 + 4 + 0.25])
    assert np.allclose(signals["ESS"], ess)
    assert np.allclose(signals["ESS share"], ess / 3)
    assert np.allclose(signals["largest share"], [2 / 3.5, 2 / 3.5])


def test_equal_weights_give_full_effective_sample():
    signals = step_signals(np.ones((40, 5)))
    assert np.allclose(signals["ESS share"], 1.0)
    assert np.allclose(signals["ESS"], 40.0)
    assert np.allclose(signals["largest share"], 1 / 40)


def test_pick_k_keeps_the_steps_before_the_first_crossing():
    signal = np.array([1.0, 0.95, 0.85, 0.95, 0.7])
    assert crossing_step(signal, 0.9, below=True) == 3
    assert pick_k(signal, 0.9, below=True) == 2
    # A crossing at the first step still keeps one step, and no crossing keeps them all.
    assert pick_k(np.array([0.5, 1.0]), 0.9, below=True) == 1
    assert crossing_step(np.ones(4), 0.9, below=True) is None
    assert pick_k(np.ones(4), 0.9, below=True) == 4
    # Signals that are bad when large.
    assert pick_k(np.array([0.01, 0.02, 0.2]), 0.05, below=False) == 2


def test_prefix_estimates_match_session_stats_for_every_k():
    rng = np.random.default_rng(43)
    values = rng.random((60, 5))
    ratios = rng.lognormal(0.0, 0.6, (60, 5))
    weights = np.cumprod(ratios, axis=1)
    for normalized in (False, True):
        value, se = prefix_estimates(values, ratios, normalized)
        for k in range(1, 6):
            if normalized:
                stats = SessionStats(weights[:, :k] * values[:, :k], weights[:, :k])
            else:
                stats = SessionStats(np.sum(weights[:, :k] * values[:, :k], axis=1))
            assert np.isclose(value[k - 1], stats.value())
            assert np.isclose(se[k - 1], stats.standard_error())


def test_lower_median_is_one_of_the_values():
    assert lower_median([3, 1, 4, 2]) == 2
    assert lower_median([5, 1, 3]) == 3


def test_truncation_experiment_runs_and_reports_far_targets():
    report = run(catalogs=1, sizes=[100], repeats=3, truth_runs=500, seed=0, workers=1)
    assert "## Where each signal crosses, against where the error takes off" in report
    assert "## Coverage when the logs pick k, against k fixed in advance (far targets)" in report
    assert "| default + 10% uniform | 100 | much greedier | ESS < 100 |" in report
    assert "| default | 100 | pushes sponsored | whole session | 20 |" in report
