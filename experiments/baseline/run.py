"""Local experiment driver. The worker receives numeric rows over stdin."""

import csv
import hashlib
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import asdict, replace
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .evaluate import score, summary
from .synthetic import Config, generate, scenarios

ROOT = Path(__file__).resolve().parents[1] / "results"


def save(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, default=lambda x: x.tolist(), allow_nan=False, indent=2),
        encoding="utf8",
    )


@contextmanager
def worker():
    """Start clean isolated interpreter, no evaluator imports or case files."""
    with (
        TemporaryDirectory() as folder,
        subprocess.Popen(
            [sys.executable, "-I", "-m", "reverse.application.worker"],
            cwd=folder,
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as proc,
    ):

        def solve(rows):
            proc.stdin.write(json.dumps(rows, allow_nan=False) + "\n")
            proc.stdin.flush()
            reply = proc.stdout.readline()
            if not reply:
                raise RuntimeError("solver terminated")
            result = json.loads(reply)
            if "error" in result:
                raise ValueError(result["error"])
            return result

        try:
            yield solve
        finally:
            proc.stdin.close()


def trial(solve, cfg: Config, i: int) -> dict:
    rows, truth = generate(cfg, i)
    d = solve(rows)
    item = {"acceptance": d["acceptance"], "trial": i, "status": d["status"], "n": d["n"]}
    if "candidate" in d:
        item.update(score(d, truth)["metrics"], se=d["candidate"]["se"])
        stationary = np.array([np.mean([r[2] for r in rows if r[1] == a]) for a in "ENU"])
        item["stationary_rmse"] = np.sqrt(
            np.mean(np.sum((truth["position"] - stationary) ** 2, axis=1))
        )
    return item


def monte(solve, count: int = 2000, controls: int = 200) -> None:
    from .plots import histogram

    trials = [trial(solve, Config(), i) for i in range(1, count + 1)]
    result = summary(trials)
    result["acceptance_scope"] = "epoch_only"
    result["observed_times_accepted"] = sum(
        r["acceptance"]["observed_timestamps"] is True for r in trials
    )
    result["observed_span_accepted"] = sum(
        r["acceptance"]["entire_interval"] is True for r in trials
    )
    result["stationary_mean_rmse"] = np.mean(
        [r["stationary_rmse"] for r in trials if "stationary_rmse" in r]
    )
    result["precision_counts"] = {
        str(limit): sum(
            1 for r in trials if "se" in r and 1.959963984540054 * max(r["se"][3:]) <= limit
        )
        for limit in [0.5, 1, 2]
    }
    save(ROOT / "evaluation" / "trials.json", trials)
    accelerated = [trial(solve, scenarios()["K"], i) for i in range(2001, 2001 + controls)]
    result["accelerated_flags"] = sum(
        t["status"] == "inconsistent_observations" for t in accelerated
    )
    save(ROOT / "evaluation" / "monte.json", result)
    print("Monte Carlo", result, flush=True)
    histogram(ROOT, trials)


def sensitivity(solve, repeats: int = 100) -> None:
    from .plots import sweep

    for name, levels, offset in [
        ("missing", [0, 0.1, 0.3, 0.5, 0.7, 0.9], 3000),
        ("noise", [0.25, 0.5, 1, 2, 5, 10, 20], 4000),
    ]:
        series = []
        for level in levels:
            cfg = (
                replace(Config(), missing=level)
                if name == "missing"
                else replace(Config(), sigma=tuple(level * s for s in Config().sigma))
            )
            sample = [trial(solve, cfg, offset + i) for i in range(repeats)]
            errors = [r["rmse"] for r in sample if "rmse" in r]
            series.append(
                {
                    "level": level,
                    "mean": np.mean(errors),
                    "se": np.std(errors, ddof=1) / np.sqrt(len(errors)),
                    "acceptance_scope": "epoch_only",
                    "observed_span_accepted": sum(
                        r["acceptance"]["entire_interval"] is True for r in sample
                    ),
                    "accepted": sum(r["status"] == "success" for r in sample),
                    "computable": len(errors),
                    "rmse": errors,
                }
            )
        save(ROOT / "evaluation" / f"{name}.json", series)
        sweep(ROOT, name, series, repeats)


def single(solve, key: str, cfg: Config) -> None:
    from .plots import figures

    rows, truth = generate(cfg)
    observation = ROOT / "observations" / f"{key}.json"
    save(observation, rows)
    with observation.with_suffix(".csv").open("w", newline="", encoding="utf8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["sensor_id", "t_s", "axis", "value_m", "sigma_m"])
        writer.writerows(["S1", *row] for row in rows)
    fit = solve(rows)
    fit["sha256"] = hashlib.sha256(observation.read_bytes()).hexdigest()
    save(ROOT / "solver" / f"{key}.json", fit)
    save(ROOT / "hidden" / f"{key}.json", dict(config=asdict(cfg), **truth))
    evaluation = score(fit, truth)
    save(ROOT / "evaluation" / f"{key}.json", evaluation)
    print(
        key,
        fit["status"],
        fit["acceptance"],
        fit["n"],
        fit["message"],
        "diagnostic RMSE (m)",
        evaluation.get("metrics", {}).get("rmse"),
        flush=True,
    )
    if key == "C" and "candidate" in fit:
        print("Parameter       True      Estimate     Absolute error      95% CI")
        candidate = fit["candidate"]
        for j, label in enumerate(["x0 m", "y0 m", "z0 m", "vx m/s", "vy m/s", "vz m/s"]):
            lo, hi = candidate["ci"][j]
            print(
                f"{label:9} {truth['theta'][j]:10.3f} {candidate['theta'][j]:13.5f} {evaluation['metrics']['absolute'][j]:14.5f}   [{lo:.5f}, {hi:.5f}]"
            )
    if key in ("C", "K") and evaluation:
        figures(ROOT, key, truth, rows, fit, evaluation)


def run(command: str) -> None:
    os.environ["MPLCONFIGDIR"] = str(ROOT / "plot_cache")
    save(
        ROOT / "hidden" / "protocol.json",
        {
            "config": asdict(Config()),
            "streams": "3*i + 0 schedule, 1 noise, 2 mask",
            "baseline": [1, 2000],
            "accelerated": [2001, 2200],
            "missing": [3000, 3099],
            "noise": [4000, 4099],
            "frame": "ENU SI, time zero at start",
            "precision_mps": 1,
            "position_limit_m": 15,
            "acceptance_scope": "epoch_only",
            "alpha": 0.01,
            "python": sys.version,
            "packages": {p: version(p) for p in ("reverse", "numpy", "scipy", "matplotlib")},
        },
    )
    with worker() as solve:
        if command == "monte-carlo":
            monte(solve)
        elif command == "demo":
            single(solve, "C", Config())
        else:
            for key, cfg in scenarios().items():
                single(solve, key, cfg)
            sensitivity(solve)
    print("Saved to", ROOT)
