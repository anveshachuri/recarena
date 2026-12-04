"""Confidence intervals for off-policy estimates (issue #14).

Every interval here is built from per-session statistics, so it costs no refitting. An
estimate is written as a sum of ratios of means,

    value = sum_k mean(numerator[:, k]) / mean(denominator[:, k]),

with no denominator (a plain mean) for IPS, PDIS and DR. SNIPS has one ratio, and SNPDIS
has one per step. ``SessionStats`` holds those columns.

Methods:

- ``normal``: value +/- 1.96 standard errors from the influence values. For the plain means
  that is the usual central limit interval; for the self-normalized estimators it is the
  delta method.
- ``percentile``: resample sessions with replacement and take the 2.5% and 97.5% points of
  the resampled estimates.
- ``studentized``: bootstrap-t. Each resample's estimate is divided by its own delta
  method standard error, and the interval uses the quantiles of that t statistic.
- ``bernstein``: the empirical Bernstein bound of Maurer and Pontil (2009), for plain means
  only. It needs the range of a session's score, and the true range is unknown here, so it
  uses the range seen in the logs. That makes it a heuristic, not a guarantee: it can still
  miss when the largest weights were never logged.
- ``ess``: the effective sample size correction of Jeunen et al. (RecSys 2024, Section 4),
  for IPS and SNIPS only, which are the estimators it was proposed for. It computes the
  reward-dependent l-infinity effective sample size ESS = sum_i |w_i r_i| / max_i |w_i r_i|
  (their eq. 16), sets N~ = 1 + N (ESS - 1) / ESS (eq. 11), and uses N~ in place of N in
  the normal interval (eq. 12): value +/- 1.96 sqrt(sum_i infl_i^2 / (N~ (N~ - 1))). When
  ESS is 1 the interval is infinite.

For DR, the fitted model is held fixed while sessions are resampled. Direct has no interval:
its error is mostly model-fitting noise, which per-session scores don't show (issue #22).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .estimators import EstimationTask, discounted

Z = 1.959963984540054  # 97.5% point of the standard normal
METHODS = ("normal", "percentile", "studentized", "bernstein", "ess")
ESS_ESTIMATORS = ("IPS", "SNIPS")
INTERVAL_ESTIMATORS = ("IPS", "SNIPS", "PDIS", "SNPDIS", "DR")


@dataclass(frozen=True)
class SessionStats:
    """Per-session columns of an estimate that is a sum of ratios of means.

    ``numerator`` has shape (n, k). ``denominator`` is None for a plain mean (then k is 1)
    or has the same shape as ``numerator``.
    """

    numerator: np.ndarray
    denominator: np.ndarray | None = None
    # True for whole-session IPS and SNIPS, where the ESS correction applies.
    session_weighted: bool = False

    def __post_init__(self) -> None:
        num = np.asarray(self.numerator, dtype=float)
        if num.ndim == 1:
            num = num[:, None]
        object.__setattr__(self, "numerator", num)
        if self.denominator is not None:
            den = np.asarray(self.denominator, dtype=float)
            if den.ndim == 1:
                den = den[:, None]
            if den.shape != num.shape:
                raise ValueError("numerator and denominator must have the same shape")
            object.__setattr__(self, "denominator", den)

    @property
    def n(self) -> int:
        return self.numerator.shape[0]

    @property
    def is_mean(self) -> bool:
        return self.denominator is None

    def value(self) -> float:
        if self.is_mean:
            return float(self.numerator.mean(axis=0).sum())
        return float(np.sum(self.numerator.mean(axis=0) / self.denominator.mean(axis=0)))

    def influence(self) -> np.ndarray:
        """Per-session influence values, with mean zero."""
        if self.is_mean:
            scores = self.numerator.sum(axis=1)
            return scores - scores.mean()
        den_mean = self.denominator.mean(axis=0)
        ratio = self.numerator.mean(axis=0) / den_mean
        return np.sum((self.numerator - ratio * self.denominator) / den_mean, axis=1)

    def standard_error(self) -> float:
        infl = self.influence()
        return float(np.sqrt(np.mean(infl**2) / (self.n - 1)))


def session_stats(task: EstimationTask, estimator: str) -> SessionStats:
    """The per-session columns behind one of ``INTERVAL_ESTIMATORS``. Its value matches ``estimate_all``."""
    values = discounted(task.values, task.gamma)
    if estimator == "IPS":
        return SessionStats(task.ratios.prod(axis=1) * values.sum(axis=1), session_weighted=True)
    if estimator == "SNIPS":
        weights = task.ratios.prod(axis=1)
        return SessionStats(weights * values.sum(axis=1), weights, session_weighted=True)
    if estimator == "PDIS":
        return SessionStats(np.sum(np.cumprod(task.ratios, axis=1) * values, axis=1))
    if estimator == "SNPDIS":
        weights = np.cumprod(task.ratios, axis=1)
        return SessionStats(weights * values, weights)
    if estimator == "DR":
        return SessionStats(task.model_scores()[1])
    raise ValueError(f"no interval for {estimator!r}; available: {INTERVAL_ESTIMATORS}")


def bootstrap_counts(n: int, resamples: int, rng: np.random.Generator) -> np.ndarray:
    """How often each session is drawn in each resample, shape (resamples, n). Rows sum to n."""
    draws = rng.integers(0, n, size=(resamples, n))
    offsets = (np.arange(resamples) * n)[:, None]
    return np.bincount((draws + offsets).ravel(), minlength=resamples * n).reshape(resamples, n).astype(float)


def _resampled(stats: SessionStats, counts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Estimates and delta method standard errors on each resample."""
    n = stats.n
    num_means = counts @ stats.numerator / n  # (B, k)
    if stats.is_mean:
        scores = stats.numerator.sum(axis=1)
        values = num_means.sum(axis=1)
        second = counts @ scores**2 / n
        var = np.maximum(second - values**2, 0.0)
        return values, np.sqrt(var / (n - 1))
    den_means = counts @ stats.denominator / n
    ratios = num_means / den_means
    values = ratios.sum(axis=1)
    # Influence on resample b: sum_k (num - ratio_bk den) / den_mean_bk, an (n, B) matrix.
    infl = stats.numerator @ (1 / den_means).T - stats.denominator @ (ratios / den_means).T
    weighted_mean = np.sum(counts.T * infl, axis=0) / n
    var = np.sum(counts.T * (infl - weighted_mean) ** 2, axis=0) / n
    return values, np.sqrt(var / (n - 1))


