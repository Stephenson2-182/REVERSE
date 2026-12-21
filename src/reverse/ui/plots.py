"""Display frozen run outputs without refitting or inferring ground truth."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import QCheckBox, QDialog, QVBoxLayout, QWidget

from reverse.science.wls import mean_se

from . import theme as t
from .tables import button, combo, line

MODES = [
    "East – North",
    "East",
    "North",
    "Altitude",
    "Residual",
    "Standardized residual",
    "95% half-width",
    "Position CI",
    "Velocity CI",
]


def pairs(rows):
    points = {}
    for r in rows:
        key = r["source"], r["sensor"], r["t"]
        point = points.setdefault(key, {})
        axis = r["axis"]
        if axis in point and point[axis] != r["value"]:
            point[axis] = None
        else:
            point[axis] = r["value"]
    return [
        (p["E"], p["N"])
        for p in points.values()
        if p.get("E") is not None and p.get("N") is not None
    ]


def groups(a, b, spatial):
    def keyed(rows):
        if not spatial:
            return {(r["id"],): [r] for r in rows}
        sets = {}
        for r in rows:
            if r["axis"] in "EN":
                sets.setdefault((r["source"], r["sensor"], r["t"]), []).append(r)
        return {tuple(sorted(x["id"] for x in v)): v for v in sets.values() if pairs(v)}

    left, right = keyed(a), keyed(b)
    return [
        ([r for k in sorted(keys) for r in data[k]], name, color)
        for data, keys, name, color in [
            (left, left.keys() & right.keys(), "Shared", t.CYAN),
            (left, left.keys() - right.keys(), "A only", "#ffbd61"),
            (right, right.keys() - left.keys(), "B only", "#cc9aff"),
        ]
    ]


def residuals(run, standard):
    d = run["diagnostics"]
    if not standard:
        return d.get("residual_m", [])
    if "estimate" not in run:
        return []
    rows = run["inputs"]
    se = mean_se(dict(d, candidate=run["estimate"]), np.array([r["t"] for r in rows]))
    result = []
    for i, r in enumerate(rows):
        remaining = 1 - (se[i, "ENU".index(r["axis"])] / r["sigma"]) ** 2
        result.append(d["weighted"][i] / np.sqrt(remaining) if remaining > 1e-12 else None)
    return result


class Chart(QWidget):
    def __init__(self, run, mode=0, other=None, excluded=(), expanded=False):
        super().__init__()
        self.run, self.other, self.excluded = run, other, excluded
        self.peer = None
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 6, 4, 6)
        self.mode = combo(MODES)
        self.mode.setCurrentIndex(mode)
        self.axis = combo("ENU")
        self.axis.setMinimumWidth(72)
        self.mode.setMinimumWidth(195)
        self.key = QCheckBox("Legend")
        self.key.setChecked(True)
        v.addWidget(line(self.mode, self.axis))
        tools = line(self.key, button("Reset", self.reset))
        if not expanded:
            tools.layout().addWidget(button("Expand", self.expand))
        v.addWidget(tools)
        self.plot = pg.PlotWidget(background="#0a1421", enableMenu=False)
        self.plot.setMinimumSize(250, 185)
        # Local synchronization only. Keep case plots out of global link menus.
        self.plot.getViewBox().unregister()
        self.plot.hideButtons()
        self.plot.showGrid(x=True, y=True, alpha=0.2)
        self.legend = self.plot.addLegend(
            offset=(10, 10), brush="#101e30df", labelTextColor="#e3edf7"
        )
        self.key.toggled.connect(self.legend.setVisible)
        v.addWidget(self.plot, 1)
        self.read = t.label("Move over graph for coordinates", "code")
        self.info = t.label("", "muted", True)
        v.addWidget(self.read)
        v.addWidget(self.info)
        self.mode.currentIndexChanged.connect(self.draw)
        self.axis.currentIndexChanged.connect(self.draw)
        self.plot.scene().sigMouseMoved.connect(self.move_cursor)
        self.plot.getViewBox().sigXRangeChanged.connect(self.sync)
        self.draw()

    def sync(self, view, limits):
        peer = self.peer
        if (
            peer
            and all(1 <= c.mode.currentIndex() <= 6 for c in (self, peer))
            and not np.allclose(limits, peer.plot.viewRange()[0], rtol=1e-10, atol=1e-12)
        ):
            peer.plot.setXRange(*limits, padding=0)

    def reset(self):
        self.plot.autoRange()

    def expand(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(
            "Scientific plot  /  " + self.run["id"][:8] + "  ·  " + self.run["status"]
        )
        c = Chart(self.run, self.mode.currentIndex(), self.other, self.excluded, True)
        c.axis.setCurrentIndex(self.axis.currentIndex())
        c.seek(getattr(self, "time", None))
        QVBoxLayout(dlg).addWidget(c)
        dlg.showMaximized()
        dlg.exec()
        dlg.deleteLater()

    def move_cursor(self, pos):
        box = self.plot.getViewBox()
        if box.sceneBoundingRect().contains(pos):
            p = box.mapSceneToView(pos)
            self.x.setPos(p.x())
            self.y.setPos(p.y())
            self.read.setText(f"x  {p.x():.6g}    y  {p.y():.6g}")

    def markers(self, points, name, color):
        if points:
            x, y = zip(*points, strict=True)
            self.plot.plot(
                list(x),
                list(y),
                pen=None,
                symbol="o",
                symbolSize=8,
                symbolBrush=None,
                symbolPen=pg.mkPen(color, width=1.6),
                name=name,
            )

    def draw(self):
        p = self.plot
        self.pointer = None
        p.clear()
        self.legend.clear()
        m = self.mode.currentIndex()
        self.axis.setVisible(m in (4, 5, 6))
        j = m - 1 if 1 <= m <= 3 else self.axis.currentIndex()
        axis = "ENU"[j]
        p.setLabel(
            "bottom", "East (m)" if m == 0 else "Component" if m >= 7 else "Elapsed time (s)"
        )
        p.getAxis("bottom").setTicks([list(enumerate("ENU"))] if m >= 7 else None)
        p.setLabel(
            "left",
            [
                "North (m)",
                "East (m)",
                "North (m)",
                "Up (m)",
                axis + " residual (m)",
                axis + " standardized residual",
                axis + " half-width (m)",
                "Position (m)",
                "Velocity (m/s)",
            ][m],
        )
        p.setAspectLocked(m == 0, ratio=1)
        self.info.setText("")
        if m <= 3:
            observations = [
                (self.excluded, "Excluded · current catalog", "#778391"),
                (
                    self.run["inputs"],
                    "Observed" + (" A" if self.other else ""),
                    ("#ff697b" if "inconsistent" in self.run["status"] else t.CYAN),
                ),
            ]
            if self.other:
                observations = groups(self.run["inputs"], self.other["inputs"], m == 0)
            for rows, name, color in observations:
                self.markers(
                    pairs(rows)
                    if not m
                    else [(r["t"], r["value"]) for r in rows if r["axis"] == axis],
                    name,
                    color,
                )
        for run, color, prefix in [
            (self.run, "#f4f9ff", "A " if self.other else ""),
            (self.other, "#c39aff", "B "),
        ]:
            if not run:
                continue
            path = sorted(run.get("path", []))
            if m in (4, 5):
                values = residuals(run, m == 5)
                pts = [
                    (r["t"], y)
                    for r, y in zip(run["inputs"], values)
                    if r["axis"] == axis and y is not None
                ]
                self.markers(
                    pts,
                    prefix + MODES[m],
                    "#ff697b"
                    if "inconsistent" in run["status"]
                    else t.CYAN
                    if run is self.run
                    else color,
                )
                if pts:
                    a = np.array([y for _, y in pts])
                    self.info.setText(
                        self.info.text()
                        + f"{prefix}n = {len(a)}   mean {a.mean():.4g}   RMS {np.sqrt(np.mean(a * a)):.4g}  "
                    )
            elif m >= 7 and "estimate" in run:
                i = 3 * (m - 7)
                est = run["estimate"]
                x = np.arange(3, dtype=float) + (0.08 if prefix == "B " else 0)
                y = np.array(est["theta"][i : i + 3])
                ci = np.array(est["ci"][i : i + 3])
                p.addItem(
                    pg.ErrorBarItem(
                        x=x, y=y, top=ci[:, 1] - y, bottom=y - ci[:, 0], beam=0.12, pen=color
                    )
                )
                p.plot(
                    x,
                    y,
                    pen=None,
                    symbol="o",
                    symbolBrush=color,
                    name=prefix + "Marginal 95% CI",
                )
            elif path:
                x = np.array([r[0] for r in path])
                y = np.array([r[1][j] for r in path])
                h = np.array([r[2][j] for r in path])
                if not m:
                    x, y = np.array([r[1][:2] for r in path]).T
                    self.info.setText(
                        "Exact source, sensor and time pairs only. Select a component for pointwise intervals."
                    )
                elif m == 6:
                    y = h
                else:
                    lo = p.plot(
                        x, y - h, pen="#428ae1", name=prefix + "95% CI · estimated mean"
                    )
                    hi = p.plot(x, y + h, pen="#428ae1")
                    p.addItem(pg.FillBetweenItem(lo, hi, brush=(54, 132, 255, 60)))
                    bounds = run["diagnostics"].get("ranges", {}).get(axis)
                    if bounds:
                        self.info.setText(
                            self.info.text()
                            + f"{prefix}Interpolation within {bounds[0]:g} – {bounds[1]:g} s. Outside is extrapolation. "
                        )
                        for edge in bounds:
                            if x.min() < edge < x.max():
                                p.addLine(x=edge, pen="#ffc467")
                p.plot(
                    x,
                    y,
                    pen=pg.mkPen(color, width=2),
                    symbol="+" if len(x) == 1 else None,
                    name=prefix + ("Pointwise 95% half-width" if m == 6 else "Estimate"),
                )
        if not p.listDataItems():
            self.info.setText("No published data for this view.")
        self.x, self.y = [pg.InfiniteLine(angle=a, pen="#6194ae") for a in (90, 0)]
        for cursor in (self.x, self.y):
            p.addItem(cursor, ignoreBounds=True)
        self.reset()
        self.seek(getattr(self, "time", None))

    def seek(self, time):
        self.time = time
        if getattr(self, "pointer", None) is not None:
            self.plot.removeItem(self.pointer)
        self.pointer = None
        if time is None:
            return
        m = self.mode.currentIndex()
        if 1 <= m <= 6:
            self.pointer = pg.InfiniteLine(pos=time, angle=90, pen="#ffc467")
        elif m == 0:
            pos = next((v for t, v, _ in self.run.get("path", []) if t == time), None)
            if pos:
                self.pointer = pg.ScatterPlotItem(
                    [pos[0]], [pos[1]], symbol="d", size=13, brush="#ffc467"
                )
        if self.pointer is not None:
            self.plot.addItem(self.pointer, ignoreBounds=True)
