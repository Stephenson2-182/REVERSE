"""Analytic controls and integration tests for the synthetic baseline."""

import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest
from scipy.stats import norm

from experiments.baseline.evaluate import score
from experiments.baseline.run import worker
from experiments.baseline.synthetic import Config, generate, scenarios
from reverse.application.worker import decode
from reverse.domain.contracts import Status
from reverse.science.motion import positions
from reverse.science.wls import analyze, mean_se, reconstruct


def test_motion():
    np.testing.assert_array_equal(
        positions([3, 4, 5, 2, -1, 0], [0, 2]), [[3, 4, 5], [7, 2, 5]]
    )
    with pytest.raises(ValueError):
        positions([1] * 6, [-1])


def test_exact_and_reordered():
    rows, truth = generate(scenarios()["A"])
    assert len(rows) == 363
    assert truth["t"][[0, -1]].tolist() == [0, 120]
    for selected in [rows, rows[::-1], rows[::2]]:
        d = analyze(decode(selected))
        assert d["status"] == Status.SUCCESS
        np.testing.assert_allclose(d["candidate"]["theta"], truth["theta"], rtol=0, atol=1e-8)
        assert max(abs(x) for x in d["weighted"]) < 1e-9
        published = reconstruct(decode(selected), np.array([0, 120]))
        assert published.trajectory[1].position.up_m == pytest.approx(4040, abs=1e-8)


def test_weighted_analytic():
    # Two independent readings at zero give a weighted mean .4 of variance .8.
    rows = [[t, a, y, s] for a in "ENU" for t, y, s in [(0, 0, 1), (0, 2, 2), (20, 4, 1)]]
    d = analyze(decode(rows))
    assert d["status"] == Status.SUCCESS
    assert d["dof"] == 3
    assert d["chi2"] == pytest.approx(2.4)
    f = d["candidate"]
    np.testing.assert_allclose(f["theta"], [0.4] * 3 + [0.18] * 3, rtol=1e-12)
    cov = np.array(f["covariance"])
    np.testing.assert_allclose(
        cov[np.ix_([0, 3], [0, 3])], [[0.8, -0.04], [-0.04, 1.8 / 400]], atol=1e-13
    )
    np.testing.assert_allclose(
        f["ci"][0], norm.interval(0.95, loc=0.4, scale=np.sqrt(0.8)), atol=1e-12
    )
    np.testing.assert_allclose(
        mean_se(d, np.array([0, 10, 20]))[:, 0] ** 2, [0.8, 0.45, 1], atol=1e-12
    )
    assert d["weighted"][1] == pytest.approx(0.8)
    shifted = analyze(decode([[t + 100, a, y, s] for t, a, y, s in rows]))
    assert shifted["candidate"]["theta"][0] == pytest.approx(0.4 - 18)


@pytest.mark.parametrize(
    "key,status",
    [
        ("F", Status.INSUFFICIENT),
        ("G", Status.NON_IDENTIFIABLE),
        ("H", Status.NON_IDENTIFIABLE),
        ("J", Status.INSUFFICIENT),
        ("K", Status.INCONSISTENT),
        ("E", Status.INSUFFICIENT),
    ],
)
def test_failures(key, status):
    rows, _ = generate(scenarios()[key])
    result = reconstruct(decode(rows), np.array([0]))
    assert result.status == status
    assert result.parameters is None and not result.trajectory


def test_edge_cases():
    assert analyze(decode([]))["status"] == Status.INSUFFICIENT
    rows = [[t, a, 1, 1] for a in "ENU" for t in (0, 1)]
    assert analyze(decode(rows))["dof"] == 0
    assert analyze(decode(rows))["status"] == Status.INSUFFICIENT
    tiny = [[t, a, 1, 1e-320] for a in "ENU" for t in (0, 1, 2)]
    assert analyze(decode(tiny))["status"] == Status.NUMERICAL_FAILURE
    batch = decode(rows)
    with pytest.raises(ValueError):
        analyze(replace(batch, assumptions=replace(batch.assumptions, exact_times=False)))


