"""How big is independent IPS's reward bias in one-step sessions? (issue #38)

#37 found no reward bias it could see in one-step sessions, with 50 datasets per cell.
In a one-step session the bias can be worked out without importance weights. Users stop
at their first click, so given the user and the slate, the expected reward of slot ``j`` is

    q(s_j) * d**j * c(s_j) * prod over l < j of (1 - d**l * c(s_l)),

where ``q`` is the item's quality, ``d`` the examine decay and ``c`` the user's click chance.
Independent IPS weights the reward in slot ``j`` by ``pi_j(i) / mu_j(i)``, the ratios of the
chances that the logged item ``i`` lands in slot ``j``. So its expected value is

    sum over slots j and items i of pi_j(i) * E_mu[reward in slot j | item i in slot j],

while the truth uses ``E_pi`` in place of ``E_mu``. Both conditional means are estimated by
drawing users and slates from each policy, with no weights at all, and the users are shared
between the policies so their noise mostly cancels in the difference. At the first step the
recommender sees nothing about the user, so the slot chances are the same for every user and
are computed once, exactly.

At most one slot pays off, so a session's independent IPS term ``X = sum_j w_j r_j`` has
``E[X**2 | user, slate] = sum_j w_j**2 q(s_j) E[r_j | user, slate]``. That gives each
estimator's per-session variance without simulating clicks, and with it the RMSE at any
number of logged sessions. CascadePDIS, which is unbiased here, is scored the same way.

The standard errors of the standard deviations, and the range for the number of sessions
above which independent IPS falls behind, come from a jackknife over the batches (issue #64).
That number is ``1 / z**2`` with ``z = |bias| / sqrt(variance saved)``. The range is taken on
``z``, which moves in proportion to the bias, and then turned into sessions.

python -m recarena.independent_ips_bias --slate-sizes 2 3 5 --users 1000000 --batches 20 --seed 4004

With ``--temperatures``, the targets are instead the logging policy at those temperatures,
to look at near greedy ones (issue #57).
"""

from __future__ import annotations

import argparse
import time
from dataclasses import dataclass, replace

import numpy as np

from .benchmark import target_policies
from .policies import SoftmaxPolicy
from .simulator import BatchSimulator, Catalog, SimConfig
from .user_models import CascadeUsers

SIZES = (1000, 5000)
TOP = 10  # Sessions looked at to tell whether a few of them drive CascadePDIS's variance.


def extra_targets(catalog: Catalog) -> list[SoftmaxPolicy]:
    """Targets further from the logging policy than the usual five."""
    return [
        SoftmaxPolicy(catalog, "pushes sponsored hard", 1.0, 1.0, 3.0, 1.0),
        SoftmaxPolicy(catalog, "ignores quality", 1.0, 0.0, 0.0, 1.0),
        SoftmaxPolicy(catalog, "prefers low quality", 1.0, -1.0, 0.0, 1.0),
        SoftmaxPolicy(catalog, "strongly prefers low quality", 1.0, -3.0, 0.0, 1.0),
    ]


def temperature_targets(catalog: Catalog, temperatures: list[float]) -> list[SoftmaxPolicy]:
    """The logging policy at other temperatures. Lower is closer to always showing the top items."""
    return [SoftmaxPolicy(catalog, f"temperature {t:g}", temperature=t) for t in temperatures]


def first_step_obs(config: SimConfig, n: int) -> np.ndarray:
    """What every policy sees at the first step: no history, no misses, step 0."""
    return np.zeros((n, config.n_topics + 2))


def slot_marginals(policy, config: SimConfig) -> np.ndarray:
    """Chance that each item lands in each slot at the first step. Shape (slate_size, n_items).

    Exact (up to the quadrature in ``plackett_luce_slot_log_prob``), and the same for every user.
    """
    n, k = config.n_items, config.slate_size
    # Row i asks for item i in every slot; the slot probability ignores the other entries.
    slates = np.repeat(np.arange(n)[:, None], k, axis=1)
    return np.exp(policy.slot_log_prob(first_step_obs(config, n), slates)).T


