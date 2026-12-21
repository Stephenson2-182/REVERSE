"""Immutable SI contracts in a right-handed local east, north, up frame."""

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite


def _expect(value: object, kind: type) -> None:
    if type(value) is not kind:
        raise TypeError(f"expected {kind.__name__}")


def _text(value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected nonempty text")


def _finite(*values: float) -> None:
    for x in values:
        if type(x) not in (int, float):
            raise TypeError("expected a real scalar")
        if not isfinite(x):
            raise ValueError("nonfinite scalar")


def _time(t: float) -> None:
    _finite(t)
    if t < 0:
        raise ValueError("time precedes case epoch")


@dataclass(frozen=True, slots=True)
class Position:
    """Local ENU coordinates in metres."""

    east_m: float
    north_m: float
    up_m: float

    def __post_init__(self) -> None:
        _finite(self.east_m, self.north_m, self.up_m)


@dataclass(frozen=True, slots=True)
class Velocity:
    """ENU components in metres per second."""

    east_mps: float
    north_mps: float
    up_mps: float

    def __post_init__(self) -> None:
        _finite(self.east_mps, self.north_mps, self.up_mps)


@dataclass(frozen=True, slots=True)
class Uncertainty:
    """Measurement standard deviation in metres."""

    sigma_m: float

    def __post_init__(self) -> None:
        _finite(self.sigma_m)
        if self.sigma_m <= 0:
            raise ValueError("sigma must be positive")


@dataclass(frozen=True, slots=True)
class Source:
    """Opaque evidence references, excluded from fit input."""

    source_id: str
    sensor_id: str
    record_id: str

    def __post_init__(self) -> None:
        for item in (self.source_id, self.sensor_id, self.record_id):
            _text(item)


class Axis(StrEnum):
    EAST = "E"
    NORTH = "N"
    UP = "U"


@dataclass(frozen=True, slots=True)
class Measurement:
    """Single position component at elapsed seconds since the common case epoch."""

    t_s: float
    axis: Axis
    value_m: float | None
    uncertainty: Uncertainty | None

    def __post_init__(self) -> None:
        _time(self.t_s)
        _expect(self.axis, Axis)
        if self.value_m is None:
            if self.uncertainty is not None:
                raise ValueError("missing measurement cannot carry weight")
        else:
            _finite(self.value_m)
            _expect(self.uncertainty, Uncertainty)


@dataclass(frozen=True, slots=True)
class Observation:
    """Source-linked measurement with explicit missingness."""

    source: Source
    measurement: Measurement
    missing_reason: str | None = None

    def __post_init__(self) -> None:
        _expect(self.source, Source)
        _expect(self.measurement, Measurement)
        if self.measurement.value_m is None:
            _text(self.missing_reason)
        elif self.missing_reason is not None:
            raise ValueError("present value marked missing")


@dataclass(frozen=True, slots=True)
class ModelAssumptions:
    """Declared baseline assumptions, not verified facts."""

    independent_errors: bool
    gaussian_errors: bool
    exact_times: bool
    constant_velocity: bool

    def __post_init__(self) -> None:
        for flag in (
            self.independent_errors,
            self.gaussian_errors,
            self.exact_times,
            self.constant_velocity,
        ):
            _expect(flag, bool)


@dataclass(frozen=True, slots=True)
class ReconstructionInput:
    """Selected numeric rows only. Sparse selections are allowed."""

    measurements: tuple[Measurement, ...]
    assumptions: ModelAssumptions

    def __post_init__(self) -> None:
        _expect(self.assumptions, ModelAssumptions)
        _expect(self.measurements, tuple)
        for row in self.measurements:
            _expect(row, Measurement)
            if row.value_m is None:
                raise ValueError("explicitly exclude missing rows before fitting")


@dataclass(frozen=True, slots=True)
class EstimatedState:
    """Estimated trajectory sample at elapsed seconds."""

    t_s: float
    position: Position
    velocity: Velocity

    def __post_init__(self) -> None:
        _time(self.t_s)
        _expect(self.position, Position)
        _expect(self.velocity, Velocity)


@dataclass(frozen=True, slots=True)
class Parameters:
    """Estimated initial position and velocity at the case epoch."""

    initial_position: Position
    velocity: Velocity

    def __post_init__(self) -> None:
        _expect(self.initial_position, Position)
        _expect(self.velocity, Velocity)


class Status(StrEnum):
    SUCCESS = "success"
    INSUFFICIENT = "insufficient_evidence"
    NON_IDENTIFIABLE = "non_identifiable_parameters"
    ILL_CONDITIONED = "ill_conditioned"
    INCONSISTENT = "inconsistent_observations"
    NUMERICAL_FAILURE = "numerical_failure"


@dataclass(frozen=True, slots=True)
class Diagnostics:
    """Reason and optional numerical rank of the six-column baseline."""

    message: str
    rank: int | None = None

    def __post_init__(self) -> None:
        _text(self.message)
        if self.rank is not None:
            _expect(self.rank, int)
            if not 0 <= self.rank <= 6:
                raise ValueError("invalid baseline rank")


@dataclass(frozen=True, slots=True)
class ReconstructionResult:
    """Only successful full-rank results may publish estimates."""

    status: Status
    diagnostics: Diagnostics
    parameters: Parameters | None = None
    trajectory: tuple[EstimatedState, ...] = ()

    def __post_init__(self) -> None:
        _expect(self.status, Status)
        _expect(self.diagnostics, Diagnostics)
        _expect(self.trajectory, tuple)
        if self.status is Status.SUCCESS:
            _expect(self.parameters, Parameters)
            if self.diagnostics.rank != 6:
                raise ValueError("success requires full baseline rank")
            for sample in self.trajectory:
                _expect(sample, EstimatedState)
        elif self.parameters is not None or self.trajectory:
            raise ValueError("unsuccessful result cannot publish estimates")
