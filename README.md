# recarena

**How well can you judge a new recommender using only old logs?**

Teams often want to know how a new recommender would perform before showing it to anyone. Off-policy evaluation (OPE) estimates that from logs of the old system. On real data, the true answer is unknown, so it is hard to tell which estimator to trust.

recarena is a simulator where the true answer is known. It runs each policy directly to get its true value, then scores every estimator against that value.

> Early prototype. The API will change, and the results below come from one simulated setup.

## What's in it

- **Simulated users** with hidden interests that drift, fatigue that builds up, and a chance of leaving after missed recommendations.
- **Slates:** users look down a list and stop at their first click, and they are less likely to look at lower slots.
- **A Gymnasium environment**, `SlateRecEnv`, for training RL agents.
- **Six estimators:** IPS, SNIPS, PDIS, SNPDIS, a direct method (fitted Q evaluation) and doubly robust.
- **Five slate-aware estimators**, CascadePDIS, SNCascadePDIS, IndependentIPS and its two normalized versions, SNIndependentIPS and StepSNIndependentIPS, which you can ask for by name.
- **Budgets:** each step reports sponsored exposure as a cost, so you can test whether an estimator can tell if a policy stays within a budget.

## Quickstart

```bash
git clone https://github.com/anveshachuri/recarena.git
cd recarena
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # On Linux or macOS: .venv/bin/python
.venv/Scripts/python -m pytest
.venv/Scripts/python -m recarena.benchmark --sizes 200 1000 --seeds 5 --truth 200000
```

Score the estimators yourself:

```python
import numpy as np
from recarena import Catalog, SimConfig, SoftmaxPolicy, collect, estimate_all, true_value

config = SimConfig()
catalog = Catalog.generate(config)
rng = np.random.default_rng(0)

old = SoftmaxPolicy(catalog, "old")
new = SoftmaxPolicy(catalog, "new", history_weight=1.5, quality_weight=1.2)

logs = collect(config, catalog, old, 1000, rng)
estimates = estimate_all(logs, logs.rewards, new, config.examine_decay, rng)
truth = true_value(config, catalog, new, 200_000, rng)

print("true value:", round(truth.reward, 3))
print({name: round(value, 3) for name, value in estimates.items()})
```

Add your own estimator. It gets an `EstimationTask` (the logs, the values to estimate, the target policy and shared importance ratios) and returns an `Estimate`:

```python
from recarena import Estimate, estimate_all_detailed, register_estimator

def clipped_ips(task):
    weights = np.minimum(task.ratios.prod(axis=1), 10.0)
    scores = weights * task.discounted_values.sum(axis=1)
    return Estimate(scores.mean(), scores - scores.mean())  # The second part is optional.

register_estimator("Clipped IPS", clipped_ips)
results = estimate_all_detailed(logs, logs.rewards, new, config.examine_decay, rng, estimators=["IPS", "Clipped IPS"])
print({name: (round(r.value, 3), round(r.standard_error(), 3)) for name, r in results.items()})
```