def expected_slot_rewards(click: np.ndarray, quality: np.ndarray, examine_decay: float) -> np.ndarray:
    """Expected reward of each slot given the user and the slate, over looks and clicks.

    ``click`` and ``quality`` are (n, slate_size), for the items in each slot. Users look at
    slot ``j`` with chance ``examine_decay ** j`` and stop at their first click.
    """
    hit = examine_decay ** np.arange(click.shape[1]) * click
    no_click_before = np.cumprod(np.concatenate([np.ones((len(hit), 1)), 1.0 - hit[:, :-1]], axis=1), axis=1)
    return quality * hit * no_click_before


def draw(config: SimConfig, catalog: Catalog, policies: list, n: int, rng: np.random.Generator):
    """``n`` users at the first step, and one slate per policy for each of them.

    Returns the slates and expected slot rewards for each policy, all for the same users.
    """
    if type(config.user_model) is not CascadeUsers:
        raise ValueError("expected slot rewards are only worked out for CascadeUsers, the default user model")
    sim = BatchSimulator(config, catalog, n, rng)
    obs = sim.reset()
    out = []
    for policy in policies:
        slates = policy.sample(obs, config.slate_size, rng)
        click = np.column_stack([sim.click_probability(slates[:, j]) for j in range(config.slate_size)])
        out.append((slates, expected_slot_rewards(click, catalog.quality[slates], config.examine_decay)))
    return out


@dataclass(frozen=True)
class BiasRow:
    target: str
    truth: float
    truth_se: float
    independent: float  # Expected value of independent IPS.
    bias: float
    bias_se: float
    cascade_gap: float  # Expected value of CascadePDIS minus the truth, a check: it should be 0.
    cascade_gap_se: float
    independent_sd: float  # Per-session standard deviation.
    cascade_sd: float
    independent_sd_se: float = 0.0
    cascade_sd_se: float = 0.0
    sd_gap_se: float = 0.0  # Of cascade_sd - independent_sd.
    z_se: float | None = None  # Of |bias| / sqrt(variance saved). None counts the bias's error only.
    top_share: float = 0.0  # Share of CascadePDIS's second moment held by its TOP largest sessions.

    def rmse(self, n: int) -> tuple[float, float]:
        """RMSE of independent IPS and of CascadePDIS with ``n`` logged sessions."""
        return float(np.sqrt(self.bias**2 + self.independent_sd**2 / n)), float(self.cascade_sd / np.sqrt(n))

    def crossover(self) -> tuple[str, float, float]:
        """Range for the sessions above which independent IPS has the larger RMSE.

        Returns ("unclear", 0, inf) if the standard deviations are within 2 standard errors of each other,
        ("never", inf, inf) if independent IPS's is larger, ("at", low, high) if the bias is
        clearly resolved (more than 3 standard errors), and ("above", low, inf) if it isn't.
        ``low`` and ``high`` are 2 standard errors of ``z`` away (see the module docstring).
        """
        gap = self.cascade_sd - self.independent_sd
        if abs(gap) <= 2 * self.sd_gap_se or (gap > 0 and self.z_se == float("inf")):
            return "unclear", 0.0, float("inf")
        saved = self.cascade_sd**2 - self.independent_sd**2
        if saved <= 0:
            return "never", float("inf"), float("inf")
        z = abs(self.bias) / np.sqrt(saved)
        z_se = self.bias_se / np.sqrt(saved) if self.z_se is None else self.z_se
        low = float((z + 2 * z_se) ** -2)
        if abs(self.bias) > 3 * self.bias_se and z > 2 * z_se:
            return "at", low, float((z - 2 * z_se) ** -2)
        return "above", low, float("inf")


