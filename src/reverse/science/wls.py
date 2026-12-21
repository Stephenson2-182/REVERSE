"""Known-variance independent Gaussian position observations, exact times."""

from dataclasses import astuple

import numpy as np
from scipy.special import gammaincc, ndtri

from reverse.domain import contracts as c
from reverse.science.motion import positions

Z = float(ndtri(0.975))
MAX_CONDITION = 1 / np.sqrt(np.finfo(float).eps)


def analyze(batch: c.ReconstructionInput, times=(), *, position_limit_m: float = 15.0) -> dict:
    """Diagnostic record. A rejected candidate is for validation only, never a published path."""
    if type(batch) is not c.ReconstructionInput:
        raise TypeError("expected normalized measurements")
    if not all(astuple(batch.assumptions)):
        raise ValueError("unsupported model assumptions")
    grid = np.asarray(times, dtype=float)
    if grid.ndim != 1 or not np.isfinite(grid).all() or (grid < 0).any():
        raise ValueError("invalid requested seconds")
    if (
        type(position_limit_m) not in (float, int)
        or not np.isfinite(position_limit_m)
        or position_limit_m <= 0
    ):
        raise ValueError("positive finite position half-width required")
    acceptance = {
        "decision_scope": "epoch_and_requested" if grid.size else "epoch_only",
        "initial_epoch": None,
        "observed_timestamps": None,
        "requested_timestamps": None,
        "entire_interval": None,
        "interval_s": None,
    }
    rows = batch.measurements
    info = {
        "acceptance": acceptance,
        "n": len(rows),
        "status": c.Status.INSUFFICIENT,
        "message": "fewer than six rows",
    }
    if not rows:
        return dict(info, rank=0, dof=0, singular=[], condition=None)
    try:
        with np.errstate(over="raise", divide="raise", invalid="raise"):
            result = _fit(rows, info)
            ranges = {}
            for axis in "ENU":
                observed = [r.t_s for r in rows if r.axis == axis]
                ranges[axis] = [min(observed), max(observed)] if observed else None
            result.update(
                ranges=ranges, warnings=[], parameters_valid=False, trajectory_valid=False
            )
            if "candidate" in result:
                _precision(result, grid, position_limit_m, np.unique([r.t_s for r in rows]))
            return result
    except (np.linalg.LinAlgError, ArithmeticError, ValueError) as error:
        return {
            "acceptance": acceptance,
            "n": len(rows),
            "status": c.Status.NUMERICAL_FAILURE,
            "message": str(error),
        }


def _fit(rows: tuple[c.Measurement, ...], info: dict) -> dict:
    n = len(rows)
    t = np.array([r.t_s for r in rows], float)
    axis = np.array(["ENU".index(r.axis) for r in rows])
    y = np.array([r.value_m for r in rows], float)
    sigma = np.array([r.uncertainty.sigma_m for r in rows], float)
    center = t.min() + np.ptp(t) / 2
    scale = max(float(np.ptp(t)) / 2, 1.0)
    tau = (t - center) / scale
    e = np.eye(3)[axis]
    b = np.column_stack((e, tau[:, None] * e)) / sigma[:, None]
    u, s, vt = np.linalg.svd(b, full_matrices=False)
    rank = int(np.sum(s > max(n, 6) * np.finfo(float).eps * s[0]))
    structural = sum(min(2, len(np.unique(t[axis == i]))) for i in range(3))
    info.update(
        rank=rank,
        structural_rank=structural,
        dof=n - rank,
        singular=s.tolist(),
        center_s=float(center),
        scale_s=scale,
        condition=float(s[0] / s[-1]) if rank == 6 else None,
    )
    if n < 6:
        return info
    if structural < 6:
        return dict(
            info, status=c.Status.NON_IDENTIFIABLE, message="need two distinct times per axis"
        )
    if rank < 6 or info["condition"] > MAX_CONDITION:
        return dict(info, status=c.Status.ILL_CONDITIONED, message="unstable scaled design")
    if n == 6:
        return dict(info, message="no residual degrees of freedom")
    factor = vt.T / s
    beta = factor @ (u.T @ (y / sigma))
    transform = np.eye(6)
    transform[:3, 3:] = -np.eye(3) * (center / scale)
    transform[3:, 3:] /= scale
    theta = transform @ beta
    root = transform @ factor
    covariance = root @ root.T
    se = np.sqrt(np.diag(covariance))
    residual = y - (beta[axis] + tau * beta[3 + axis])
    weighted = residual / sigma
    q = float(weighted @ weighted)
    p = float(gammaincc((n - 6) / 2, q / 2))
    if not all(np.isfinite(a).all() for a in (theta, covariance, q, p)) or (se <= 0).any():
        raise FloatingPointError("unrepresentable uncertainty or fit")
    info.update(
        chi2=q,
        p=p,
        residual_m=residual.tolist(),
        weighted=weighted.tolist(),
        candidate={
            "theta": theta.tolist(),
            "covariance": covariance.tolist(),
            "se": se.tolist(),
            "ci": np.stack([theta - Z * se, theta + Z * se], axis=1).tolist(),
            "factor": factor.tolist(),
        },
    )
    if p < 0.01:
        return dict(
            info, status=c.Status.INCONSISTENT, message="upper-tail probability below 0.01"
        )
    if Z * max(se[3:]) > 1:
        return dict(info, message="velocity half-width above 1 m/s")
    return dict(info, status=c.Status.SUCCESS, message="baseline gates passed")


