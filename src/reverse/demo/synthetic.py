"""Evaluator-side scenario definitions. No estimator imports."""

from dataclasses import dataclass, replace

import numpy as np

from reverse.science.randomness import generator


@dataclass(frozen=True)
class Config:
    """ENU metres, seconds, m/s, Gaussian standard deviations in metres."""

    position: tuple = (1000.0, 2000.0, 5000.0)
    velocity: tuple = (180.0, 60.0, -8.0)
    duration: float = 120.0
    interval: float = 1.0
    sigma: tuple = (10.0, 10.0, 15.0)
    missing: float = 0.3
    seed: int = 42
    irregular: bool = False
    perfect: bool = False
    east_acceleration: float = 0.0
    fixture: str = ""


def generate(cfg: Config, trial: int = 0) -> tuple[list, dict]:
    """Return separate scalar rows and evaluator-only reference arrays."""
    if type(trial) is not int or trial < 0:
        raise ValueError("invalid trial")
    p, v, s = (np.asarray(x, float) for x in (cfg.position, cfg.velocity, cfg.sigma))
    if any(x.shape != (3,) or not np.isfinite(x).all() for x in (p, v, s)) or (s <= 0).any():
        raise ValueError("invalid ENU vectors or sigma")
    if (
        not 0 <= cfg.missing <= 1
        or not np.isfinite([cfg.duration, cfg.interval, cfg.east_acceleration]).all()
        or min(cfg.interval, cfg.duration) <= 0
    ):
        raise ValueError("invalid schedule or mask probability")
    t = np.arange(0, cfg.duration, cfg.interval, dtype=float)
    t = np.append(t[t < cfg.duration], cfg.duration)
    if cfg.irregular:
        t[1:-1] += generator(cfg.seed, 3 * trial).uniform(-0.4, 0.4, len(t) - 2) * np.minimum(
            cfg.interval, cfg.duration - t[1:-1]
        )
    if cfg.fixture == "same":
        t[:] = 0
    if cfg.fixture == "near":
        t *= 1e-9
    truth = p + np.outer(t, v)
    truth[:, 0] += 0.5 * cfg.east_acceleration * t**2
    obs = truth.copy()
    if not cfg.perfect:
        obs += generator(cfg.seed, 3 * trial + 1).normal(size=truth.shape) * s
    keep = generator(cfg.seed, 3 * trial + 2).random(truth.shape) >= cfg.missing
    if cfg.fixture == "few":
        keep.flat[5:] = False
    if cfg.fixture == "axis":
        keep[:, 2] = False
    rows = [
        [float(t[i]), "ENU"[j], float(obs[i, j]), float(s[j])]
        for i, j in zip(*np.nonzero(keep), strict=True)
    ]
    return rows, {"t": t, "theta": np.r_[p, v], "position": truth, "keep": keep}


def scenarios() -> dict[str, Config]:
    base = Config()
    complete = replace(base, missing=0)
    return {
        "A": replace(complete, perfect=True),
        "B": complete,
        "C": base,
        "D": replace(base, missing=0.7),
        "E": replace(base, sigma=(200, 200, 300)),
        "F": replace(complete, fixture="few"),
        "G": replace(complete, fixture="same"),
        "H": replace(complete, fixture="axis"),
        "I": replace(base, irregular=True),
        "J": replace(complete, fixture="near"),
        "K": replace(base, east_acceleration=1.0),
    }