def empirical_bernstein(scores: np.ndarray, alpha: float = 0.05) -> tuple[float, float]:
    """Two-sided interval for a mean from Maurer and Pontil (2009, Theorem 4), with alpha/2 per side.

    Uses the range of ``scores`` as the bound on a session's range (see the module note).
    """
    scores = np.asarray(scores, dtype=float)
    n = len(scores)
    log_term = np.log(4 / alpha)
    spread = float(scores.max() - scores.min())
    half = np.sqrt(2 * scores.var(ddof=1) * log_term / n) + 7 * spread * log_term / (3 * (n - 1))
    mean = float(scores.mean())
    return mean - half, mean + half


def ess_sample_size(stats: SessionStats) -> float:
    """N~ of Jeunen et al. (2024): eq. 16's effective sample size put through eq. 11.

    For IPS and SNIPS the numerator is w_i r_i, so |numerator| is the w_i |r_i| of eq. 16.
    """
    terms = np.abs(stats.numerator[:, 0])
    if terms.max() == 0:
        return float(stats.n)
    ess = terms.sum() / terms.max()
    return float(1 + stats.n * (ess - 1) / ess)


def ess_interval(stats: SessionStats, alpha: float = 0.05) -> tuple[float, float]:
    """The normal interval with N~ in place of N (Jeunen et al. 2024, eq. 12)."""
    value = stats.value()
    n_tilde = ess_sample_size(stats)
    if n_tilde <= 1:
        return -np.inf, np.inf
    z = Z if alpha == 0.05 else _normal_quantile(1 - alpha / 2)
    half = z * np.sqrt(np.sum(stats.influence() ** 2) / (n_tilde * (n_tilde - 1)))
    return value - half, value + half


def intervals(
    stats: SessionStats, counts: np.ndarray | None = None, alpha: float = 0.05
) -> dict[str, tuple[float, float]]:
    """Every method's (low, high) interval for one estimate. Bootstrap methods need ``counts``."""
    value = stats.value()
    se = stats.standard_error()
    z = Z if alpha == 0.05 else _normal_quantile(1 - alpha / 2)
    out = {"normal": (value - z * se, value + z * se)}
    if counts is not None:
        boot, boot_se = _resampled(stats, counts)
        lo, hi = np.quantile(boot, [alpha / 2, 1 - alpha / 2])
        out["percentile"] = (float(lo), float(hi))
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (boot - value) / boot_se
        t = t[np.isfinite(t)]
        if len(t) and se > 0:
            t_lo, t_hi = np.quantile(t, [alpha / 2, 1 - alpha / 2])
            out["studentized"] = (value - t_hi * se, value - t_lo * se)
        else:
            out["studentized"] = (value, value)
    if stats.is_mean:
        out["bernstein"] = empirical_bernstein(stats.numerator.sum(axis=1), alpha)
    if stats.session_weighted:
        out["ess"] = ess_interval(stats, alpha)
    return out


def _normal_quantile(p: float) -> float:
    from statistics import NormalDist

    return NormalDist().inv_cdf(p)
