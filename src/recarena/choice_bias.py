"""When users compare the whole slate, how much does weighting only its prefix cost? (#70)"""

from __future__ import annotations

import argparse
from itertools import permutations
from pathlib import Path

import numpy as np

from .benchmark import target_policies
from .independent_ips_bias import expected_slot_rewards, first_step_obs
from .policies import SoftmaxPolicy
from .simulator import BatchSimulator, Catalog, SimConfig
from .slate_estimators import PREFIX_COMPARISON, simulate
from .user_models import CascadeUsers, ChoiceUsers

SLOTS = (2, 3, 5)
MODELS = (CascadeUsers(), ChoiceUsers())


def slot_rewards(model, click, quality, decay):
    """Average over the click given a user and a slate of distinct items."""
    if type(model) is CascadeUsers:
        return expected_slot_rewards(click, quality, decay)
    if type(model) is ChoiceUsers:
        odds = click / (1 - click) * decay ** np.arange(click.shape[1])
        return quality * odds / (1 + odds.sum(axis=1, keepdims=True))
    raise ValueError("expected rewards are only known for CascadeUsers and ChoiceUsers")


def one_step(model, k, users, seed):
    """Integrate over all ordered slates, sampling only initial interests.

    Everyone has the same empty history, so compute policy probabilities just once.
    For slot j use the target prefix followed by the logging policy's conditional
    suffix. Subtract the full target probability *before* averaging across users.
    """
    config = SimConfig(n_items=8, slate_size=k, horizon=1, user_model=model)
    catalog = Catalog.generate(config)
    sim = BatchSimulator(config, catalog, users, np.random.default_rng(seed))
    sim.reset()
    click = np.column_stack([sim.click_probability(np.full(users, i)) for i in range(config.n_items)])
    slates = np.array(list(permutations(range(config.n_items), k)))
    obs = first_step_obs(config, len(slates))
    log_mu = SoftmaxPolicy(catalog).prefix_log_prob(obs, slates)
    policies = target_policies(catalog)
    target = np.stack([p.prefix_log_prob(obs, slates) for p in policies])
    full = np.exp(target[:, :, -1:])
    prefix = np.exp(target + log_mu[:, -1:] - log_mu)
    # Each row is one user. Bound memory even for the 6,720 five-item slates.
    values = np.empty((users, len(policies)))
    bias = np.empty_like(values)
    difference = (prefix - full).reshape(len(policies), -1)
    for start in range(0, users, 32):
        batch = slice(start, start + 32)
        prob = click[batch][:, slates].reshape(-1, k)
        quality = np.tile(catalog.quality[slates], (len(click[batch]), 1))
        reward = slot_rewards(model, prob, quality, config.examine_decay).reshape(-1, len(slates), k)
        values[batch] = reward.sum(axis=2) @ full[:, :, 0].T
        bias[batch] = reward.reshape(len(reward), -1) @ difference.T
    return {p.name: (values[:, i], bias[:, i]) for i, p in enumerate(policies)}


def se(x):
    return x.std(ddof=1) / np.sqrt(len(x))


def paired_rmse(cascade, pdis, truth_se):
    """Delta method for a difference of RMSEs, including the shared reference error."""
    def influence(x):
        rms = np.sqrt(np.mean(x ** 2))
        if rms == 0:
            return 0.0, np.zeros_like(x), 0.0
        return rms, (x ** 2 - rms ** 2) / (2 * rms), -x.mean() / rms

    a, ia, da = influence(cascade)
    b, ib, db = influence(pdis)
    return a - b, np.hypot(se(ia - ib), (da - db) * truth_se)


def report(n, repeats, truth, users, seed, workers):
    worlds = [(k, h) for k in SLOTS for h in (1, 20)]
    lines = [
        "# Does comparing the whole slate hurt CascadePDIS?",
        "",
        "~~~sh",
        (f"python -m recarena.choice_bias --size {n} --repeats {repeats} --truth {truth} "
        f"--users {users} --seed {seed} --workers {workers} --output results/choice_bias.md"),
        "~~~",
        "",
        "## One step, summing over slates",
        "",
        (f"Eight items, catalog seed 0, {users:,} sampled users. For each user, sum over every ordered "
        "slate and click outcome. PDIS recovers the target expectation by construction. "
        "CascadePDIS instead draws the slots after the rewarded item from the logging policy. "
        "Bias is CascadePDIS minus target, as a percentage of mean target reward. "
        "The standard error (SE) reflects sampling users only."),
        "",
        "| Model | Slots | Target | Mean reward | Bias ± SE (%) |",
        "|---|---:|---|---:|---:|",
    ]
    for model in MODELS:
        for k in SLOTS:
            for name, (value, bias) in one_step(model, k, users, seed).items():
                ratio = bias.mean() / value.mean()
                err = se(bias - ratio * value) / value.mean()
                pct = round(float(100 * ratio), 3) or 0.0
                lines.append(f"| {type(model).__name__} | {k} | {name} | {value.mean():.5f} "
                             f"| {pct:.3f} ± {100 * err:.3f} |")

    lines += [
        "",
        "## Logged sessions",
        "",
        (f"50 items, catalog seed 0, {repeats} independent logs of {n:,} sessions per cell. "
        f"Reference reward from {truth:,} separate on-policy sessions per target and world. "
        "The logging policy has temperature 1. All four estimators see the same logs."),
        "",
        ("Units below are **thousandths of reward**. Each estimator shows **signed bias ± SE / "
        "standard deviation / RMSE**. Bias SE includes independent reference uncertainty. "
        "The last two columns subtract PDIS from CascadePDIS, with paired SEs. "
        "The common reference cancels from the bias difference. The RMSE difference uses a "
        "first-order approximation including uncertainty in the common reference."),
        "",
    ]
    for model in MODELS:
        targets, refs, errors = simulate(worlds, [n], repeats, truth, seed, workers, model, reward_only=True)
        lines += [
            f"### {type(model).__name__}", "",
            "| Slots | Steps | Target | " + " | ".join(PREFIX_COMPARISON) + " | Δ bias ± SE | Δ RMSE ± SE |",
            "|---:|---:|---|" + "---:|" * 6,
        ]
        for k, h in worlds:
            for p in targets:
                ref_se = 1000 * refs[k, h, p].reward_stderr
                row = [str(k), str(h), p]
                samples = [1000 * np.asarray(errors[k, h, n, p, e, "reward"]) for e in PREFIX_COMPARISON]
                for x in samples:
                    row.append(f"{x.mean():.2f} ± {np.hypot(se(x), ref_se):.2f} / "
                               f"{x.std(ddof=1):.2f} / {np.sqrt(np.mean(x ** 2)):.2f}")
                diff = samples[2] - samples[0]
                delta, uncertainty = paired_rmse(samples[2], samples[0], ref_se)
                row += [f"{diff.mean():.2f} ± {se(diff):.2f}", f"{delta:.2f} ± {uncertainty:.2f}"]
                lines.append("| " + " | ".join(row) + " |")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=1000)
    parser.add_argument("--repeats", type=int, default=100)
    parser.add_argument("--truth", type=int, default=100_000)
    parser.add_argument("--users", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=4004)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if min(args.users, args.repeats, args.truth) < 2 or args.size < 1 or args.workers < 1:
        parser.error("need at least two users, repeats and truth sessions, and positive size and workers")
    text = report(args.size, args.repeats, args.truth, args.users, args.seed, args.workers)
    if args.output:
        args.output.write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
