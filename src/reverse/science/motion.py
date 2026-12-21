"""Short balanced-flight segment in a fixed ENU frame. No forces or maneuvers."""

import numpy as np
from numpy.typing import ArrayLike, NDArray


def positions(theta: ArrayLike, times: ArrayLike) -> NDArray[np.float64]:
    """Map [p0 (m), v (m/s)] and n elapsed seconds to n by 3 positions (m)."""
    x, t = np.asarray(theta, dtype=float), np.asarray(times, dtype=float)
    if (
        x.shape != (6,)
        or t.ndim != 1
        or not np.isfinite(x).all()
        or not np.isfinite(t).all()
        or (t < 0).any()
    ):
        raise ValueError("expected six finite parameters and finite nonnegative times")
    with np.errstate(over="raise"):
        return x[:3] + t[:, None] * x[3:]
