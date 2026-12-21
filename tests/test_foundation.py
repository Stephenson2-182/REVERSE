import subprocess
import sys
from dataclasses import FrozenInstanceError, fields
from importlib import import_module

import numpy as np
import pytest

from reverse import __main__ as cli
from reverse import __version__
from reverse.domain import contracts as c
from reverse.science.randomness import generator

source = c.Source("file", "sensor", "row")
sigma = c.Uncertainty(2)
row = c.Measurement(0, c.Axis.EAST, 0, sigma)
flags = c.ModelAssumptions(True, True, True, True)
p = c.Position(1, 2, 3)
v = c.Velocity(2, 3, -1)
params = c.Parameters(p, v)
state = c.EstimatedState(1, p, v)


def test_modules():
    for name in [
        "domain",
        "application",
        "storage",
        "ingestion",
        "temporal",
        "science",
        "language",
        "graph",
        "ui",
        "reporting",
    ]:
        assert import_module("reverse." + name)


@pytest.mark.parametrize(
    "args,expected",
    [
        ([], ["Phase 1", "Python", "numpy", "scipy", "unavailable"]),
        (["--version"], [__version__]),
        (["--check"], ["numerical libraries: OK", "virtual environment: OK"]),
    ],
)
def test_cli(args, expected):
    result = subprocess.run(
        [sys.executable, "-m", "reverse", *args], capture_output=True, text=True, check=True
    )
    assert all(word in result.stdout for word in expected)


def test_unhealthy(monkeypatch):
    monkeypatch.setattr(sys, "prefix", sys.base_prefix)
    assert not cli.check()


def test_missing_dependency(monkeypatch):
    def missing(name):
        raise cli.PackageNotFoundError(name)

    monkeypatch.setattr(cli, "version", missing)
    monkeypatch.setattr(sys, "argv", ["reverse", "--check"])
    assert cli.main() == 1


def test_missing_is_distinct_from_zero():
    missing = c.Measurement(1, c.Axis.UP, None, None)
    assert c.Observation(source, missing, "gap").measurement.value_m is None
    assert c.Observation(source, row).measurement.value_m == 0
    with pytest.raises(ValueError):
        c.Observation(source, missing)
    with pytest.raises(ValueError):
        c.Observation(source, row, "gap")
    with pytest.raises(ValueError):
        c.ReconstructionInput((missing,), flags)
    with pytest.raises(ValueError):
        c.Measurement(1, c.Axis.UP, None, sigma)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), True, "1", [], 1j])
def test_invalid_scalar(bad):
    for create in (
        lambda: c.Position(1, bad, 3),
        lambda: c.Velocity(bad, 0, 0),
        lambda: c.Measurement(bad, c.Axis.UP, 1, sigma),
        lambda: c.Measurement(0, c.Axis.UP, bad, sigma),
        lambda: c.Uncertainty(bad),
    ):
        with pytest.raises((TypeError, ValueError)):
            create()


@pytest.mark.parametrize("bad", [0, -1])
def test_sigma(bad):
    with pytest.raises(ValueError):
        c.Uncertainty(bad)


def test_invalid_records():
    with pytest.raises(ValueError):
        c.Measurement(-1, c.Axis.UP, 1, sigma)
    with pytest.raises(TypeError):
        c.Measurement(0, "E", 1, sigma)
    with pytest.raises(TypeError):
        c.Measurement(0, c.Axis.UP, 1, None)
    with pytest.raises(ValueError):
        c.Source(" ", "sensor", "row")
    with pytest.raises(TypeError):
        c.Position(1, 2)
    with pytest.raises(TypeError):
        c.EstimatedState(1, v, p)
    with pytest.raises(TypeError):
        c.ModelAssumptions(1, True, True, True)


def test_truth_boundary():
    batch = c.ReconstructionInput((row,), flags)
    assert {f.name for f in fields(batch)} == {"measurements", "assumptions"}
    assert {f.name for f in fields(row)} == {"t_s", "axis", "value_m", "uncertainty"}
    with pytest.raises(TypeError):
        c.ReconstructionInput((row,), flags, truth=params)
    for forbidden in (params, state, c.Observation(source, row), {"truth": p}):
        with pytest.raises(TypeError):
            c.ReconstructionInput((forbidden,), flags)
    with pytest.raises(TypeError):
        c.ReconstructionInput([row], flags)
    with pytest.raises(FrozenInstanceError):
        batch.measurements[0].value_m = 5


@pytest.mark.parametrize("status", [s for s in c.Status if s != c.Status.SUCCESS])
def test_failure_withholds_estimates(status):
    diag = c.Diagnostics("test fixture")
    assert not c.ReconstructionResult(status, diag).trajectory
    with pytest.raises(ValueError):
        c.ReconstructionResult(status, diag, params)
    with pytest.raises(ValueError):
        c.ReconstructionResult(status, diag, trajectory=(state,))


def test_baseline_result_contract():
    result = c.ReconstructionResult(
        c.Status.SUCCESS, c.Diagnostics("fixture", 6), params, (state,)
    )
    assert result.parameters.initial_position == p
    with pytest.raises(ValueError):
        c.Diagnostics("fixture", 7)
    with pytest.raises(ValueError):
        c.ReconstructionResult(c.Status.SUCCESS, c.Diagnostics("fixture", 5), params)


def test_streams():
    before = np.random.get_state()
    draw = generator(10, 0).normal(size=10)
    np.testing.assert_array_equal(draw, generator(10, 0).normal(size=10))
    assert not np.array_equal(draw, generator(10, 1).normal(size=10))
    np.testing.assert_equal(before, np.random.get_state())
    with pytest.raises(TypeError):
        generator(True, 0)
    with pytest.raises(ValueError):
        generator(10, -1)


def test_library_failure(monkeypatch):
    from scipy import linalg

    def broken(_array):
        raise OSError("unavailable native library")

    monkeypatch.setattr(linalg, "norm", broken)
    monkeypatch.setattr(sys, "argv", ["reverse", "--check"])
    assert cli.main() == 1


def test_wrong_unit_fields():
    with pytest.raises(TypeError):
        c.Position(east_ft=1, north_m=2, up_m=3)
    with pytest.raises(TypeError):
        c.Measurement(0, c.Axis.UP, v, sigma)
