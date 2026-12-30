import numpy as np
import pytest

from recarena import snpdis_widths as sw
from recarena.data import TrueValue
from recarena.intervals import Z, SessionStats, bootstrap_counts


def make_rows(errors, variance=1.0, n=101, **extra):
    """Rows with truth 1, and a usual standard error of sqrt(variance / 100)."""
    rows = np.zeros((len(errors), len(sw.COLUMNS)))
    col = sw.COLUMNS.index
    rows[:, col("value")] = 1 + np.asarray(errors)
    rows[:, col("truth")] = 1
    rows[:, col("n")] = n
    rows[:, col("variance")] = variance
    rows[:, col("tail_count")] = 1
    for name, value in extra.items():
        rows[:, col(name)] = value
    return rows


def test_tail_second_moment():
    """By hand at index 0, by numerical integration elsewhere, and continuous where the variance becomes infinite."""
    assert sw.tail_second_moment(0.0, 4.0) == pytest.approx(0.75)  # the integral of 1 from 1/4 to 1
    assert sw.tail_second_moment(0.5, 4.0) == pytest.approx(np.log(4))
    assert sw.tail_second_moment(0.5 + 1e-7, 4.0) == pytest.approx(np.log(4), rel=1e-5)
    edges = np.linspace(0.05, 1, 200_001)
    u = (edges[1:] + edges[:-1]) / 2
    for index in (0.3, 0.8):
        assert sw.tail_second_moment(index, 20.0) == pytest.approx(np.sum(u ** (-2 * index)) * (edges[1] - edges[0]), rel=1e-6)


def test_tail_fit_recovers_a_pareto_index():
    rng = np.random.default_rng(52)
    x = rng.random(40_000) ** -0.4 * rng.choice([-1, 1], 40_000)
    rest, threshold, m, index = sw.tail_fit(x)
    assert m == 600 and np.sum(np.abs(x) > threshold) == m
    assert rest == pytest.approx(np.sum(x[np.abs(x) <= threshold] ** 2))
    assert abs(index - 0.4) < 4 * 0.4 / np.sqrt(m)  # the standard error of Hill's estimate


def test_weights_only_se():
    """Equal weights give the usual standard error. Moving a large weight to a better outcome changes nothing."""
    rng = np.random.default_rng(0)
    values = rng.random((50, 3))
    ones = np.ones_like(values)
    equal = SessionStats(values, ones)
    assert sw.weights_only_se(equal, values) == pytest.approx(equal.standard_error())

    values = np.array([[1.0], [0.0], [0.0], [1.0]])
    for weights in ([[3.0], [1.0], [1.0], [1.0]], [[1.0], [3.0], [1.0], [1.0]]):
        w = np.array(weights)
        # variance 1/4, normalized weights 2, 2/3, 2/3, 2/3 with squares summing to 16/3, over n (n - 1) = 12
        assert sw.weights_only_se(SessionStats(w * values, w), values) == pytest.approx(np.sqrt(16 / 3 / 4 / 12))


def test_standard_errors_by_hand():
    rows = make_rows([0.0], variance=4.0, variance_se=0.5, weights_se=0.3, rest=202.0, threshold=2.0, tail_count=10, tail_index=0.5)
    assert sw.standard_error(rows, "scaled", 3) == pytest.approx([0.6])
    assert sw.standard_error(rows, "weights only", 3) == pytest.approx([0.9])
    assert sw.standard_error(rows, "variance bound", 10) == pytest.approx([0.3])
    assert sw.standard_error(rows, "tail", 100) == pytest.approx([np.sqrt((202 + 40 * np.log(1000)) / 101 / 100)])
    assert sw.standard_error(rows, "tail", 0) == pytest.approx([0.2])  # never below the usual one


@pytest.mark.parametrize("method", sw.TUNED)
def test_widths_grow_with_the_constant(method):
    rows = make_rows([0.0], variance_se=0.5, weights_se=0.3, rest=50.0, threshold=2.0, tail_count=10, tail_index=0.7)
    widths = [sw.standard_error(rows, method, c)[0] for c in sw.GRID]
    assert np.all(np.diff(widths) >= 0) and widths[-1] > widths[0]


def test_choose_constant():
    """19 of 20 errors are 0.3 and one is huge, so the smallest constant covering 95% has to cover 0.3."""
    c, reached = sw.choose_constant(make_rows([0.3] * 19 + [1e9]), "scaled")
    assert reached and c * Z * 0.1 >= 0.3
    assert sw.GRID[np.flatnonzero(sw.GRID == c)[0] - 1] * Z * 0.1 < 0.3
    assert sw.choose_constant(make_rows([1e9] * 20), "scaled") == (sw.GRID[-1], False)


def test_held_out_world_does_not_choose_its_own_constant():
    """World 1 is far harder than world 0. Its constant comes from world 0, so it is missed, and the reverse."""
    rows = np.vstack([make_rows([0.2] * 20), make_rows([2.0] * 20)])
    world, far = np.repeat([0, 1], 20), np.ones(40, dtype=bool)
    ends, chosen = sw.held_out(rows, world, far)
    low, high = ends["scaled"]
    hit = (low <= 1) & (1 <= high)
    assert hit[:20].all() and not hit[20:].any()
    assert chosen["scaled"][0][0] > 5 * chosen["scaled"][1][0]
    # Near targets have no say in the constant.
    far[:10] = False
    rows[:10, 0] = 1e6
    assert sw.held_out(rows, world, far)[1]["scaled"] == chosen["scaled"]


def test_cluster_se():
    hit = np.array([1.0, 0.0, 1.0, 1.0, 0.0, 0.0])
    assert sw.cluster_se(hit, np.arange(6)) == pytest.approx(hit.std(ddof=1) / np.sqrt(6))
    copied = np.repeat(hit, 2)
    assert sw.cluster_se(copied, np.repeat(np.arange(6), 2)) == pytest.approx(sw.cluster_se(hit, np.arange(6)))


def test_within_correlation():
    """Perfectly related inside each group, though the groups themselves go the other way."""
    x, y = np.array([0.0, 1.0, 10.0, 11.0]), np.array([10.0, 11.0, 0.0, 1.0])
    assert sw.within_correlation(x, y, np.array([1, 1, 2, 2])) == pytest.approx(1)
    assert np.corrcoef(x, y)[0, 1] < 0


def test_summary_matches_the_normal_interval():
    rng = np.random.default_rng(1)
    values, weights = rng.random((40, 2)), rng.exponential(size=(40, 2))
    stats = SessionStats(weights * values, weights)
    row = np.array([sw.summary(stats, values, 1.0, bootstrap_counts(40, 20, rng))])
    half = Z * stats.standard_error()
    assert np.concatenate(sw.bounds(row, "normal")) == pytest.approx([stats.value() - half, stats.value() + half])


def test_small_run_is_reproducible():
    truths = {(w, 0, p): TrueValue(0.8, 0, 1.5, 0) for w in sw.worlds() for p in
              ("same as logging", "slightly different", "more personalized", "pushes sponsored", "much greedier")}
    first, second = (sw.simulate([60], 1, 2, 10, truths, 3, 1) for _ in range(2))
    assert first["rows"].shape == (4 * 2 * 5 * 2, len(sw.COLUMNS))
    assert np.array_equal(first["rows"], second["rows"])
    assert first["far"].sum() == 4 * 2 * 2 * 2
    report = sw.render(first, "setup")
    assert "nan" not in report and "0.5 (infinite variance)" in report