def batch_stats(config, catalog, behavior, targets, n, rng):
    """One batch: for each target, (truth, independent IPS value, cascade value, E[X_I^2], E[X_C^2]).

    Then the ``TOP`` largest of the sessions' terms in the mean E[X_C^2].
    """
    k, n_items = config.slate_size, config.n_items
    drawn = draw(config, catalog, [behavior] + list(targets), n, rng)
    slates, values = drawn[0]
    # E_mu[reward in slot j | item i in slot j], from the logging policy's own slates.
    sums = np.zeros((k, n_items))
    counts = np.zeros((k, n_items))
    for j in range(k):
        sums[j] = np.bincount(slates[:, j], weights=values[:, j], minlength=n_items)
        counts[j] = np.bincount(slates[:, j], minlength=n_items)
    mu = slot_marginals(behavior, config)
    seen = counts > 0
    quality = catalog.quality[slates]
    obs = first_step_obs(config, n)
    behavior_prefix = behavior.prefix_log_prob(obs, slates)
    slot_index = np.arange(k)[None, :]
    stats = []
    for target, (_, target_values) in zip(targets, drawn[1:]):
        pi = slot_marginals(target, config)
        if not np.all(seen | (pi == 0)):
            raise ValueError("a batch never showed some item in some slot; use more users per batch")
        conditional = np.where(seen, sums / np.maximum(counts, 1), 0.0)
        independent = float(np.sum(pi * conditional))
        truth = float(target_values.sum(axis=1).mean())
        w_independent = pi[slot_index, slates] / mu[slot_index, slates]
        w_cascade = np.exp(target.prefix_log_prob(obs, slates) - behavior_prefix)
        cascade = float(np.sum(w_cascade * values, axis=1).mean())
        second_independent = float(np.sum(w_independent**2 * quality * values, axis=1).mean())
        cascade_terms = np.sum(w_cascade**2 * quality * values, axis=1)
        second_cascade = float(cascade_terms.mean())
        stats.append((truth, independent, cascade, second_independent, second_cascade, *np.sort(cascade_terms)[-TOP:]))
    return np.array(stats)  # (targets, 5 + TOP)


def variances(means: np.ndarray) -> np.ndarray:
    """Both standard deviations, how much larger CascadePDIS's is, and ``bias / sqrt(variance saved)``.

    ``means`` holds the first five columns of ``batch_stats`` averaged over batches. The last
    value is infinite where no variance is saved.
    """
    truth, independent, _, second_i, second_c = np.moveaxis(means[..., :5], -1, 0)
    var_i = np.maximum(second_i - independent**2, 0.0)
    var_c = np.maximum(second_c - truth**2, 0.0)
    saved = var_c - var_i
    z = np.divide(independent - truth, np.sqrt(np.maximum(saved, 0.0)), out=np.full_like(saved, np.inf), where=saved > 0)
    return np.stack([np.sqrt(var_i), np.sqrt(var_c), np.sqrt(var_c) - np.sqrt(var_i), z], axis=-1)


def jackknife_se(stats: np.ndarray) -> np.ndarray:
    """Standard errors of ``variances``, leaving out one batch at a time.

    Infinite where leaving out one batch leaves no variance saved.
    """
    batches = len(stats)
    left_out = variances((stats.sum(axis=0) - stats) / (batches - 1))
    finite = np.isfinite(left_out).all(axis=0)
    spread = np.where(finite, left_out, 0.0).var(axis=0) * (batches - 1)
    return np.where(finite, np.sqrt(spread), np.inf)


def bias_rows(config, catalog, behavior, targets, users: int, batches: int, rng) -> list[BiasRow]:
    """Each target's bias, with standard errors from the spread across ``batches`` batches."""
    per_batch = users // batches
    stats = np.stack([batch_stats(config, catalog, behavior, targets, per_batch, rng) for _ in range(batches)])
    mean = stats.mean(axis=0)
    se = stats.std(axis=0, ddof=1) / np.sqrt(batches)
    gap = stats[:, :, 1] - stats[:, :, 0]
    cascade_gap = stats[:, :, 2] - stats[:, :, 0]
    spread = variances(mean)
    spread_se = jackknife_se(stats)
    rows = []
    for t, target in enumerate(targets):
        truth, independent = mean[t, :2]
        rows.append(
            BiasRow(
                target=target.name,
                truth=truth,
                truth_se=se[t, 0],
                independent=independent,
                bias=float(gap[:, t].mean()),
                bias_se=float(gap[:, t].std(ddof=1) / np.sqrt(batches)),
                cascade_gap=float(cascade_gap[:, t].mean()),
                cascade_gap_se=float(cascade_gap[:, t].std(ddof=1) / np.sqrt(batches)),
                independent_sd=float(spread[t, 0]),
                cascade_sd=float(spread[t, 1]),
                independent_sd_se=float(spread_se[t, 0]),
                cascade_sd_se=float(spread_se[t, 1]),
                sd_gap_se=float(spread_se[t, 2]),
                z_se=float(spread_se[t, 3]),
                top_share=float(np.sort(stats[:, t, 5:], axis=None)[-TOP:].sum() / (mean[t, 4] * per_batch * batches)),
            )
        )
    return rows


