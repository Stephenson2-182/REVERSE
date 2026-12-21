"""Interactive conditional summaries, never evidence generators."""

import math

import pyqtgraph as pg

from reverse.science.inference import feasibility


def plot():
    w = pg.PlotWidget(background="#091523")
    w.getViewBox().unregister()
    w.setMinimumHeight(155)
    w.setMaximumHeight(245)
    w.getAxis("bottom").enableAutoSIPrefix(False)
    w.showGrid(x=True, y=False, alpha=0.22)
    w.setMouseEnabled(x=True, y=False)
    w.setToolTip("Scroll to zoom horizontally. Drag to pan. Right-click to reset ranges.")
    return w


def bars(w, labels, series, units):
    w.clear()
    w.getAxis("left").setTicks([list(enumerate(labels))])
    w.setLabel("bottom", units)
    for j, (color, values) in enumerate(series):
        positions = [i + (j - (len(series) - 1) / 2) * 0.34 for i in range(len(labels))]
        w.addItem(
            pg.BarGraphItem(x0=0, width=values, y=positions, height=0.28, brush=color, pen=None)
        )
        for y, n in zip(positions, values, strict=True):
            tag = pg.TextItem(
                f"{n:.2%}" if len(series) == 2 else f"{n:.4f}", color="#e5f5ff", anchor=(0, 0.5)
            )
            tag.setPos(n, y)
            w.addItem(tag)
    w.setYRange(-0.55, len(labels) - 0.45, padding=0)
    w.setXRange(0, max(0.01, max(max(x) for _, x in series)) * 1.25, padding=0)


def route(w, label, row, m):
    w.clear()
    w.hide()
    label.setStyleSheet("color:#a7bacc")
    events = {e["id"]: e for e in row["events"]}
    if m["first"] == m["second"] or m["first"] not in events or m["second"] not in events:
        label.setText("Select two different events.")
        return
    a, b = events[m["first"]], events[m["second"]]
    result = feasibility(a, b, m)
    for uid in result["evidence"]:
        at = row["availability"].get(uid)
        if row["graph"]["nodes"][uid]["state"] in ("Excluded", "Compromised", "Disputed") or (
            m["cutoff"] is not None and (at is None or at > m["cutoff"])
        ):
            label.setText("Insufficient information · linked file unavailable or blocked")
            return
    status = result["status"]
    color = {
        "Compatible": "#49dfa3",
        "Indeterminate": "#ffbd61",
        "Insufficient information": "#a7bacc",
    }.get(status, "#ff816d")
    label.setStyleSheet("color:" + color)
    label.setText(status + " · " + result["reason"])
    if status == "Insufficient information":
        return
    x, y = b["lo"] - a["hi"], b["hi"] - a["lo"]
    distance = m["distance_m"]
    lo = max(m["minimum_s"], distance / (m["max_speed_mps"] or math.inf))
    hi = m["maximum_s"]
    speed = f"{distance / y:.3g} m/s" if y > 0 else "undefined"
    label.setText(
        f"{m['from_location']}   ● ─── {distance:g} m ─── ▶   {m['to_location']}     ·     minimum speed {speed}\n"
        + label.text()
    )
    w.show()
    w.getAxis("left").setTicks([[(1, "Possible"), (0, "Required")]])
    w.setLabel("bottom", "Elapsed time (s)")
    for i, (left, right, c) in enumerate([(lo, hi, color), (x, y, "#00d9eb")]):
        if right >= left:
            w.plot([left, right], [i, i], pen=pg.mkPen(c, width=9), symbol="o", symbolBrush=c)
    if max(x, lo) <= min(y, hi):
        w.addItem(
            pg.LinearRegionItem(
                [max(x, lo), min(y, hi)], movable=False, brush=(90, 240, 160, 55)
            )
        )
    w.setYRange(-0.6, 1.6)
    w.enableAutoRange(axis="x")
