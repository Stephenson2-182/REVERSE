"""Static scientific plots, evaluator side only."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

INK = "#162d49"
BLUE = "#006fa6"
RED = "#be4824"
GRAY = "#627484"
plt.rcParams.update(
    {
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.labelcolor": INK,
        "axes.titlecolor": INK,
        "axes.titleweight": "bold",
        "font.size": 10,
        "legend.frameon": False,
        "axes.grid": True,
        "grid.alpha": 0.2,
        "axes.axisbelow": True,
        "pdf.fonttype": 42,
    }
)


def export(root, fig, name):
    dest = root / "figures"
    dest.mkdir(parents=True, exist_ok=True)
    for ext in ["png", "pdf"]:
        fig.savefig(dest / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)


def panels(n=1):
    return plt.subplots(
        n, 1, figsize=(9, 3 * n if n > 1 else 4.8), layout="constrained", sharex=True
    )


def figures(root, key, truth, rows, fit, evaluation):
    t = truth["t"]
    actual = truth["position"]
    path = evaluation["path"]
    band = evaluation["band95"]
    obs = np.full(actual.shape, np.nan)
    obs[truth["keep"]] = [row[2] for row in rows]
    if key == "K":
        fig, axes = panels(2)
        axes[0].plot(
            t,
            actual[:, 0] - path[:, 0],
            color=RED,
            label="Accelerated truth minus rejected line",
        )
        axes[0].scatter(t, obs[:, 0] - path[:, 0], s=10, color=INK, label="East residual")
        axes[0].set(
            title="Model mismatch  /  east acceleration of 1 m/s²", ylabel="Difference (m)"
        )
        axes[0].legend()
        axes[1].plot(
            t, np.linalg.norm(evaluation["error"], axis=1), color=RED, label="Rejected fit"
        )
        axes[1].set(
            xlabel="Elapsed time (s)",
            ylabel="Spatial error (m)",
            title=f"Constant velocity rejected   •   χ² = {fit['chi2']:,.0f} on {fit['dof']} df",
        )
        axes[1].legend()
        export(root, fig, "09_mismatch")
        return
    fig = plt.figure(figsize=(10, 7), layout="constrained")
    ax = fig.add_subplot(projection="3d")
    ax.plot(*(actual / 1000).T, color=INK, lw=3, label="Truth")
    ax.plot(*(path / 1000).T, color="#ffb444", ls="--", lw=2, label="Estimate")
    valid = np.isfinite(obs).all(1)
    ax.scatter(
        *(obs[valid] / 1000).T, color=BLUE, s=16, label=f"Complete triples ({valid.sum()})"
    )
    ax.set(
        xlabel="East (km)",
        ylabel="North (km)",
        zlabel="Up (km)",
        title="Steady descent  /  equal physical scales",
    )
    ax.set_aspect("equal", adjustable="box")
    ax.set_proj_type("ortho")
    ax.view_init(23, -58)
    ax.legend(loc="upper left")
    export(root, fig, "01_trajectory")
    fig, axes = plt.subplots(3, 2, figsize=(12, 8), layout="constrained", sharex=True)
    for j, (left, right) in enumerate(axes):
        for ax, base in [(left, 0), (right, actual[:, j])]:
            ax.fill_between(
                t,
                band[:, j, 0] - base,
                band[:, j, 1] - base,
                color=BLUE,
                alpha=0.22,
                label="95% fitted mean",
            )
            ax.plot(t, actual[:, j] - base, color=INK, lw=1.6, label="Truth")
            ax.plot(t, path[:, j] - base, color=RED, ls="--", label="Fit")
        left.scatter(t, obs[:, j], s=7, color=GRAY, label="Measured")
        left.set_ylabel(["East (m)", "North (m)", "Up (m)"][j])
        right.set_ylabel("Offset (m)")
    axes[0, 0].set_title("Position and available measurements")
    axes[0, 1].set_title("Magnified difference from truth")
    axes[0, 0].legend(fontsize=8, ncols=2)
    for ax in axes[-1]:
        ax.set_xlabel("Elapsed time (s)")
    export(root, fig, "02_positions")
    fig, ax = panels()
    for j, name in enumerate(["East", "North", "Up"]):
        ax.plot(t, evaluation["error"][:, j], label=name)
    ax.plot(
        t, np.linalg.norm(evaluation["error"], axis=1), color=INK, lw=2.5, label="3D magnitude"
    )
    ax.set(
        title="Reconstruction error against noise-free truth",
        xlabel="Elapsed time (s)",
        ylabel="Estimate minus truth (m)",
    )
    ax.legend(ncols=4)
    export(root, fig, "03_errors")
    fig, axes = panels(3)
    for j, ax in enumerate(axes):
        ax.axhline(0, color=INK, lw=0.8)
        ax.scatter(
            t, obs[:, j] - path[:, j], s=15, color=BLUE, label=["East", "North", "Up"][j]
        )
        ax.set_ylabel("Residual (m)")
        ax.legend()
    axes[0].set_title("Residuals  /  available measurements minus fitted positions")
    axes[-1].set_xlabel("Elapsed time (s)")
    export(root, fig, "04_residuals")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for ax, start, units, title in zip(
        axes, [0, 3], ["m", "m/s"], ["Initial position", "Velocity"], strict=True
    ):
        sl = slice(start, start + 3)
        offset = evaluation["metrics"]["bias_sample"][sl]
        ax.errorbar(
            offset,
            [2, 1, 0],
            xerr=np.diff(np.array(fit["candidate"]["ci"])[sl], axis=1).ravel() / 2,
            fmt="o",
            color=BLUE,
            capsize=5,
            label="Estimate ± 95% half-width",
        )
        ax.axvline(0, color=RED, ls="--", label="Truth")
        ax.set_yticks([2, 1, 0], ["East", "North", "Up"])
        ax.set(xlabel=f"Estimate minus truth ({units})", ylim=(-0.8, 2.5), title=title)
        ax.legend(loc="lower center", fontsize=8, ncols=2)
    export(root, fig, "08_parameters")


def histogram(root, trials):
    fig, ax = panels()
    x = [r["rmse"] for r in trials if "rmse" in r]
    ax.hist(x, bins=36, color=BLUE, edgecolor="white", label=f"{len(x):,} diagnostic fits")
    ax.axvline(np.mean(x), color=RED, label=f"Mean {np.mean(x):.2f} m")
    ax.set(
        title="Baseline Monte Carlo  /  before acceptance filtering",
        xlabel="Spatial trajectory RMSE (m)",
        ylabel="Realizations",
    )
    ax.legend()
    export(root, fig, "05_monte_carlo")


def sweep(root, name, series, repeats):
    fig, ax = panels()
    missing = name == "missing"
    ax.errorbar(
        [r["level"] * (100 if missing else 1) for r in series],
        [r["mean"] for r in series],
        yerr=[1.96 * r["se"] for r in series],
        color=BLUE,
        fmt="o-",
        capsize=5,
        label="Mean ± 1.96 Monte Carlo SE",
    )
    ax.set(
        title=f"Sensitivity  /  {repeats} paired trials per level, before filtering",
        xlabel="Missing probability (%)"
        if missing
        else "Noise standard deviation multiplier (×)",
        ylabel="Mean spatial trajectory RMSE (m)",
    )
    ax.legend()
    export(root, fig, "06_missing" if missing else "07_noise")
