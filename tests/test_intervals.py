import numpy as np
import pytest

from recarena.benchmark import target_policies
from recarena.data import collect
from recarena.estimators import EstimationTask, estimate_all_detailed
from recarena.intervals import (
    INTERVAL_ESTIMATORS,
    SessionStats,
    bootstrap_counts,
    empirical_bernstein,
    intervals,
    session_stats,
)
from recarena.policies import SoftmaxPolicy
from recarena.simulator import Catalog, SimConfig


@pytest.fixture(scope="module")
def logged():
    config = SimConfig()
    catalog = Catalog.generate(config)
    data = collect(config, catalog, SoftmaxPolicy(catalog, "logging"), 400, np.random.default_rng(0))
    return config, catalog, data


def test_session_stats_match_the_estimators(logged):
    """Same value and same influence values as estimate_all_detailed, for every estimator and kind."""
    config, catalog, data = logged
    target = target_policies(catalog)[3]
    for values in (data.rewards, data.costs):
        expected = estimate_all_detailed(data, values, target, config.examine_decay, np.random.default_rng(1))
        task = EstimationTask(data, values, target, config.examine_decay, np.random.default_rng(1))
        task.model_scores()
        for e in INTERVAL_ESTIMATORS:
            stats = session_stats(task, e)
            assert stats.value() == pytest.approx(expected[e].value, rel=1e-10)
            assert stats.influence() == pytest.approx(expected[e].influence, rel=1e-8, abs=1e-12)
            assert stats.standard_error() == pytest.approx(expected[e].standard_error(), rel=1e-10)


def test_bootstrap_counts_draw_n_sessions():
    counts = bootstrap_counts(50, 200, np.random.default_rng(0))
    assert counts.shape == (200, 50)
    assert np.all(counts.sum(axis=1) == 50)
    # each session is drawn once per resample on average
    assert counts.mean() == pytest.approx(1.0)


def test_resampled_values_match_direct_resampling():
    """The count-matrix shortcut gives the same estimate as resampling the rows themselves."""
    rng = np.random.default_rng(3)
    w = rng.lognormal(0, 1, size=(30, 4))
    v = rng.normal(1, 1, size=(30, 4))
    stats = SessionStats(w * v, w)
    counts = bootstrap_counts(30, 5, rng)
    from recarena.intervals import _resampled

    values, ses = _resampled(stats, counts)
    for b in range(5):
        rows = np.repeat(np.arange(30), counts[b].astype(int))
        again = SessionStats((w * v)[rows], w[rows])
        assert values[b] == pytest.approx(again.value())
        assert ses[b] == pytest.approx(again.standard_error())


def test_bernstein_matches_formula():
    x = np.array([0.0, 1.0, 0.5, 0.25])
    lo, hi = empirical_bernstein(x, 0.05)
    half = np.sqrt(2 * x.var(ddof=1) * np.log(80) / 4) + 7 * np.log(80) / 9
    assert (lo, hi) == pytest.approx((x.mean() - half, x.mean() + half))


def _coverage(make, truth, reps=600, n=200, resamples=300, seed=0):
    rng = np.random.default_rng(seed)
    hits: dict[str, list[bool]] = {}
    for _ in range(reps):
        stats = make(rng, n)
        for m, (lo, hi) in intervals(stats, bootstrap_counts(n, resamples, rng)).items():
            hits.setdefault(m, []).append(lo <= truth <= hi)
    return {m: float(np.mean(h)) for m, h in hits.items()}


def test_known_coverage_for_a_plain_mean():
    """Normal scores with a known mean: the three approximate intervals cover about 95%, Bernstein more."""
    cov = _coverage(lambda rng, n: SessionStats(rng.normal(2.0, 1.0, n)), truth=2.0)
    se = np.sqrt(0.95 * 0.05 / 600)
    for m in ("normal", "percentile", "studentized"):
        assert abs(cov[m] - 0.95) < 4 * se, (m, cov[m])
    assert cov["bernstein"] >= 0.99


def test_known_coverage_for_a_ratio_of_means():
    """Weights independent of values: E[wv] / E[w] = E[v] = 1, and the delta method covers about 95%."""

    def make(rng, n):
        w = rng.exponential(1.0, n)
        v = rng.normal(1.0, 1.0, n)
        return SessionStats(w * v, w)

    cov = _coverage(make, truth=1.0)
    se = np.sqrt(0.95 * 0.05 / 600)
    for m in ("normal", "percentile", "studentized"):
        assert abs(cov[m] - 0.95) < 4 * se, (m, cov[m])
    assert "bernstein" not in cov


