"""One sensor, constant ambient, independent known Gaussian sigma in °C."""

import numpy as np
from scipy.optimize import least_squares
from scipy.special import gammaincc


def temperature(t, ambient, theta):
    initial, a, b = theta
    return initial + (a / b - (initial - ambient)) * (-np.expm1(-b * t))


def fit(rows: list, ambient: float) -> dict:
    out = {"status": "insufficient evidence", "n": len(rows)}
    if not np.isfinite(ambient) or ambient < -273.15:
        raise ValueError("Invalid ambient °C")
    if not rows:
        return out
    t, y, s = np.array(rows, float).T
    if (
        not np.isfinite([t, y, s]).all()
        or min(t) < 0
        or min(s) <= 0
        or min(y) < -273.15
        or len(set(t)) != len(t)
    ):
        raise ValueError("Invalid or duplicate thermal observation")
    if len(t) < 6 or np.ptp(t) <= 0:
        return out

    def residual(x):
        return (y - temperature(t, ambient, x)) / s

    span = np.ptp(t)
    start = y[np.argmin(t)]
    candidates = []
    for scale in (0.2, 1.0, 5.0):
        b = scale / span
        a = max(1e-6, (y[np.argmax(t)] - start) / span + b * (y.mean() - ambient))
        sol = least_squares(
            residual,
            [start, a, b],
            bounds=([-273.15, 0, 1e-12], np.inf),
            x_scale="jac",
            max_nfev=1200,
        )
        if sol.success:
            candidates.append(sol)
    if not candidates:
        return dict(out, status="optimizer failed")
    best = min(candidates, key=lambda x: x.cost)
    initial, a, b = best.x
    j = best.jac
    rank = int(np.linalg.matrix_rank(j))
    q = float(2 * best.cost)
    p = float(gammaincc((len(t) - 3) / 2, q / 2))
    out.update(rank=rank, chi2=q, dof=len(t) - 3, p=p, residual_C=(best.fun * s).tolist())
    if p < 0.01:
        return dict(out, status="model mismatch")
    if rank < 3 or best.active_mask.any():
        return dict(out, status="unidentified or boundary solution")
    condition = float(np.linalg.cond(j / np.linalg.norm(j, axis=0)))
    if not np.isfinite(condition) or condition > 1e5:
        return dict(out, status="ill conditioned")
    out["scaled_condition"] = condition
    inv = np.linalg.pinv(j)
    cov = inv @ inv.T
    widths = 1.95996398454 * np.sqrt(np.diag(cov))
    if (
        not np.isfinite(widths).all()
        or widths[2] >= b
        or widths[1] >= a
        or initial - widths[0] < -273.15
    ):
        return dict(out, status="insufficient parameter precision")
    grid = np.linspace(min(t), max(t), 161)
    decay = np.exp(-grid * b)
    jac = np.column_stack(
        [
            decay,
            (1 - decay) / b,
            -a * (1 - decay) / b**2 + (a / b - initial + ambient) * grid * decay,
        ]
    )
    hw = 1.95996398454 * np.linalg.norm(jac @ inv, axis=1)
    ci = [[float(x), float(x - h), float(x + h)] for x, h in zip(best.x, widths, strict=True)]
    ci.append([float(1 / b), float(1 / ci[2][2]), float(1 / ci[2][1])])
    out.update(
        status="success",
        parameters=dict(zip(["T0 °C", "a °C/s", "b 1/s", "tau s"], ci, strict=True)),
        curve=np.column_stack([grid, temperature(grid, ambient, best.x), hw]).tolist(),
    )
    return out
