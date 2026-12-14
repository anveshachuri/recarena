import csv

import numpy as np
import pytest

from recarena import coverage
from recarena.intervals import Z
from recarena.snpdis_bias import bias_and_spread, coverage_parts, error_se_correlation, load, rate, rates, render


def test_rate_recovers_a_power_law():
    sizes = [1000, 5000, 20000]
    assert rate(sizes, [-3 / n for n in sizes]) == pytest.approx(-1)
    assert rate(sizes, [0.2 * n**-0.25 for n in sizes]) == pytest.approx(-0.25)


def test_bias_and_spread_by_hand():
    """Two catalogs with different average errors: the gap between them must not count as spread."""
    a = np.array([[-0.1, 0.1], [0.1, 0.3]])
    b = np.array([[0.9, 0.2], [1.1, 0.4]])
    bias, bias_se, spread, reported = bias_and_spread([a, b])
    variance = 0.02  # of each catalog's two errors, with ddof=1
    assert bias == pytest.approx(0.5)
    assert bias_se == pytest.approx(np.sqrt(2 * variance / 2) / 2)
    assert spread == pytest.approx(np.sqrt(variance))
    assert reported == pytest.approx(0.25)


def test_coverage_parts_by_hand():
    """Errors -3, -1, 1 and -1 (mean -1, standard deviation sqrt(8/3)) with standard error 0.6."""
    c = np.column_stack([[-3.0, -1.0, 1.0, -1.0], [0.6] * 4])
    # 1.96 * 0.6 = 1.18 covers errors of size 1; after centering the errors are -2, 0, 2, 0.
    # 1.96 * sqrt(8/3) = 3.20 covers everything.
    assert coverage_parts([c]) == pytest.approx((0.75, 0.5, 1.0, 1.0))
    assert coverage_parts([c, np.column_stack([np.full(4, 5.0), np.full(4, 6.0)])])[0] == pytest.approx(0.875)


def test_normal_errors_shrinking_like_root_n():
    """With honest intervals and no bias, spread and standard error shrink at -0.5 and nothing needs correcting."""
    rng = np.random.default_rng(35)
    sizes = [100, 400, 1600]
    cells = {n: [np.column_stack([rng.normal(0, n**-0.5, 4000), np.full(4000, n**-0.5)]) for _ in range(2)] for n in sizes}
    fits = rates(cells, 200, rng)
    assert abs(fits[1, 0] + 0.5) < 4 * fits[1, 1]
    assert fits[2] == pytest.approx([-0.5, 0], abs=1e-9)
    for share in coverage_parts(cells[400]):
        assert abs(share - 0.95) < 4 * np.sqrt(0.95 * 0.05 / 8000)


def test_error_se_correlation():
    low_is_narrow = np.array([[-1.0, 0.1], [0.0, 0.2], [1.0, 0.3]])
    assert error_se_correlation([low_is_narrow]) == pytest.approx(1)
    assert error_se_correlation([low_is_narrow, low_is_narrow * [-1, 1]]) == pytest.approx(0)


def test_load_matches_the_coverage_run(tmp_path, monkeypatch):
    """Errors, standard errors and coverage read back from saved parts agree with the run's own summary."""
    monkeypatch.setattr(coverage, "worlds", lambda: [(0.0, 0.0)])
    args = ([60, 120], 2, 6, 2000, 10, 3, 1, str(tmp_path))
    coverage.run(*args, dr_repeats=0)
    config, cells, worst_truth = load(str(tmp_path))
    assert config["sizes"] == [60, 120] and 0 < worst_truth < 0.2
    with open(tmp_path / "summary.csv", newline="", encoding="utf-8") as f:
        summary = [r for r in csv.DictReader(f) if r["estimator"] == "SNPDIS" and r["method"] == "normal"]
    assert len(summary) == 5 * 2 * 2
    for r in summary:
        catalogs = cells[((0.0, 0.0), r["policy"], r["kind"])][int(r["n"])]
        assert [len(c) for c in catalogs] == [6, 6]
        assert coverage_parts(catalogs)[0] == pytest.approx(float(r["coverage"]))
        errors, ses = np.concatenate(catalogs).T
        assert np.sqrt(np.mean(errors**2)) == pytest.approx(float(r["rmse"]))
        assert np.mean(2 * Z * ses) == pytest.approx(float(r["mean_width"]))
    report = render(config, cells, worst_truth, 20, 0)
    assert "2 catalogs and 6 logged datasets" in report and "so 12 per cell" in report
    assert "nan" not in report