def top_mass(policy: SoftmaxPolicy, config: SimConfig) -> float:
    """Probability held by the ``slate_size - 1`` most likely items at the first step."""
    scores = policy.scores(first_step_obs(config, 1))[0]
    p = np.exp(scores - scores.max())
    return float(np.sort(p / p.sum())[::-1][: config.slate_size - 1].sum())


def world(slate_size: int) -> SimConfig:
    return replace(SimConfig(), slate_size=slate_size, horizon=1)


def _pct(x: float, truth: float) -> str:
    return f"{100 * x / truth:+.2f}%"


def _sessions(n: float, up: bool) -> str:
    """``n`` to two digits, rounded away from the middle of the range."""
    unit = 10.0 ** max(np.floor(np.log10(n)) - 1, 0)
    n = (np.ceil if up else np.floor)(n / unit) * unit
    return f"{n:,.0f}" if n < 1e9 else f"{n:.1e}"


def _crossover_text(row: BiasRow) -> str:
    kind, low, high = row.crossover()
    if kind == "unclear":
        return "too close to tell"
    if kind == "never":
        return "never better"
    return f"{_sessions(low, False)} to {_sessions(high, True)}" if kind == "at" else f"over {_sessions(low, False)}"


def _sd_text(row: BiasRow) -> str:
    text = " / ".join(
        f"{sd / row.truth:.2f} ± {se / row.truth:.2f}"
        for sd, se in ((row.independent_sd, row.independent_sd_se), (row.cascade_sd, row.cascade_sd_se))
    )
    return text + (f" ({100 * row.top_share:.0f}% from {TOP} sessions)" if row.top_share > 0.1 else "")


