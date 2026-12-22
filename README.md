<img src="src/reverse/ui/assets/logo.svg" width="76" alt="REVERSE logo">

# REVERSE — Scientific Event Reconstruction System

**Mouad CHATIRE** · Version 1.0.0 · Windows x64 · Python 3.12

REVERSE is an offline desktop workspace for asking which histories are consistent with incomplete evidence. It keeps observations, estimates and analyst assumptions separate. A flight recorder gap, a cooling trace and conflicting entry records illustrate three different ways to answer that question.

[User guide](docs/USER_GUIDE.md) · [PDF manual](docs/REVERSE-User-Guide.pdf) · [Five-minute demo guide](docs/DEMO_GUIDE.md) · [Guide de démonstration en français](docs/DEMO_GUIDE_FR.md)

## Explore three synthetic investigations

### What happened during a gap in the flight record?

![Flight reconstruction with measured positions and fitted trajectory](docs/images/Aviation.png)

In RV-003, exclude Radar B and compare both runs. Examine how the interval changes when 251 readings disappear. A retrospective fit uses selected evidence across time. A chronological run restricts information by availability at a cutoff. An observation time alone cannot establish when an analyst knew it. [Flight report](docs/examples/RV-003.pdf)

### How quickly did the equipment respond?

![Thermal fit and diagnostics](docs/images/Thermal.png)

RV-005 estimates a time constant from noisy sensor readings. Change the ambient temperature and inspect the residuals before interpreting the fitted parameters. [Industrial report](docs/examples/RV-005.pdf)

### Could someone have reached the camera in time?

![Warehouse travel constraints](docs/images/Travel.png)

RV-004 links badge and camera records. A 12 m route and a possible 4–5 second travel window give different answers at 2, 2.5 and 3 m/s. Feasibility alone cannot identify a person. [Warehouse report](docs/examples/RV-004.pdf)

## From source records to decisions

- Archive source bytes, check normalized measurements, replay saved analyses and verify backups.
- Inspect a [timeline](docs/images/Timeline.png) of observed, reported and inferred events. Trace conflicting claims in the [evidence graph](docs/images/Graph.png).
- Compare [hypotheses](docs/images/Bayesian.png), rank proposed observations by [expected information gain](docs/images/InformationGain.png) and export local HTML and PDF reports.

The shared workspace covers aviation, criminal, industrial, road, environmental, maritime, structural and custom investigations. Physical fitting is limited to supported motion and thermal inputs. Other records can support chronology, relationships and explicit constraints.

## Mathematical foundations

**Inverse problems.** Measurements $y=F(x)+\epsilon$ constrain an unknown state $x$. In the local flight frame, the linear motion model gives a design matrix $A$. Weighted least squares minimizes

$$
\sum_i ((y_i-(Ax)_i)/\sigma_i)^2.
$$

Smaller declared standard deviations give larger weights. Check rank and residuals. For independent errors with known variance and full column rank, covariance is $(A^T W A)^{-1}$ with $W_{ii}=1/\sigma_i^2$. Propagating covariance gives pointwise uncertainty. Coverage at one epoch does not imply simultaneous coverage over the trajectory.

**Thermal response.** A first-order energy balance can be written $dT/dt=q(t)-k(T-T_a)$ with effective heating rate $q$, ambient temperature $T_a$ and positive cooling rate $k$. The time constant is $1/k$. Limited excitation can leave parameters poorly constrained.

**Bayesian inference.** Given alternatives and evidence, $P(H_i\mid E)\propto P(E\mid H_i)P(H_i)$. Shared sources require dependence treatment. Counting a derivative as an independent observation can inflate confidence. Shannon entropy measures remaining uncertainty in bits. The expected gain from observing $Y$ is

$$
H(p)=-\sum_i p_i\log_2 p_i,\qquad
IG(Y)=H(p)-\sum_y P(y)H(p\mid Y=y).
$$

Results depend on the proposed alternatives, priors and likelihoods. A high expected gain cannot guarantee a particular outcome.

**Graph and interval reasoning.** Typed edges connect evidence and claims. A path describes association without establishing causation. With a common clock and speed cap $v$, travel requires $\Delta t\ge d/v$. Disjoint, partly overlapping and wholly feasible time windows distinguish incompatibility, indeterminacy and compatibility. Missing constraints leave questions open.

[Mathematical notes](docs/MATHEMATICAL_FOUNDATIONS.md) · [Validation](docs/VALIDATION.md)

## Run locally

For the portable edition, extract the entire Windows ZIP. Keep both launchers beside `_internal`. Open `REVERSE Demo.exe` for an isolated synthetic catalog or `REVERSE.exe` for regular work. No runtime download is required.

For development, open the repository root in PowerShell with CPython 3.12 x64 installed. The dependency step requires package access or a prepared wheel directory.

```powershell
py -3.12 -m venv .venv
$p = ".\.venv\Scripts\python.exe"
& $p -m pip install --only-binary=:all: -r requirements-lock.txt
& $p -m pip install --no-index --no-build-isolation --no-deps -e .
& $p -m pip check
& $p -m reverse --check
& $p -m reverse gui --demo
& $p -m reverse gui
```

Close each window before starting the next. The [regular](START_REVERSE.bat) and [demo](START_REVERSE_DEMO.bat) launchers use this environment.

### Test and rebuild

```powershell
& $p -m pytest --cov=reverse --cov=experiments
& $p -m ruff check .
$python = py -3.12 -c "import sys; print(sys.executable)"
$work = Join-Path $env:TEMP ("reverse-build-" + [guid]::NewGuid())
.\packaging\build.ps1 -Python $python -Work $work
```

See the [Windows build procedure](packaging/BUILD.md) for pinned build dependencies and acceptance checks.

## Architecture and scope

PySide6 and PyQtGraph provide the desktop and plots. Application services connect SQLite storage and ingestion to independent numerical and temporal reasoning modules. NumPy and SciPy support estimation. Matplotlib renders report figures. [Architecture](docs/ARCHITECTURE.md) · [Data model](docs/DATA_MODEL.md)

Synthetic demonstrations exercise model assumptions. They establish no operational accuracy, forensic certification or protection against an administrator rewriting local records. Future work could include independent calibration datasets, clock-drift models and accessibility testing.

[Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md) · [Third-party notices](THIRD_PARTY_NOTICES.md). No project license has been assigned. Obtain permission before redistribution.
