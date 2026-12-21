"""Deterministic print graphics from frozen estimates, without Qt widget capture."""

import base64
from io import BytesIO

import numpy as np


def figure(item: dict, thermal: bool = False) -> str:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    fig = Figure(figsize=(7.1, 4.6), dpi=190, layout="constrained")
    canvas = FigureCanvasAgg(fig)
    ax, res = fig.subplots(2, 1, sharex=True, height_ratios=[2.3, 1])
    if thermal:
        x, y, _ = np.array(item["inputs"]["rows"]).T
        t, m, h = np.array(item["result"]["curve"]).T
        errors = item["result"]["residual_C"]
        unit, title = "°C", "Temperature"
    else:
        rows = item["inputs"]
        x, y = zip(*[(o["t"], o["value"]) for o in rows if o["axis"] == "E"], strict=True)
        t, m, h = np.array([(a, b[0], c[0]) for a, b, c in sorted(item["path"])]).T
        errors = [
            e
            for o, e in zip(rows, item["diagnostics"]["residual_m"], strict=True)
            if o["axis"] == "E"
        ]
        unit, title = "m", "East position"
    for a in (ax, res):
        a.grid(color="#dde6ec")
        a.set_axisbelow(True)
        a.tick_params(labelsize=9)
        a.spines[["top", "right"]].set_visible(False)
    ax.fill_between(
        t, m - h, m + h, color="#9bdde6", edgecolor="#3697ac", label="95% mean interval"
    )
    ax.plot(t, m, color="#13395d", label="Estimate")
    ax.scatter(x, y, facecolors="white", edgecolors="#b14314", s=22, zorder=4, label="Observed")
    ax.set_ylabel(f"{title} ({unit})")
    ax.set_title(title + " reconstruction", loc="left", fontweight="bold", pad=10)
    ax.legend(ncol=3, fontsize=9, loc="best")
    res.axhline(0, color="#13395d", lw=1)
    res.scatter(x, errors, color="#007489", s=15)
    res.set_ylabel(f"Residual ({unit})")
    res.set_xlabel("Elapsed time (s)")
    buf = BytesIO()
    canvas.print_png(buf)
    return base64.b64encode(buf.getvalue()).decode("ascii")