def render(results: dict[int, list[BiasRow]], users: int, batches: int, seed: int, seconds: float, command: str, notes: tuple[str, ...] = ()) -> str:
    lines = [
        "# Independent IPS's reward bias in one-step sessions (issue #38)",
        "",
        "Default world with one-step sessions: catalog of 50 items, one catalog (seed 0), logging policy at temperature 1. "
        f"For each slate size, {users:,} simulated users in {batches} batches, and one slate per user from the logging policy "
        "and from each target, for the same users. No importance weights are used to find the bias: independent IPS's expected "
        "value is the sum over slots j and items i of the target's chance of item i in slot j times the logging policy's mean "
        "reward in slot j given item i there, and the truth uses the target's own mean. See the module docstring for the formulas.",
        "",
        "Bias, truth and CascadePDIS's gap are shares of the true value, with standard errors from the spread across batches. "
        "CascadePDIS's gap should be zero, since it is unbiased here, so it checks the code. The per-session standard deviations "
        "average over looks and clicks, but still depend on the users and slates drawn; their standard errors are from a jackknife "
        "over the batches. The RMSE columns combine them with the bias for that many logged sessions, and are as uncertain. "
        "\"Sessions where it falls behind\" is the number of logged sessions above which "
        "independent IPS's RMSE is larger than CascadePDIS's, i.e. where its bias outweighs the variance it saves. It is a range of "
        "2 jackknife standard errors either way, rounded outward to two digits, or only its lower end when the bias isn't resolved "
        "(under 3 standard errors). \"Too close to tell\" means that the two standard deviations are within 2 standard errors of each other.",
        "",
        f"\"From {TOP} sessions\" marks a CascadePDIS standard deviation where the {TOP} largest of the {users:,} sessions give over "
        "10% of the second moment. Sessions with even larger weights are then likely missing from the draw, so its standard error and "
        "the range can both be too small.",
        "",
        "Costs need no table: a slot adds cost only if its own item is sponsored, so the logging policy's mean cost in slot j "
        "given item i there is the same as the target's, and the bias is exactly zero (#37 and the tests check this by simulation).",
        "",
    ]
    for note in notes:
        lines += [note, ""]
    for k, rows in results.items():
        lines += [
            f"## Slates of {k}",
            "",
            "| Target policy | True value | IndependentIPS bias | CascadePDIS gap (check) | sd per session, IndependentIPS / CascadePDIS | RMSE at 1,000, IIPS / Cascade | RMSE at 5,000, IIPS / Cascade | Sessions where it falls behind |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for r in rows:
            rmse = {n: r.rmse(n) for n in SIZES}
            lines.append(
                f"| {r.target} | {r.truth:.4f} ± {r.truth_se:.4f} | {_pct(r.bias, r.truth)} ± {100 * r.bias_se / r.truth:.2f} "
                f"| {_pct(r.cascade_gap, r.truth)} ± {100 * r.cascade_gap_se / r.truth:.2f} "
                f"| {_sd_text(r)} "
                + " ".join(
                    f"| {100 * rmse[n][0] / r.truth:.1f}% / {100 * rmse[n][1] / r.truth:.1f}%" for n in SIZES
                )
                + f" | {_crossover_text(r)} |"
            )
        lines.append("")
    lines += [
        f"Command: `{command}`",
        "",
        f"Seed {seed}. Run time {seconds:.0f} s.",
        "",
    ]
    return "\n".join(lines)


def temperature_note(slate_sizes: list[int], temperatures: list[float]) -> str:
    """Says what the ``--temperatures`` targets are and how peaked they are."""
    held = []
    for k in slate_sizes:
        config = world(k)
        targets = temperature_targets(Catalog.generate(config), temperatures)
        shares = ", ".join(f"{100 * top_mass(p, config):.1f}%" for p in targets)
        held.append(f"slates of {k}: {shares}")
    return (
        "The targets are the logging policy at temperatures " + ", ".join(f"{t:g}" for t in temperatures) + " (issue #57). "
        "The share of each one's probability held by its slate size minus one most likely items, in the same order: "
        + "; ".join(held) + "."
    )


def run(
    slate_sizes: list[int], users: int, batches: int, seed: int, temperatures: list[float] | None = None
) -> dict[int, list[BiasRow]]:
    results = {}
    for k in slate_sizes:
        config = world(k)
        catalog = Catalog.generate(config)
        behavior = SoftmaxPolicy(catalog, "logging")
        if temperatures:
            targets = temperature_targets(catalog, temperatures)
        else:
            targets = target_policies(catalog) + extra_targets(catalog)
        results[k] = bias_rows(config, catalog, behavior, targets, users, batches, np.random.default_rng([seed, k]))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--slate-sizes", type=int, nargs="+", default=[2, 3, 5])
    parser.add_argument("--users", type=int, default=1_000_000)
    parser.add_argument("--batches", type=int, default=20)
    parser.add_argument("--seed", type=int, default=4004)
    parser.add_argument("--temperatures", type=float, nargs="+", default=None)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    command = "python -m recarena.independent_ips_bias " + " ".join(
        [
            "--slate-sizes " + " ".join(map(str, args.slate_sizes)),
            f"--users {args.users}",
            f"--batches {args.batches}",
            f"--seed {args.seed}",
        ]
        + (["--temperatures " + " ".join(f"{t:g}" for t in args.temperatures)] if args.temperatures else [])
        + ([f"--output {args.output}"] if args.output else [])
    )
    start = time.time()
    results = run(args.slate_sizes, args.users, args.batches, args.seed, args.temperatures)
    notes = (temperature_note(args.slate_sizes, args.temperatures),) if args.temperatures else ()
    report = render(results, args.users, args.batches, args.seed, time.time() - start, command, notes)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)
    print(report)


if __name__ == "__main__":
    main()
