"""Score a completed diagnostic fit against evaluator-only arrays."""

import numpy as np
from scipy.stats import binomtest

from reverse.science.motion import positions
from reverse.science.wls import Z, mean_se


def score(record: dict, truth: dict) -> dict:
    """All quantities at the scheduled times, including gaps. No residuals used."""
    if "candidate" not in record:
        return {}
    fit = record["candidate"]
    x = np.array(fit["theta"])
    delta = x - truth["theta"]
    t = truth["t"]
    path = positions(x, t)
    error = path - truth["position"]
    se = mean_se(record, t)
    distance = np.linalg.norm(error, axis=1)
    keep = truth["keep"]

    def rms(a):
        return float(np.sqrt(np.mean(a**2))) if a.size else None

    ci = np.array(fit["ci"])
    metrics = {
        "bias_sample": delta,
        "absolute": np.abs(delta),
        "position_error_m": np.linalg.norm(delta[:3]),
        "velocity_error_mps": np.linalg.norm(delta[3:]),
        "rmse": rms(distance),
        "axis_rmse": np.sqrt(np.mean(error**2, axis=0)),
        "mae": np.abs(error).mean(axis=0),
        "mean_distance_m": distance.mean(),
        "max_m": distance.max(),
        "missing_scalar_rmse": rms(error[~keep]),
        "observed_scalar_rmse": rms(error[keep]),
        "observed_time_rmse": rms(distance[keep.any(axis=1)]),
        "empty_time_rmse": rms(distance[~keep.any(axis=1)]),
        "partial_or_empty_rmse": rms(distance[~keep.all(axis=1)]),
        "covered": (ci[:, 0] <= truth["theta"]) & (truth["theta"] <= ci[:, 1]),
        "point_coverage": (np.abs(error) <= Z * se).mean(axis=0),
    }
    return {
        "metrics": metrics,
        "path": path,
        "error": error,
        "mean_se": se,
        "band95": np.stack([path - Z * se, path + Z * se], axis=2),
    }


def summary(trials: list) -> dict:
    """Unfiltered computable candidates, with acceptance reported independently."""
    from collections import Counter

    counts = Counter(x["status"] for x in trials)
    ok = counts["success"]
    fits = [x for x in trials if "rmse" in x]
    d = np.array([x["bias_sample"] for x in fits])
    se = np.array([x["se"] for x in fits])
    covered = np.array([x["covered"] for x in fits])
    rmse = np.array([x["rmse"] for x in fits])
    accepted = [x["status"] == "success" for x in fits]
    intervals = [
        tuple(binomtest(int(k), len(fits)).proportion_ci(method="wilson"))
        for k in covered.sum(0)
    ]
    return {
        "status": counts,
        "n": len(trials),
        "computable": len(fits),
        "success": ok / len(trials),
        "failure": (len(trials) - ok) / len(trials),
        "bias": d.mean(0),
        "mean_absolute": np.abs(d).mean(0),
        "sd": d.std(0, ddof=1),
        "theory_rms_se": np.sqrt((se**2).mean(0)),
        "coverage": covered.mean(0),
        "wilson95": intervals,
        "accepted_coverage": covered[accepted].mean(0) if ok else None,
        "mean_width": 2 * Z * se.mean(0),
        "mean_rmse": rmse.mean(),
        "sd_rmse": rmse.std(ddof=1),
        "quantiles_025_25_50_75_975": np.quantile(rmse, [0.025, 0.25, 0.5, 0.75, 0.975]),
    }
