from recarena.env import SlateRecEnv
from recarena.simulator import SimConfig


def _env(**overrides):
    values = {"leave_base": 0.0, "leave_per_miss": 0.0, **overrides}
    env = SlateRecEnv(config=SimConfig(**values))
    env.reset(seed=0)
    return env


def test_horizon_is_terminated_not_truncated():
    env = _env(horizon=2)
    _, _, terminated, truncated, _ = env.step(env.action_space.sample())
    assert not terminated
    assert not truncated
    _, _, terminated, truncated, _ = env.step(env.action_space.sample())
    assert terminated
    assert not truncated


def test_early_leave_is_terminated_not_truncated():
    env = _env(horizon=20, leave_base=1.0)
    _, _, terminated, truncated, _ = env.step(env.action_space.sample())
    assert terminated
    assert not truncated
