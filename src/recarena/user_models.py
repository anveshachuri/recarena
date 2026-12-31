"""How simulated users behave: what they click, how their tastes change, when they leave.

Pass one to ``SimConfig(user_model=...)``. The default, ``CascadeUsers``, is the behavior
every published result uses. To write your own, subclass it and override what you want to
change (issue #7). A model is shared by every session and copied to worker processes, so
keep per-user state in the simulator, not on the model.

The simulator keeps doing the rest: who is still there, rewards, costs, repeated items, and
the click history and miss count that policies observe.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from .simulator import BatchSimulator


@dataclass(frozen=True)
class CascadeUsers:
    """Look down the slate and stop at the first click."""

    def choose(self, sim: BatchSimulator, slates: np.ndarray, repeated: np.ndarray) -> np.ndarray:
        """Slot each user clicks, or -1 for none. Shape (n,), integers.

        ``repeated`` (n, slate_size) marks items already shown higher in the same slate. Those
        can't be clicked, and neither can anything by users who have left (``~sim.alive``).
        """
        n, k = slates.shape
        slot = np.full(n, -1)
        browsing = sim.alive.copy()
        for j in range(k):
            looks = sim.rng.random(n) < sim.config.examine_decay**j
            clicks = sim.rng.random(n) < sim.click_probability(slates[:, j])
            hit = browsing & looks & clicks & ~repeated[:, j]
            slot[hit] = j
            browsing &= ~hit
        return slot

    def update(self, sim: BatchSimulator, slates: np.ndarray, clicked_item: np.ndarray) -> None:
        """Change ``sim.interest`` and ``sim.fatigue`` after a step. ``clicked_item`` is -1 for no click."""
        c = sim.config
        # Showing a topic tires the user of it, whether or not they click.
        shown_topics = sim.catalog.topics[slates].mean(axis=1)
        sim.fatigue = c.fatigue_decay * sim.fatigue + c.fatigue_rate * shown_topics
        clicked = clicked_item >= 0
        clicked_topics = sim.catalog.topics[clicked_item[clicked]]
        sim.interest[clicked] = (1.0 - c.interest_drift) * sim.interest[clicked] + c.interest_drift * clicked_topics

    def leave_chance(self, sim: BatchSimulator, clicked: np.ndarray, sponsored_share: np.ndarray) -> np.ndarray:
        """Chance that each user leaves after this step. ``sim.misses`` already counts it.

        Users may give up after a miss, and they give up sooner after several.
        """
        c = sim.config
        chance = c.leave_base + c.leave_per_miss * sim.misses + c.sponsored_annoyance * sponsored_share
        return np.where(clicked, 0.0, np.clip(chance, 0.0, 1.0))


@dataclass(frozen=True)
class ChoiceUsers(CascadeUsers):
    """Compare the whole slate and pick one item or nothing (multinomial logit).

    An item's odds against picking nothing are its click odds times ``examine_decay ** slot``,
    so an item alone in the first slot is clicked as often as with ``CascadeUsers``. Items lower
    in the slate draw clicks away from higher ones, which breaks the assumption behind
    CascadePDIS. PDIS doesn't need it. Interests, fatigue and leaving work as in ``CascadeUsers``.
    """

    def choose(self, sim: BatchSimulator, slates: np.ndarray, repeated: np.ndarray) -> np.ndarray:
        n, k = slates.shape
        click = np.column_stack([sim.click_probability(slates[:, j]) for j in range(k)])
        odds = click / (1.0 - click) * sim.config.examine_decay ** np.arange(k) * ~repeated
        edges = np.cumsum(odds, axis=1) / (1.0 + odds.sum(axis=1, keepdims=True))
        slot = np.sum(sim.rng.random(n)[:, None] >= edges, axis=1)
        return np.where(sim.alive & (slot < k), slot, -1)