The second part of an `Estimate` is each session's influence on the estimate. Confidence intervals are built from it. Every built-in estimator except Direct provides it. Direct's per-session scores barely vary because sessions start from nearly the same state, so its `standard_error()` is NaN rather than misleadingly small (see #22). The benchmark and stress test take `--estimators` to choose which to run. Both also take `--json results.json`, which saves the settings and seed, the true values, and every per-run estimate, error and budget decision for analysis or plotting. The Markdown report stays the same. To use your own estimator there, pass the function itself to `run(..., estimators={"Clipped IPS": clipped_ips})` from a module it can be imported from.

To discount, pass `gamma` (between 0 and 1, default 1) to `true_value`, `estimate_all` or `estimate_all_detailed`. The value at step `t`, counting from 0, then counts `gamma ** t` times. Fitted Q evaluation and DR discount the next step's value the same way. `task.discounted_values` is `task.values` with the discount applied, and is the same array when `gamma` is 1, so use it in your own estimators. The benchmark and stress test don't take `gamma` yet, and all published results are undiscounted.

Change how users behave by passing a user model. `ChoiceUsers` compare the whole slate and pick one item or nothing, instead of stopping at the first item they like:

```python
from dataclasses import replace
from recarena import CascadeUsers, ChoiceUsers

choice = replace(config, user_model=ChoiceUsers())
print("true value:", round(true_value(choice, catalog, new, 200_000, rng).reward, 3))
```

To write your own, subclass `CascadeUsers` (the default) and override `choose` (which slot each user clicks), `update` (how interests and fatigue change) or `leave_chance`. With this one, nobody leaves after a single miss:

```python
class PatientUsers(CascadeUsers):
    def leave_chance(self, sim, clicked, sponsored_share):
        chance = super().leave_chance(sim, clicked, sponsored_share)
        return np.where(sim.misses < 2, 0.0, chance)

patient = replace(config, user_model=PatientUsers())
```

A user clicks at most one item per slate. The simulator still works out rewards, costs and what policies observe, and refuses clicks that couldn't have happened. All published results use the default.

Or train an agent:

```python
from recarena import SlateRecEnv

env = SlateRecEnv()
obs, info = env.reset(seed=0)
obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
print(reward, info["cost"])
```

## What the stress test found

**No estimator won everywhere.** The results depended on how far the new policy was from the logged one, and on what the model knew.

Results for the two new policies far from the logged one, with 5,000 logged sessions, across 5 catalogs and 10 logged datasets per catalog:

| Scenario | SNPDIS | Direct | DR |
|---|---:|---:|---:|
| Informed model | 18.5% | **2.5%** | 86.1% |
| Uninformed model | 21.6% | **14.4%** | 52.2% |
| Hidden item appeal | 18.3% | **3.5%** | 44.5% |
| Sponsored items drive users away | 17.2% | **2.8%** | 24.0% |
| All of the above | **15.2%** | 22.0% | 35.8% |

*Reward error (RMSE as a share of the true value, lower is better). IPS, SNIPS and PDIS were never the best here, and are in the full results.*

Each estimate was also tested against budgets 10% above and below the policy's true cost:

| Scenario | SNPDIS | Direct | DR |
|---|---:|---:|---:|
| Informed model | 64% | **100%** | 83% |
| Uninformed model | 63% | 55% | **70%** |
| Hidden item appeal | 64% | **100%** | 79% |
| Sponsored items drive users away | 70% | **100%** | 84% |
| All of the above | 62% | 65% | **80%** |

*Share of budget decisions that were correct (higher is better). A method that always gives the same answer scores 50%.*

What this suggests so far:

- **Close to the logged policy, the choice barely matters.** All six estimators were accurate, and all got 100% of budget decisions right.
- **The direct method is only as good as its features.** It stayed accurate with hidden effects when it knew about quality and sponsorship, and it became the wrong choice for budgets when it didn't.
- **Reward accuracy doesn't guarantee budget accuracy.** With the uninformed model, the direct method's median error on the sponsored policy's reward was only 2.2%, but it got just 55% of budget decisions right across the far policies, because it can't see which items are sponsored.
- **Doubly robust is usually fine and occasionally terrible.** Its typical error was far below its RMSE, which a few extreme runs dominate. For example, its median error on one policy was 13.6%, while its RMSE was 118.4%.

**Limits of these results:** this is one simulator with settings chosen by its author, and the hidden effects used here may be too mild. The hidden appeal, for example, isn't related to anything the policies favor (see the linked appeal section below for what happens when it is). The large errors are also noisy with this few runs. These results need more scenarios and independent checking.

Full tables are in [`results/stress_test.md`](results/stress_test.md), and an earlier single-catalog run is in [`results/first_benchmark.md`](results/first_benchmark.md). Reproduce the stress test with:

```bash
python -m recarena.stress --sizes 1000 5000 --catalogs 5 --repeats 10 --truth 500000
```

If it runs slowly, set `OPENBLAS_NUM_THREADS=1` and `OMP_NUM_THREADS=1` first, because it already runs one job per CPU core.

## Does more exploration in the logs help?

`UniformMixturePolicy` adds exploration to a logging policy: with chance `epsilon` it shows a uniformly random slate, and its slate probabilities stay exact. `python -m recarena.exploration` logs data with six logging policies (temperatures 0.5, 1, 2 and 4, and the default mixed with 10% or 30% uniform slates) and scores every estimator on the usual five targets. Full tables are in [`results/exploration.md`](results/exploration.md).

What it found in the default world, with 50 logged datasets per cell:

- **Exploring costs reward, and less than it might seem.** Mixing in 10% uniform slates cost 1.1% of the logging policy's own reward, 30% cost 3.3%, and raising the temperature to 4 cost 8.6%.
- **None of these logging policies made the far targets much easier.** For "pushes sponsored" and "much greedier", with 5,000 sessions the effective sample size stayed between 0.5% and 2.6% of the sessions logged for every logging policy, and SNPDIS error stayed between 14.4% and 39.1%. A uniform slate here is one of 117,600, so random exploration rarely shows the slates a far target prefers.
- **Effective sample size ranked the cells well.** Its rank correlation with RMSE was between -0.91 and -0.98 for every estimator with 5,000 sessions. Most of that comes from separating near targets from far ones; among the far cells, where it matters most, effective sample size only spanned 0.5% to 2.6% while SNPDIS error spanned 14.4% to 39.1%, so it says "be careful" more than "how wrong".
- **Some far cells are dominated by one or two extreme runs**, for example PDIS at 874.4% ± 436.6. Treat those cells as noisy.

**Limits:** one catalog, the default world, an informed model for Direct and DR, and only uniform exploration. Exploration aimed at the slates a target would show could behave very differently. Reproduce with:

```bash
python -m recarena.exploration --sizes 1000 5000 --repeats 50 --truth 500000
```

## Do slate-aware weights help?

The weighted estimators above treat a whole slate as one action. `CascadePDIS` instead weights a reward in slot j of a step by the ratio of only the first j slots of that step, times the full slate ratios of earlier steps. That is unbiased here because users read top down and stop at their first click, so a slot's reward and cost don't depend on the slots below it. Later steps can depend on the whole slate (fatigue, leaving), so earlier steps still pay for full slates. `SNCascadePDIS` normalizes the weights for each step and slot. Both follow the cascade idea of Kiyohara et al. (2022) and McInerney et al. (2020), applied per step of a session. They are opt in, so default results don't change:

```python
estimate_all(logs, logs.rewards, new, config.examine_decay, rng, estimators=["SNPDIS", "CascadePDIS", "SNCascadePDIS"])
```

`python -m recarena.slate_estimators` compares them with PDIS and SNPDIS across slate sizes and session lengths. Full tables are in [`results/slate_estimators.md`](results/slate_estimators.md). What it found, with 200 logged datasets per cell (RMSE as a share of the true value):

- **In one-step sessions, the gain grows with slate size.** For the two far targets with 5,000 sessions, CascadePDIS cut PDIS error from 5.4% to 4.4% and 4.5% to 4.1% with slates of 2, and from 8.2% to 5.0% and 6.5% to 4.1% with slates of 5.
- **In 20-step sessions, most of that gain disappears.** The full slate ratios of earlier steps dominate the weight. With slates of 3 and 5,000 sessions, SNCascadePDIS improved on SNPDIS only from 19.7% to 17.9% and from 17.1% to 15.2%. Unnormalized CascadePDIS was sometimes worse than PDIS (29.7% ± 5.6 against 27.3% ± 3.0 for "much greedier"), within noise.
- **Near targets don't change.** All four estimators agree to within 0.2 points.
- **Far targets in long sessions show a large average error even for the unbiased estimators** (for example between -12.3% and -16.2% for all four estimators on "much greedier" with slates of 5 and 5,000 sessions). A likely reason, not yet checked, is that the weights are so heavy tailed that 200 datasets rarely include the huge weights that make the average come out right.

**Limits:** one catalog, the default world, the default logging policy, rewards only, and only the cascade estimator. The tables were made before independent IPS and cost scoring were added. Rerunning the command below adds those columns and tables and leaves the existing numbers unchanged. Reproduce with:

```bash
python -m recarena.slate_estimators --slate-sizes 2 3 5 --horizons 1 20 --sizes 1000 5000 --repeats 200 --truth 500000
```

### What if users compare every item before clicking? (#70)

With `ChoiceUsers`, an appealing item in the last slot can take clicks away from the first one. CascadePDIS reweights the prefix up to the click, so the competing items below it still follow the logging policy. PDIS reweights the whole slate. The [comparison](results/choice_bias.md) separates the effect of that mismatch from sampling noise.

For “much greedier” with ChoiceUsers, the one-step sum on eight items puts CascadePDIS bias at −0.083%, −0.090% and −0.100% of target reward for 2, 3 and 5 slots. The CascadeUsers control gives zero throughout. In the separate 50-item experiment with five slots and one step, the reduction in spread outweighed the bias for “much greedier”. RMSE fell from 0.03678 to 0.02174.

Where did CascadePDIS have higher reward RMSE than PDIS with ChoiceUsers? In just three of 30 settings. For “slightly different” at three slots and one step the difference was +0.03 ± 0.06. For “pushes sponsored” at 20 steps it was +6.27 ± 3.20 at two slots and +82.28 ± 77.78 at five slots. These differences are in thousandths of reward, with one paired standard error. None exceeds two standard errors, so the ordering is uncertain with 100 logs per setting.

The two experiments use different catalog sizes. The one-step sum is exact over slates and clicks for each sampled user. The simulated sessions use one 50-item catalog, and rare large weights can dominate both RMSE and its estimated standard error. Read the differences as paired estimates for this run.

```bash
python -m recarena.choice_bias --size 1000 --repeats 100 --truth 100000 --users 1000 --seed 4004 --workers 2 --output results/choice_bias.md
```

For the original reward and cost tables with a different user model, pass `--user-model choice` to `python -m recarena.slate_estimators`. The default remains `cascade`.

### What does a wrong slate assumption cost? (#27)

`IndependentIPS` (the item-position estimator of Li et al. 2018) weights a value in slot j of a step by the ratio of the chance that the logged item lands in slot j, over everything else in the slate, times the full slate ratios of earlier steps. That assumes a slot's value depends only on its own item. Here it holds for costs within a step, since a slot adds cost only if its own item is sponsored, and fails for rewards, since a slot pays off only if nothing above it was clicked. So costs are the control. The logs need the slot probabilities, which `collect` doesn't compute because they are slow:

```python
logs = with_slot_log_prob(logs, old, (logs.slot_rewards != 0) | (logs.slot_costs != 0))
estimate_all(logs, logs.rewards, new, config.examine_decay, rng, estimators=["CascadePDIS", "IndependentIPS"])
```

The slot probabilities of a Plackett-Luce slate are computed with quadrature and checked against brute force in the tests. Full tables are in [`results/independent_ips.md`](results/independent_ips.md). What it found, with only 50 logged datasets per cell (RMSE as a share of the true value, 5,000 sessions):

- **In one-step sessions it had the smallest error of the five, and no bias we could detect on rewards.** With slates of 5, for "pushes sponsored" and "much greedier", PDIS had 7.4% and 5.8%, CascadePDIS 4.7% and 4.3%, IndependentIPS 3.0% and 2.9%. Its average reward error there was +0.6% ± 0.4 and +0.9% ± 0.4, the same as CascadePDIS (+0.9% ± 0.7 and +0.9% ± 0.6), which is unbiased. With slates of 3 it had 3.1% and 3.5% against 4.8% and 4.3% for CascadePDIS.
- **The broken assumption does bias rewards, but not by enough to see here.** A test with a target that prefers low quality items and 400,000 sessions finds the bias. With the five usual targets, it is smaller than what 50 datasets can resolve (standard errors of 0.4 to 1.5 points in one-step sessions). So in this simulator, at these sample sizes, the variance it saves is worth more than the bias it costs.
- **Costs behave as the control should.** With slates of 5 in one-step sessions its average cost error was -0.3% ± 0.2 for both far targets, with RMSE 1.3% and 1.8% against 8.8% and 4.1% for PDIS.
- **In 20-step sessions the gain is gone.** The full slate ratios of earlier steps dominate the weight, as for CascadePDIS, and without normalizing it can be much worse: 43.8% ± 10.5 for "pushes sponsored" with slates of 5, against 24.5% ± 1.6 for SNCascadePDIS.

**Limits:** 50 datasets per cell, so differences of a point or two are within noise; one catalog, the default world and logging policy; the pseudoinverse estimator from #27 isn't implemented. The findings above were written before the normalized versions below were added. Reproduce with (about 10 minutes on 4 workers):

```bash
python -m recarena.slate_estimators --slate-sizes 2 3 5 --horizons 1 20 --sizes 1000 5000 --repeats 50 --truth 200000 --workers 4 --output results/independent_ips.md
```

### Normalizing independent IPS (#39)

In 20-step sessions IndependentIPS falls behind SNCascadePDIS, and normalizing is what took CascadePDIS from 70.5% to 26.0% of the true value (slates of 2, "pushes sponsored", 1,000 sessions). Two normalized versions can be asked for by name:

- `SNIndependentIPS` normalizes the weight of each step and slot (the earlier steps' full slate ratios times the slot ratio) over sessions, as `SNCascadePDIS` does. Its denominator needs every active slot's probability, so the logs need `with_slot_log_prob(logs, old)` with no `where`. That costs a few times more quadrature than the nonzero slots alone, under a second for 200 sessions of 20 steps on one core.
- `StepSNIndependentIPS` only normalizes the earlier steps' full slate weights, step by step, and leaves the slot ratios alone (each averages 1 under the logging policy). It needs slot probabilities only where a value isn't zero, and in one-step sessions it is exactly IndependentIPS.

Both are consistent for costs, where independent IPS's assumption holds, and the tests check that against the true value in 3-step sessions. Their columns in [`results/independent_ips.md`](results/independent_ips.md) come from rerunning the command above, which adds them and leaves the other columns unchanged (checked on a small run with the same seed). Until that rerun is in, the table doesn't have them.

### How big is that bias without sampling noise? (#38)

In a one-step session the expected value of IndependentIPS can be computed without importance weights: it is the sum over slots j and items i of the target's chance of item i in slot j times the logging policy's mean reward in slot j given item i there, and the truth uses the target's own mean. `python -m recarena.independent_ips_bias` estimates both from users and slates drawn from each policy, shares the users between the policies so their noise cancels in the difference, and also works out each estimator's per-session variance, so it gives the RMSE at any number of logged sessions. Full tables are in [`results/independent_ips_bias.md`](results/independent_ips_bias.md). What it found, with 1,000,000 users per slate size (shares of the true value, ± standard error from 20 batches):

- **The bias is too small to resolve for every target and slate size tried.** That includes four targets further out than the usual five: "pushes sponsored hard" and three that ignore or prefer low quality items. Every estimate was between -0.07% and +0.16% of the true value, with standard errors of 0.04 to 0.09 points, and none is more than 2.2 standard errors from zero. The two targets that prefer low quality items lean positive at every slate size (+0.07% to +0.16%), so a real bias of about 0.1% there is possible. The handmade 4-item test catalog does show a clear bias, so the effect is real; with 50 items, which item sits in slot j hardly changes what is above it.
- **So the variance it saves wins at any realistic sample size.** For "pushes sponsored" and "much greedier" it would take over 350,000 logged sessions before the bias could outweigh the variance saved, and over 40,000 for "ignores quality" with slates of 2. These are lower bounds, since the bias isn't resolved, and they allow for the noise in both variances (a jackknife over the batches, #64). "Slightly different" saves so little that its bound is only a few thousand sessions, and for "same as logging" and "more personalized" the two standard deviations are too close to tell apart.
- **The computed RMSE matches #37's simulated one.** With slates of 5 and 5,000 sessions, IndependentIPS and CascadePDIS come out at 2.9% and 4.7% for "pushes sponsored" and 2.9% and 4.0% for "much greedier", against 3.0%, 4.7%, 2.9% and 4.3% from 50 simulated datasets.

**Limits:** one-step sessions only; one catalog of 50 items, the default world and logging policy; near greedy targets are in the next section; the conditional means are ratios of batch sums, which adds a bias of order one over the number of times an item appears in a slot, at least a few hundred here. Reproduce with (about 4.5 minutes on one core):

```bash
python -m recarena.independent_ips_bias --slate-sizes 2 3 5 --users 1000000 --batches 20 --seed 4004 --output results/independent_ips_bias.md
```

### Does the bias show up on near greedy targets? (#57)

Yes, but it is still small. The slot probabilities used to refuse policies whose `slate_size - 1` most likely items hold over 60% of the probability. Those rows now use a slower integral, checked against brute force on 7 items to a relative error of 1e-9 with as little as 1e-10 of the probability left outside those items; it refuses rows with less than 1e-12 left. With it, the same calculation was run for the logging policy at temperatures 0.25, 0.1 and 0.05. At 0.05 the top `slate_size - 1` items hold 41%, 74% and 88% of the first step's probability for slates of 2, 3 and 5. Full tables are in [`results/independent_ips_peaked.md`](results/independent_ips_peaked.md). IndependentIPS's reward bias, with 1,000,000 users per slate size (shares of the true value, ± standard error from 20 batches):

| Slate size | Temperature 0.25 | 0.1 | 0.05 |
|---:|---:|---:|---:|
| 2 | -0.05% ± 0.05 | -0.20% ± 0.07 | -0.37% ± 0.09 |
| 3 | -0.16% ± 0.04 | -0.36% ± 0.05 | -0.62% ± 0.06 |
| 5 | -0.14% ± 0.03 | -0.44% ± 0.05 | -0.74% ± 0.08 |

- **It underestimates near greedy targets, and more so the greedier they are.** A second seed (4005) gave -0.19%, -0.27% and -0.36% at temperature 0.1 and -0.49%, -0.50% and -0.69% at 0.05. At 0.25 it gave +0.06%, -0.03% and -0.09%, so the bias there isn't settled.
- **The variance it saves still wins at realistic sample sizes.** At temperatures 0.1 and 0.05, with either seed, it would take over 2 million logged sessions before the bias outweighs it. That number is rough, so the report gives a range (#64): 10 to 26 million sessions for slates of 3 at 0.05 with one seed, and 14 to 56 million with the other. With slates of 5 at 0.05, the RMSE at 5,000 sessions is 6.6% against 125.0% for CascadePDIS. CascadePDIS's own numbers there are rough, since a few huge weights drive them: its standard deviation per session was 88 ± 15 with one seed and 143 ± 40 with the other, and ten of the 1,000,000 sessions gave 72% and 89% of its second moment. The report marks such rows, because their standard errors and ranges can be too small.

**Limits:** as in the section above, plus only one kind of near greedy target (the logging policy's own ranking, sharpened). Reproduce with (about a minute on one core):

```bash
python -m recarena.independent_ips_bias --slate-sizes 2 3 5 --users 1000000 --batches 20 --seed 4004 --temperatures 0.25 0.1 0.05 --output results/independent_ips_peaked.md
```

## What if hidden appeal follows what policies favor?

In the stress test, hidden item appeal is unrelated to anything a policy scores. Two settings, both off by default, link it: `appeal_quality_link` sets the correlation between appeal and item quality (from -1 to 1), and `appeal_sponsored_shift` adds to the appeal of sponsored items. Both reuse the same random draws, so with both at 0 every catalog is unchanged. `python -m recarena.linked_appeal` scores every built-in estimator in six worlds with the informed model. Full tables are in [`results/linked_appeal.md`](results/linked_appeal.md). What it found, with 5,000 sessions and 100 logged datasets per cell over 5 catalogs (mean error as a share of the true value, ± Monte Carlo standard error):

- **Linking appeal moved Direct's bias by a few points but didn't break it.** For "much greedier", Direct's mean error was +0.3% ± 0.2 with no hidden appeal and +3.4% ± 0.3 with unrelated appeal. It fell to -0.0% ± 0.3 when appeal followed quality and rose to +5.1% ± 0.3 when appeal ran against quality. For "pushes sponsored", it was +0.7% ± 0.3 with unrelated appeal and +2.3% ± 0.3 when sponsored items were more appealing.
- **Direct stayed the most accurate on far targets in every world** (RMSE under 6% of the true value, against 15% to 25% for SNPDIS and 22% or more for DR). A likely reason, not checked, is that the informed model already has quality and sponsorship as features, so it can absorb part of a link to them.
- **The weighted estimators don't depend on appeal, but their far target errors still moved between worlds** (SNPDIS mean error on "much greedier" from -2.6% ± 1.8 to -10.8% ± 1.5), because the true values and weights change with the world. This fits the heavy tailed weights in #24.

**Limits:** one link strength each (0.7 and a shift of 1), 5,000 sessions only, rewards only, and only the informed model. A link to something the model can't see, such as a hidden item feature that the target policy reads, would be a harder test. Reproduce with:

```bash
python -m recarena.linked_appeal --catalogs 5 --sizes 5000 --repeats 20 --truth 200000
```

## What if the logged probabilities are slightly wrong?

Every weighting estimator divides by the logging policy's probabilities, and `collect` records them exactly. Outside a simulator they are often estimated. `collect(..., logged_policy=other)` and `relog(logs, other)` record another policy's probabilities for the same sessions, and `recarena.propensity_error.fit_softmax_policy` fits a softmax policy to logged slates by maximum likelihood. `python -m recarena.propensity_error` scores every estimator with nine versions of the logged probabilities: exact, temperature 0.8 to 1.2 (the truth is 1), history weight 0.8 or 1.2 (the truth is 1), and policies fitted to the logs with all three features or with quality only. Full tables are in [`results/propensity_error.md`](results/propensity_error.md). What it found in the default world, with 100 datasets of 5,000 sessions (shift = estimate with wrong probabilities minus estimate with exact ones on the same data, in percent of the true value, ± Monte Carlo standard error):

- **A 10% temperature error moves near targets by a few points, and IPS most.** For "slightly different" with temperature 1.1, IPS shifted by +7.0% ± 0.0, PDIS by +3.3% ± 0.0 and SNPDIS by +1.5% ± 0.0. With temperature 1.2 the shifts were +16.5%, +7.4% and +3.0%. That is several times their RMSE with exact probabilities (1.4%), and it doesn't shrink with more data.
- **DR barely moved for near targets** (at most 0.3 points, in every row), as its "either the model or the weights can be right" property suggests. Direct uses no logged probabilities.
- **Far targets amplify a temperature error, for DR too.** For "much greedier", temperature 1.2 shifted SNPDIS by +5.5% ± 0.4, DR by +25.0% ± 17.8 and IPS by +68.1% ± 15.2. SNPDIS moved least among the estimators that use weights.
- **A wrong history weight hardly mattered** (at most 1.3 points), because the history term is small next to quality here. When fitted, the history weight was also the least precise (1.006 ± 0.139 across datasets, against 1.000 ± 0.010 for quality).
- **Fitting with the right features cost nothing measurable** (every shift within 0.3 points of 0). Leaving out history and sponsorship cost up to +9.1% ± 0.2 for IPS on "more personalized", and +0.3% for DR.
- **A free check flags most of these errors.** With exact probabilities each step's ratio averages to 1, so the per-session sum of (ratio - 1) should be near 0. Testing that at the 5% level flagged 95% to 100% of datasets for every temperature error and for the quality only fit, using the ratios of "same as logging", "slightly different" or "more personalized", and at most 5% with exact or correctly fitted probabilities. It flagged a 20% history weight error in only 23% to 27% of datasets, which fits how little that error moved the estimates.

**Limits:** one catalog, the default world and logging policy, 5,000 sessions, rewards only, and only errors in the policy's own form (a wrong temperature or weight, or a fitted softmax). DR here reuses each target's fitted model across the nine versions, so its numbers differ slightly from `estimate_all`'s DR, which refits. Interval coverage under wrong probabilities waits for #14. Reproduce with:

```bash
python -m recarena.propensity_error --sizes 5000 --repeats 100 --truth 300000
```

## Can budget decisions be made safe?

The stress test scores right and wrong budget decisions together, but the two mistakes cost different things: approving a policy for a budget it breaks can be much worse than rejecting one that fits. `python -m recarena.budget` counts them separately for budgets 10% below and above each policy's true cost, and also decides with a one-sided upper bound on cost, the estimate plus z standard errors from each estimator's per-session influence values (a normal interval), at levels from 80% to 99%. Direct reports no standard error (#22), so it only has the point estimate. Full tables are in [`results/budget.md`](results/budget.md). What it found, with 5,000 sessions and 100 logged datasets per scenario over 5 catalogs (far targets pooled, 200 decisions per budget):

- **Almost every mistake on far targets is a false approval.** With the point estimate, SNPDIS falsely approved the tight budget in 51% to 76% of decisions depending on the scenario, and falsely rejected the loose one in only 4% to 9%. The weighted estimators' estimate was below the true cost in 76% to 93% of datasets, which fits the low session weights in #24.
- **A normal upper bound helps less than its level promises.** Even at 99%, the true cost was above SNPDIS's bound in 42% to 60% of datasets (it should be about 1%), and false approvals were still 12% to 30%, while false rejections rose to 22% to 38%. IPS and SNIPS were worse: 37% to 66% false approvals at 99%.
- **DR's bound worked when its model was informed.** At 95%, the true cost was above it in 4% to 6% of datasets in the three informed scenarios, with no false approvals, but 52% to 62% false rejections. With the uninformed model it was above in 26% to 30%.
- **Direct with the informed model made no mistakes at all**, but with the uninformed model it falsely approved 50% to 70% of tight budgets, and there is no interval to warn about that.
- **Near targets were easy for everyone** (at most 1% of either mistake).

**Limits:** 5,000 sessions only, one budget margin (10%), normal intervals only (other interval methods are #14), and decisions from the same catalog are correlated, so the rough 3.5 point Monte Carlo standard error per rate is optimistic. The bonus in #16, picking a policy under a budget from logs alone, isn't done. Reproduce with:

```bash
python -m recarena.budget --catalogs 5 --sizes 5000 --repeats 20 --truth 200000
```

## Why are the unbiased estimators low on far targets?

The session weight, the product of the slate probability ratios over a session, has expectation exactly 1 under the logging policy, so its mean in a dataset is a free check with a known answer. `weight_diagnostics(importance_ratios(data, target))` reports it, along with the mean cumulative weight at each step (also 1 in expectation). SNIPS divides IPS by the mean session weight, and SNPDIS divides each step of PDIS by that step's mean weight. `python -m recarena.weight_mass` computes it in the four stress test worlds for every target and compares it with the weighted estimators' errors. Full tables are in [`results/weight_mass.md`](results/weight_mass.md). What it found, with 5,000 sessions and 200 logged datasets per world over 5 catalogs:

- **On far targets a typical dataset is missing 14% to 41% of the weight mass** (going by the medians). The median mean session weight was 0.59 to 0.86 for "pushes sponsored" and 0.74 to 0.78 for "much greedier", below 1 in 74% to 89% of datasets. Rare datasets with a huge mean (up to 66) keep the expectation at 1. On near targets the median was 0.999 to 1.001 and the 10th percentile at least 0.99.
- **That is where PDIS's negative average error comes from.** On "pushes sponsored", PDIS's average reward error was -17.8% in datasets with a mean weight below 0.5, -9.6% between 0.5 and 0.9, and +2.6% and +1.0% at 0.9 or more. So the negative average error on far targets reflects heavy tailed weights, not a bug.
- **As a warning sign it mostly says "this target is far".** It never fired below 0.9 on a near target. Within the far targets, where most estimates already have a large error (over 10% of the true value), a mean weight below 0.5 raised PDIS's share of large reward errors only from 69% to 85%, and caught 8% of them. It did more for costs and for IPS and SNIPS.
- **It says nothing about SNPDIS's reward error**, which stayed 5% to 9% low even in datasets with a mean weight of 1.1 or more. Normalizing removes the weight mass effect but leaves another bias.

**Limits:** 5,000 sessions only, the default logging policy only, one threshold for a large error, and datasets from the same catalog share a true value, so they are not independent. Reproduce with:

```bash
python -m recarena.weight_mass --catalogs 5 --size 5000 --repeats 40 --truth 200000
```

## Is far target error a late step effect? (#31)

PDIS and SNPDIS are sums over steps, and so is the true value, so each estimate splits into one term per step, scored against that step's own true value. `python -m recarena.late_steps` does that in the default world, and also scores discounting (gamma 0.9 and 0.7) against truncating the session after 5 or 10 steps, each against its own true value. Full tables are in [`results/late_steps.md`](results/late_steps.md). What it found with 3 catalogs and 120 logged datasets per row, for the default logging policy and a 10% uniform mixture of it, at 1,000, 5,000 and 20,000 sessions:

- **Mostly yes, for SNPDIS.** On far targets steps 1 to 5 added at most 1.4% of the true value to SNPDIS's reward error in every row. Steps 11 to 20 hold only 9% of the true reward, but added about half or more of SNPDIS's error: with default logging at 5,000 sessions, -3.9% of the full -6.9% for "much greedier" and -3.2% of -5.6% for "pushes sponsored". For costs the late half holds 17% of the value and added -9.7% of SNPDIS's -15.2% for "pushes sponsored".
- **PDIS is noisier than it is biased.** Its block errors carry rare huge datasets (+33% ± 37 in one block with mixture logging at 5,000 sessions), so its averages move around more than SNPDIS's.
- **The weight mass drops after the error takes off.** On far targets, each step's own term passed a 20% relative RMSE by step 2 to 5, while the median step mean weight from #24 first fell below 0.9 at step 4 to 9. So a low step mean weight comes too late to say where an estimate stops being trustworthy. On near targets the same threshold was only passed at step 10 or later, where the step's true value is tiny, or never.
- **Truncating saves IPS and SNIPS, discounting is slightly better for the per-decision estimators.** At 5,000 and 20,000 sessions, SNPDIS's relative RMSE on far targets was 3.3% to 7.5% at gamma 0.7 and 4.7% to 11.7% for the first 5 steps, against 14% to 25% for the full value. IPS keeps the whole session weight under discounting, so it stayed at 56% to 631% there, but fell to 14% to 82% for the first 5 steps. The two values ask different questions, so this compares how well each is estimated, not which one to report.

For interval coverage (#14) this means the undiscounted value carries a late step bias that a discounted or truncated value mostly avoids, so a coverage result should say which value it covers.

**Limits:** one world, 3 catalogs, 120 datasets per row (datasets from the same catalog share a true value), a 20% threshold chosen by hand, and costs only at 5,000 sessions. Reproduce with:

```bash
python -m recarena.late_steps --catalogs 3 --sizes 1000 5000 20000 --repeats 40 --truth 300000 --workers 4 --output results/late_steps.md
```

## Which probe should check the logged probabilities? (#29)

The check above tests whether the per-session sum of (ratio - 1) has mean 0, and its power depends on which policy supplies the ratios. `python -m recarena.propensity_check` compares eight probes: the five targets, and three score probes, the claimed logged policy with one weight (history, quality or sponsored) raised by 0.05. As the step shrinks, the score probes measure the score of the logged policy's own weights. It also runs two combined tests: a chi-square **score test** on the three score probes together, and a Bonferroni test over all eight probes. Full tables are in [`results/propensity_check.md`](results/propensity_check.md). What it found in the default world, with 50 datasets per cell (small: a 5% rate has a Monte Carlo standard error of about 3 points), for the default logging policy and a 10% uniform mixture of it, at 1,000 and 5,000 sessions:

- **We recommend the score test.** With exact probabilities it flagged 11 of 200 datasets over the four cells (5.5% ± 1.6, from 2% to 8% per cell), against 4.0% ± 1.4 for Bonferroni. It needs no choice of target, and its power was close to Bonferroni's in every row.
- **It caught every temperature error at 5,000 sessions** with both logging policies. At 1,000 sessions it caught 90% to 100% with default logging and 60% (temperature 1.1) to 100% with mixture logging.
- **Single probes have blind spots.** "Pushes sponsored" flagged temperature errors in 0% to 72% of datasets. The quality probe caught temperature errors (84% to 100%) but never the quality only fit, whose quality weight is fitted, so its score is 0. The history probe caught that fit instead (64% to 100%). The score test covers both.
- **A wrong history weight is hard to see and hardly matters.** The score test flagged it in 6% to 18% of datasets, and it moved SNPDIS by at most 0.2% of the true value.
- **A flag lines up with a large shift.** Over all datasets with wrong probabilities, the score test flagged 84% to 99% of those where SNPDIS moved by more than 2% of the true value on some near target, and 24% to 45% of the rest.
- **It can't see a fitted policy of the wrong form.** At the maximum likelihood fit the score is 0, so with mixture logging a plain softmax fitted with all three features was never flagged by the score test (Bonferroni: 2% at 5,000 sessions). That fit moved SNPDIS by at most 1.1% of the true value here.

**Limits:** 50 datasets per cell, one catalog, the default world, rewards only, SNPDIS only for the shifts, and a 10% uniform mixture as the only logging policy of a different form. Reproduce with:

```bash
python -m recarena.propensity_check --sizes 1000 5000 --repeats 50 --truth 100000 --workers 4 --output results/propensity_check.md
```

## Picking a policy under a budget from logs (#33)

The budget experiment (#16) scores one policy at a time. `python -m recarena.pick` uses each logged dataset to pick one of 16 softmax candidates (history weight 1 or 4, sponsored weight 0 to 1.5, temperature 1 or 0.5): the best estimated reward among those whose cost bound fits the budget, with the cost bound either the point estimate or `budget.upper_bound` at 80% to 99%. It then measures the pick's true reward and cost. In the default world the best reward candidates are also the cheapest, so the budget never binds; this experiment uses the linked appeal world from #9 (`hidden_appeal=1`, `appeal_sponsored_shift=1`), where reward rises with sponsored exposure. Budgets are 2 and 2.5 times the logging policy's true cost. Only IPS, SNIPS, PDIS and SNPDIS are scored, because Direct and DR fit a model per candidate and were too slow for 16 candidates. Full tables are in [`results/pick.md`](results/pick.md). What it found, with 150 logged datasets per row over 5 catalogs (± Monte Carlo standard error):

- **SNPDIS picks break the budget most.** By the point estimate, its pick broke the budget in 43% ± 4 (2×, 1,000 sessions) and 46% ± 4 (2×, 5,000 sessions) of datasets, against 10% ± 2 and 13% ± 3 for IPS. PDIS was close to SNPDIS (34% and 48%).
- **The search did not add to single policy false approvals here, it removed many.** Averaged over truly infeasible candidates, each one's own point estimate passed the budget in 52% to 98% of datasets, and at least one passed in 94% to 100%, yet the picks broke the budget far less often. A plausible reason, not tested here: reward and cost use the same weights, so a candidate whose cost is underestimated usually has its reward underestimated too, and the search passes it over.
- **An upper bound helps IPS and PDIS more than SNPDIS.** At 99%, IPS never broke the budget and PDIS broke it in 1% to 9%, but SNPDIS still broke it in 9% to 17% across the four rows. SNPDIS's cost underestimate on far targets (#16, #31) is a bias, which a wider normal interval doesn't fix.
- **Safety costs reward.** IPS's safe picks gave up 6.5% to 17.9% of the best feasible reward at 99%. With the true costs as the bound, which isolates the reward estimate, SNPDIS had the lowest regret (1.4% ± 0.2 to 6.0% ± 0.5) and IPS the highest (5.0% to 13.4%).

**Limits:** one world chosen so the budget binds, one candidate grid, two budget ratios, 150 datasets per row (a rate near 50% has a standard error of about 4 points), and datasets from the same catalog share true values. Reproduce with:

```bash
python -m recarena.pick --catalogs 5 --sizes 1000 5000 --repeats 30 --truth 100000 --workers 4 --output results/pick.md
```

## Can the logs warn you that an estimate is wrong? (#10)

Outside a simulator there is no true value to compare with. `python -m recarena.warning_signs` computes seven signals that need only the logs, for every logged dataset and target in the five stress test scenarios, and checks whether they are high when an estimator's reward error is large (above 10% of the true value). The signals are the gap between Direct and SNPDIS, the spread across IPS, SNIPS, PDIS, SNPDIS and DR, the two weight diagnostics from #24, the effective sample size (ESS) of the session weights, the largest session weight's share, and the score test from #29. The score is the AUC: the chance that a random case with a large error gets a higher warning than a random case without one, so 0.5 is a coin flip. Full tables for this first run are in [`results/warning_signs_first_run.md`](results/warning_signs_first_run.md). What it found, with 3 catalogs and 40 logged datasets per scenario, catalog and size (± bootstrap standard error):

- **The weight signals mostly say "this target is far".** The ESS share was below 0.2 in (rounded) 100% of far cases and 0% of near ones. That is useful, because SNPDIS's error was large in 73% (1,000 sessions) and 61% (5,000) of far cases and in 0% (rounded) of near ones. But within the far targets that threshold warns about essentially everything, so it can't say which estimates are wrong.
- **The Direct vs SNPDIS gap is the best signal for SNPDIS, and it is far from reliable.** On far targets its AUC was 0.78 ± 0.02 at 1,000 sessions and 0.76 ± 0.02 at 5,000. Warning when the gap is above 0.1 caught 83% and 81% of SNPDIS's large errors, with false alarms on 44% of the other cases at both sizes. Above 0.2 it caught 60% and 46%, with 20% and 17% false alarms.
- **The same gap is weaker for the other estimators.** On far targets its AUC was 0.65 and 0.68 for PDIS, 0.62 and 0.63 for DR, and 0.49 and 0.56 for Direct.
- **No signal predicted Direct's large errors well.** On far targets the six signals other than the gap had AUCs of 0.37 to 0.53. For DR the best were the ESS share (0.66 and 0.67) and the largest weight's share (0.65 and 0.67).
- **The spread across estimators is close to useless within far targets.** Its AUC there was 0.39 to 0.58 over the four estimators scored.
- **A low mean session weight points the wrong way for DR.** On far targets its AUC was 0.32 and 0.31, below a coin flip, so DR's large errors came more often with higher mean weights. The direction was fixed before the run and was not flipped afterwards.
- **The score test behaved as expected.** The logged probabilities are exact here, and it fired on 5.1% of 1,200 datasets. Its AUC on far targets was 0.48 to 0.53.

**Limits:** rewards only, 3 catalogs (the standard errors leave out variation between catalogs), one logging policy, one cutoff for a large error, and thresholds chosen by hand. The far group pools two targets and five scenarios, so part of an AUC can come from telling those apart. Near targets had almost no large errors at 1,000 sessions, so their AUCs are very noisy, and at 5,000 sessions the four scored estimators had none. Combined rules and held-out worlds were not tested. This run took 3,194 s on GitHub Actions. Reproduce with:

```bash
python -m recarena.warning_signs --catalogs 3 --sizes 1000 5000 --repeats 40 --truth 100000 --workers 4 --output results/warning_signs_first_run.md
```

**Does it hold up?** Two options test the first run's findings more fairly. `--costs` scores the same signals against large cost errors. `--held-out` holds out each of the four worlds in turn (hidden appeal on or off, sponsored annoyance on or off), tunes every rule on the other three, and scores it on the held-out world: a single signal gets the threshold that catches 80% of the large errors in the training worlds, and a combined rule is a logistic regression on six signals (all but the score test), fit on the training worlds. Single signals are also scored by their AUC inside each world, so telling worlds apart can't raise it. Full tables are in [`results/warning_signs.md`](results/warning_signs.md). What this second run found on far targets, with 6 catalogs and 30 logged datasets per scenario, catalog and size, at 1,000 and 5,000 sessions (± bootstrap standard error, with the tuned rules held fixed):

- **The Direct vs SNPDIS gap still works for SNPDIS when tuned on other worlds.** Its AUC inside each world, averaged over worlds, was 0.83 ± 0.01 and 0.81 ± 0.01 for rewards and 0.77 ± 0.01 and 0.78 ± 0.01 for costs. A threshold tuned on three worlds caught 80% and 79% of SNPDIS's large reward errors in the held-out world, with false alarms on 31% and 33% of the other cases. For costs it caught 80% at both sizes, with 29% false alarms.
- **A combined rule did not beat the gap.** For SNPDIS's rewards the held-out logistic rule had an AUC of 0.79 ± 0.01 and 0.73 ± 0.01, and 0.82 and 0.79 when fit and scored on the same worlds. For DR it reached 0.70 and 0.71 on rewards, a little above its best single signal, but 0.61 and 0.62 on costs, below the ESS share (0.63 and 0.66). The combined rule's AUC is pooled over worlds, so it is not exactly comparable with the single signals' within-world AUC.
- **Tuning on other worlds failed badly for Direct.** Held out, the combined rule's AUC for Direct's reward error was 0.26 ± 0.01 and 0.27 ± 0.01, worse than a coin flip, against 0.65 and 0.66 in-sample. Direct's large errors sit mostly in one world (81% and 75% of far cases with hidden appeal and annoyance, 0% to 28% in the others), so a rule learned without that world points the wrong way there. No single signal did better than 0.58 for Direct's reward error. For Direct's cost error the gap reached 0.82 ± 0.01 at 5,000 sessions but 0.61 ± 0.02 at 1,000.
- **How well it works depends on the world.** By held-out world, the combined rule's AUC for SNPDIS's rewards ranged from 0.63 to 0.96 at 1,000 sessions and 0.53 to 0.96 at 5,000. In the world with hidden appeal and annoyance it was 0.63 and 0.53, with false alarms on 60% and 74% of the other cases.
- **The weight signals still mostly say "this target is far".** Inside each world their AUCs for SNPDIS's rewards were 0.45 to 0.55. A low mean session weight still points the wrong way for DR (0.33 and 0.32 for rewards, 0.36 and 0.35 for costs). It did warn somewhat of SNPDIS's cost errors (0.60 and 0.64).
- **The score test fired on 4.4% of 1,800 datasets**, as expected with exact probabilities, and its AUC on far targets was 0.47 to 0.58.

**Limits:** only 4 worlds, so each held-out result is 4 folds and a rule can carry over here and still fail on a fifth. The ± leaves out the noise in tuning and the variation between catalogs. One logging policy, one cutoff for a large error, and an 80% catch target chosen by hand. This run took 10,203 s on GitHub Actions. Reproduce with:

```bash
python -m recarena.warning_signs --catalogs 6 --sizes 1000 5000 --repeats 30 --truth 100000 --workers 4 --costs --held-out --output results/warning_signs.md
```

**Summary for the paper.** [`results/warning_signs_summary.md`](results/warning_signs_summary.md) puts the second run's far-target results in one table, with the negative results, what did not run, and the open question of whether the same signals warn when a confidence interval misses (not tested). It quotes only numbers from the two generated reports, and a test checks that.

## Do 95% confidence intervals contain the true value? (#14)

An estimate is only useful for a decision with an honest range around it. `recarena.intervals` builds five kinds of 95% interval from the logged sessions, without refitting anything: the normal interval (the central limit theorem for IPS, PDIS and DR, the delta method for SNIPS and SNPDIS), the percentile and studentized bootstraps, the empirical Bernstein bound (Maurer and Pontil 2009, using the range seen in the logs, so a heuristic rather than a guarantee), and the effective sample size correction of Jeunen et al. (RecSys 2024) for IPS and SNIPS. Direct gets no interval (see #22). `python -m recarena.coverage` checks how often each interval contains the true reward and cost in the four stress test worlds, and how wide it is. Full tables are in [`results/coverage.md`](results/coverage.md). What it found, with 5 catalogs and 500 logged datasets per world, catalog and size (200 for DR, at 1,000 and 5,000 sessions only), pooled over the four worlds, for rewards:

- **On near targets every method is close to 95%.** The normal interval covered 93.8% to 95.2% for every estimator and size. The Bernstein bound covered 100%.
- **On far targets the usual intervals miss most of the time, and more data helps only slowly.** The normal interval covered 31.1%, 35.8% and 38.0% for IPS at 1,000, 5,000 and 20,000 sessions, 33.1% to 37.6% for SNIPS, 60.4% to 63.2% for PDIS and 63.9% to 65.2% for SNPDIS. Twenty times more data raised coverage by 6.9 points for IPS and 1.1 for SNPDIS.
- **The misses are on one side.** At 5,000 sessions, IPS's normal interval lay entirely below the true value in 64.2% of far cases and entirely above it in 0.0%. For SNPDIS the shares were 33.3% and 1.5%. Both the center and the width are to blame: for SNPDIS's rewards the width turned out to matter more (see #35 below).
- **The fixes help only a little.** The studentized bootstrap reached 55.0% to 58.4% for IPS and 73.3% to 74.6% for PDIS and SNPDIS. The ESS correction reached 39.7% to 43.0% for IPS and 45.3% to 46.6% for SNIPS.
- **The Bernstein bound covers by being very wide.** For IPS it covered 76.4% to 86.2% of far cases, with a median width of about 300% of the true value at 5,000 sessions, against 54% for the normal interval.
- **DR's normal interval held up:** 93.7% and 93.8% on far targets, with a median width of 46% of the true value at 5,000 sessions. By scenario it ranged from 90.4% (uninformed model) to 95.9% (hidden item appeal).

**Limits:** one logging policy, one seed, and DR at two sizes only. Datasets from the same catalog share a true value, so the coverage standard errors (about 1 point per cell) are a little optimistic. Widths are medians over cells. This run took about 3.5 hours spread over GitHub Actions runners ([`.github/workflows/coverage.yml`](.github/workflows/coverage.yml), started by pushing a tag named `coverage-run-*`); on one machine the same command resumes from saved parts if it is interrupted. Reproduce with:

```bash
python -m recarena.coverage --sizes 1000 5000 20000 --catalogs 5 --repeats 500 --truth 500000 --resamples 500 --dr-repeats 200 --dr-sizes 1000 5000 --seed 14 --output-dir results/coverage-run
```

## How fast does SNPDIS's far target bias shrink? (#35)

SNPDIS divides by the weights it saw, which makes it steadier than PDIS but biased. `python -m recarena.snpdis_bias` runs no new simulation: it reads the datasets saved by the coverage run above and measures SNPDIS's bias, the actual spread of its estimates, and the standard error its normal interval reports. Full tables are in [`results/snpdis_bias.md`](results/snpdis_bias.md). What it found on the two far targets in the four stress test worlds, with 2,500 logged datasets per cell (5 catalogs, 500 each):

- **The bias is not small next to the standard error at these sizes.** SNPDIS's reward bias was -4.5% to -12.2% of the true value at 1,000 sessions and still -1.9% to -6.9% at 20,000, which is 0.22 to 0.90 of the standard error it reports. For costs it was -11.9% to -25.2% and -5.3% to -14.7%, or 0.90 to 3.60 standard errors. On near targets no bias was larger than 0.21%.
- **It shrinks far more slowly than 1/n.** Between 1,000 and 20,000 sessions it fell about like n^-0.2 to n^-0.3 (fitted rates -0.19 to -0.32 for rewards and -0.18 to -0.28 for costs, each ± 0.06 or less), where the textbook rate for a ratio of means is -1.
- **More data doesn't make coverage worse, because the spread shrinks even more slowly.** Its fitted rates were -0.08 to -0.22, where -0.5 is usual. So the bias fell from 0.38 to 0.28 of the spread for rewards and from 1.02 to 0.72 for costs, averaged over worlds and targets.
- **For rewards, the width loses more coverage than the bias.** The reported standard error was only 0.49 to 0.64 of the actual spread. At 5,000 sessions the normal interval covered 65.2% of the time. Removing the average error raised that to 78.3%, and using the actual spread as the standard error raised it to 96.3%. For costs both matter: 44.5% became 74.5% and 86.0%, and 95.6% with both. These corrections need the truth, so they explain the misses and are not a method you can use.
- **The low estimates are also the ones that look most certain.** An estimate's error and its reported standard error had a correlation of 0.67 to 0.90, which helps explain why the misses are nearly all on the low side.
- **It comes from later steps.** In [`results/late_steps.md`](results/late_steps.md) (#31), steps 1 to 5 added at most 1.4% of the true value to SNPDIS's reward error at any size.

**Limits:** each rate is fitted to only three sizes and need not hold beyond 20,000 sessions. One logging policy: the only numbers for a 10% uniform mixture are in #31's smaller run (120 datasets per row), which is too noisy to say whether mixing changes the rate. The step split comes from that run too. Reproduce with the coverage command above, then:

```bash
python -m recarena.snpdis_bias --coverage-dir results/coverage-run --output results/snpdis_bias.md
```

## Can a width from the logs fix SNPDIS's far target intervals? (#52)

Partly. `python -m recarena.snpdis_widths` tries three widths that need only the logs, plus a baseline that multiplies the usual standard error by a constant. Each has one constant, chosen as the smallest that covers 95% of far target cases in three stress test worlds and scored on the fourth. That choice needs the true values, which real logs don't have. Full tables, with costs and 1,000 sessions, are in [`results/snpdis_widths.md`](results/snpdis_widths.md). For rewards at 5,000 sessions, with 160 logged datasets (4 worlds, 5 catalogs, 8 each):

| Interval | Far coverage | Far width | Far correlation | Near coverage | Near width |
|---|---:|---:|---:|---:|---:|
| normal | 65.6% ± 2.7 | 32.5% | 0.86 | 93.8% ± 1.7 | 5.8% |
| studentized bootstrap | 74.1% ± 2.4 | 40.5% | 0.77 | 93.3% ± 1.8 | 5.8% |
| usual standard error, scaled | 94.1% ± 1.4 | 74.8% | 0.86 | 100.0% | 13.5% |
| upper bound on the variance | 93.1% ± 1.4 | 95.5% | 0.83 | 97.1% ± 1.1 | 7.1% |
| Pareto tail, followed beyond the logs | 93.8% ± 1.5 | 74.3% | 0.53 | 95.0% ± 1.5 | 6.0% |
| weights only, ignoring which outcomes they hit | 93.8% ± 1.3 | 67.6% | 0.09 | 97.9% ± 1.0 | 8.1% |

Width is the median full width as a share of the true value. Correlation is between a dataset's error and its width, so a large one means that low estimates get narrow intervals.

- **Far coverage can be won back, but the interval gets about twice as wide.** All four reached 93% to 94%, against 74.1% for the studentized bootstrap, and their median widths were 68% to 96% of the true value.
- **Most of that comes from being wider, not smarter.** Scaling the usual standard error by 2.1 to 2.4 covered as much. What the other widths save is mostly on near targets, where the usual interval already covered 94%: scaling made it more than twice as wide, and the tail fit left it almost unchanged.
- **The weights only width stops following the estimate down.** Its correlation with the error was 0.09 instead of 0.86.
- **Costs need larger constants.** Scaling took 3.9 to 4.5 there, because the bias matters more. At 5,000 sessions the four covered 90.6% to 94.1% of far cases, with widths of 100% to 115% of the true value.

**Limits:** a small run with one seed and one logging policy. The held-out world shares its catalogs, logging policy and target policies with the other three, so this doesn't show that a constant carries over to other targets. In single held-out worlds far coverage fell as low as 84% for rewards and 82% for costs. Reproduce with the coverage command above (for the true values), then:

```bash
python -m recarena.snpdis_widths --truth-file results/coverage-run/truth.csv --output results/snpdis_widths.md
```

## How it's tested

The tests compare the simulator with values worked out by hand from every possible slate, check the estimators against hand-calculated answers, and confirm that doubly robust stays unbiased even with a deliberately wrong model.

## Where this is going

The goal is a shared, trustworthy place to answer: **which offline evaluation method can I trust, for which kind of recommender problem, and how would I know?**

| Stage | What it adds |
|---|---|
| Now | One simulator, plug-in user models and estimators, and a stress test |
| Next | Benchmarks and stress tests on worlds with other user models |
| Then | Harder worlds, trained RL agents, warnings for when not to trust an estimate |
| Later | Simulators calibrated to public datasets, and a public leaderboard of methods with reproducible results |
| Open question | Choosing policies under budgets and fairness limits when you can only estimate their effects |

This is a direction, not a promise. If you have a better idea, [open an issue](https://github.com/anveshachuri/recarena/issues). Contributions are welcome, and [CONTRIBUTING.md](CONTRIBUTING.md) explains how to start.

## License

Apache-2.0