def test_heavy_tails_under_cover():
    """A planted failure the study is about: with rare huge weights the normal interval misses far more than 5%."""

    def make(rng, n):
        # weight 1000 with chance 1/2000, else about 1/2: mean weight 1, mean score 1
        rare = rng.random(n) < 1 / 2000
        return SessionStats(np.where(rare, 1000.0, 0.5 / (1 - 1 / 2000)))

    cov = _coverage(make, truth=1.0, reps=400, resamples=100)
    assert cov["normal"] < 0.6


def test_split_run_matches_one_run(tmp_path, monkeypatch):
    """Running the parts one at a time (as the CI matrix does) gives the same summary as one run."""
    import recarena.coverage as cov

    args = dict(sizes=[60], catalogs=1, repeats=3, truth_runs=2000, resamples=40, seed=3, workers=1, dr_repeats=1)
    whole = tmp_path / "whole"
    report = cov.run(output_dir=str(whole), **args)

    monkeypatch.setattr(cov, "PART_SIZE", 2)
    monkeypatch.setattr(cov, "TRUTH_PART_SIZE", 7)
    split = tmp_path / "split"
    truth_parts, parts = cov.plan(args["sizes"], 1, 3, 2000, 40, 3, 1, args["sizes"])
    assert len(parts) > len(cov.worlds())  # the blocks really were split
    with pytest.raises(FileNotFoundError):
        cov.run(output_dir=str(split), no_compute=True, **args)
    for i in range(len(truth_parts)):
        assert cov.run(output_dir=str(split), truth_part=i, **args) is None
    for i in range(len(parts)):
        assert cov.run(output_dir=str(split), part=i, **args) is None
    assert cov.run(output_dir=str(split), no_compute=True, **args) == report
    assert (split / "summary.csv").read_text() == (whole / "summary.csv").read_text()


def test_ess_interval_hand_calculation():
    """Jeunen et al. (2024): ESS = sum |w r| / max |w r|, N~ = 1 + N (ESS - 1) / ESS, N -> N~."""
    from recarena.intervals import Z, ess_interval, ess_sample_size

    stats = SessionStats(np.array([1.0, 1.0, 2.0]), session_weighted=True)
    assert ess_sample_size(stats) == pytest.approx(2.5)  # ESS = 4 / 2 = 2
    lo, hi = ess_interval(stats)
    half = Z * np.sqrt((2 / 3) / (2.5 * 1.5))  # influence values -1/3, -1/3, 2/3
    assert (lo, hi) == pytest.approx((4 / 3 - half, 4 / 3 + half))
    # equal terms: ESS = N, so it is the normal interval
    equal = SessionStats(np.full(50, 0.7) + np.r_[0.0, 1e-12 * np.ones(49)], session_weighted=True)
    assert ess_interval(equal) == pytest.approx(intervals(equal)["normal"], rel=1e-6)
    # one session holds all the weight: ESS = 1 and the interval is infinite
    assert ess_interval(SessionStats(np.r_[3.0, np.zeros(9)], session_weighted=True)) == (-np.inf, np.inf)


def test_ess_interval_only_for_ips_and_snips(logged):
    config, catalog, data = logged
    task = EstimationTask(data, data.rewards, target_policies(catalog)[3], config.examine_decay, np.random.default_rng(1))
    for e in INTERVAL_ESTIMATORS:
        assert ("ess" in intervals(session_stats(task, e))) == (e in ("IPS", "SNIPS"))


def test_summary_counts_infinite_intervals_as_covering():
    from recarena.coverage import summarize
    from recarena.intervals import METHODS

    nan = float("nan")
    j = METHODS.index("ess")
    def row(lo, hi):
        bounds = [nan] * (2 * len(METHODS))
        bounds[0:2] = [0.9, 1.1]  # normal
        bounds[2 * j : 2 * j + 2] = [lo, hi]
        return (1.0, 1.0, *bounds)
    groups = {((0.0, 0.0), "none", 100, "much greedier", "reward", "IPS"): [row(-np.inf, np.inf), row(1.2, 1.3)]}
    ess = next(s for s in summarize(groups) if s["method"] == "ess")
    assert ess["datasets"] == 2 and ess["coverage"] == 0.5 and ess["wide_share"] == 0.5