@pytest.mark.parametrize(
    "bad",
    [
        [[0, "E", 1, 0]],
        [[0, "N", 1, -1]],
        [[1, "U", None, 1]],
        {"truth": []},
        [[0, "E", 1, 2, 42]],
    ],
)
def test_schema(bad):
    with pytest.raises((TypeError, ValueError)):
        decode(bad)


def test_reproducible():
    cfg = Config(irregular=True)
    a, truth = generate(cfg)
    assert a == generate(cfg)[0] and a != generate(cfg, 1)[0]
    assert np.all(np.diff(truth["t"]) > 0)
    assert np.ptp(np.diff(truth["t"])) > 0
    assert np.any(truth["keep"].sum(1) == 1)
    assert generate(Config(missing=1))[0] == []
    for cfg in [Config(interval=0), Config(missing=2), Config(sigma=(1, -2, 3))]:
        with pytest.raises(ValueError):
            generate(cfg)


def test_only_numeric_rows_cross_process(tmp_path):
    rows, truth = generate(Config())
    with worker() as solve:
        before = solve(rows)
    truth["theta"][:] = 0
    truth["position"][:] = 0
    file = tmp_path / "truth.json"
    file.write_text("hidden")
    with worker() as solve:
        assert solve(rows) == before
        with pytest.raises(ValueError):
            solve({"seed": 42, "rows": rows})
    probe = "import sys; from reverse.application.worker import restrict; sys.addaudithook(restrict); open(sys.argv[1])"
    denied = subprocess.run(
        [sys.executable, "-I", "-c", probe, str(file)],
        text=True,
        capture_output=True,
        check=False,
    )
    assert denied.returncode != 0 and "PermissionError" in denied.stderr


def test_metrics():
    rows, truth = generate(scenarios()["A"])
    fit = analyze(decode(rows))
    truth["position"] += np.array([3, 4, 0])
    truth["keep"][0] = False
    m = score(fit, truth)["metrics"]
    assert m["rmse"] == pytest.approx(5)
    assert m["empty_time_rmse"] == pytest.approx(5)
    assert m["missing_scalar_rmse"] == pytest.approx(5 / np.sqrt(3))
    np.testing.assert_allclose(m["mae"], [3, 4, 0], atol=1e-8)
    assert score({}, truth) == {}


def test_near_time_precision_and_numerical_cutoffs():
    rows, _ = generate(scenarios()["J"])
    fit = analyze(decode(rows))
    assert fit["rank"] == 6 and 1e7 < fit["condition"] < 1 / np.sqrt(np.finfo(float).eps)
    assert min(fit["candidate"]["se"][3:]) > 1e7
    tighter = decode([[t / 10, a, y, s] for t, a, y, s in rows])
    result = reconstruct(tighter, np.array([0]))
    assert result.status == Status.ILL_CONDITIONED and not result.trajectory
    assert analyze(tighter)["structural_rank"] == 6


def test_experiment_outputs(tmp_path, monkeypatch):
    import hashlib
    import json

    from experiments.baseline import run

    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "plot_cache"))
    run.run("demo")
    obs = tmp_path / "observations" / "C.json"
    fit = json.loads((tmp_path / "solver" / "C.json").read_text())
    assert fit["sha256"] == hashlib.sha256(obs.read_bytes()).hexdigest()
    assert all(len(r) == 4 for r in json.loads(obs.read_text()))
    assert (tmp_path / "hidden" / "C.json").exists()
    assert (tmp_path / "observations" / "C.csv").read_text().splitlines()[
        0
    ] == "sensor_id,t_s,axis,value_m,sigma_m"
    with run.worker() as solve:
        run.single(solve, "K", scenarios()["K"])
        run.monte(solve, count=5, controls=3)
        run.sensitivity(solve, repeats=4)
    summary = json.loads((tmp_path / "evaluation" / "monte.json").read_text())
    assert sum(summary["status"].values()) == 5
    assert summary["accelerated_flags"] == 3
    assert all(
        low <= p <= high
        for (low, high), p in zip(summary["wilson95"], summary["coverage"], strict=True)
    )
    for ext, signature in [("pdf", b"%PDF"), ("png", b"\x89PNG")]:
        files = list((tmp_path / "figures").glob("*." + ext))
        assert len(files) == 9
        assert all(f.read_bytes().startswith(signature) for f in files)