def mean_se(record: dict, times: np.ndarray) -> np.ndarray:
    """Pointwise fitted-mean standard errors (n,3) in m using the centered factor."""
    f = np.asarray(record["candidate"]["factor"])
    tau = (np.asarray(times) - record["center_s"]) / record["scale_s"]
    return np.linalg.norm(f[:3] + tau[:, None, None] * f[3:], axis=2)


def reconstruct(
    batch: c.ReconstructionInput, times: np.ndarray, *, position_limit_m: float = 15.0
) -> c.ReconstructionResult:
    """Publish trajectory at requested elapsed seconds only after all gates pass."""
    d = analyze(batch, times, position_limit_m=position_limit_m)
    diag = c.Diagnostics("; ".join([d["message"], *d.get("warnings", [])]), d.get("rank"))
    if d["status"] != c.Status.SUCCESS:
        return c.ReconstructionResult(d["status"], diag)
    x = d["candidate"]["theta"]
    v = c.Velocity(*x[3:])
    states = tuple(
        c.EstimatedState(float(t), c.Position(*point.tolist()), v)
        for t, point in zip(times, positions(x, times), strict=True)
    )
    return c.ReconstructionResult(
        c.Status.SUCCESS, diag, c.Parameters(c.Position(*x[:3]), v), states
    )


def _precision(result: dict, grid: np.ndarray, limit: float, observed: np.ndarray) -> None:
    """Separate epoch and requested path gates, using marginal 95% half-widths."""
    times = np.r_[0.0, grid]
    se = mean_se(result, times)
    if not np.isfinite(se).all():
        raise FloatingPointError("unrepresentable position uncertainty")
    half = Z * se
    valid = (half <= limit).all(axis=1)
    fit_ok = result["status"] == c.Status.SUCCESS
    # The norm of an affine row is convex. Endpoints bound every marginal
    # half-width throughout this closed interval under constant velocity.
    span = grid if grid.size else observed
    interval = np.array([span.min(), span.max()])
    widths = Z * mean_se(result, np.r_[observed, interval])
    if not np.isfinite(widths).all():
        raise FloatingPointError("unrepresentable interval uncertainty")
    result["acceptance"].update(
        initial_epoch=bool(fit_ok and valid[0]),
        observed_timestamps=bool(fit_ok and (widths[:-2] <= limit).all()),
        requested_timestamps=bool(fit_ok and valid[1:].all()) if grid.size else None,
        entire_interval=bool(fit_ok and (widths[-2:] <= limit).all()),
        interval_s=interval.tolist(),
        observed_count=int(observed.size),
        interval_basis="requested" if grid.size else "observed",
        interval_max_half95_m=widths[-2:].max(axis=0).tolist(),
    )
    bounds = np.array(list(result["ranges"].values()))
    outside = (times[:, None] < bounds[:, 0]) | (times[:, None] > bounds[:, 1])
    for j, axis in enumerate("ENU"):
        if outside[0, j]:
            result["warnings"].append(f"{axis}: extrapolation at initial epoch")
        count = int(outside[1:, j].sum())
        if count:
            result["warnings"].append(f"{axis}: extrapolation at {count} requested times")
    result.update(
        position_limit_m=limit,
        epoch_se_m=se[0].tolist(),
        epoch_half95_m=half[0].tolist(),
        requested_s=grid.tolist(),
        position_se_m=se[1:].tolist(),
        position_half95_m=half[1:].tolist(),
        extrapolated=outside[1:].tolist(),
        parameters_valid=bool(fit_ok and valid[0]),
        trajectory_valid=bool(fit_ok and valid[1:].all() and grid.size),
        reliable_times=(valid[1:] & fit_ok).tolist(),
    )
    if fit_ok and not valid.all():
        result.update(
            status=c.Status.INSUFFICIENT,
            message="position interval exceeds configured half-width",
        )
