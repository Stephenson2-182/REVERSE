"""Fictional cases only. Truth stays in this simulator."""

import numpy as np


def sensor_csv() -> str:
    t = np.arange(0.0, 301.0, 10.0)
    t = np.delete(t, [6, 11, 12, 24])
    y = (
        22
        + 0.9 / 0.012
        + (32 - 22 - 0.9 / 0.012) * np.exp(-0.012 * t)
        + np.random.default_rng(426).normal(0, 0.35, len(t))
    )
    return "t_s,temperature_C,sigma_C\n" + "".join(
        f"{x},{v},0.35\n" for x, v in zip(t, y, strict=True)
    )


def seed(store, code, category):
    files = {r["source"]: r["id"] for r in store.evidence(code)}
    events = {r["source"]: r["id"] for r in store.events(code)}
    if category == "industrial":
        path = store.path.parent / "Casing temperature.csv"
        path.write_text(sensor_csv())
        eid = store.register(
            code,
            path,
            "Thermocouple",
            kind="temperature",
            provenance="Synthetic casing sensor · independent Gaussian noise, known ambient 22 °C",
            independent=True,
        )
        store.set_available(code, eid, 305)
        store.assess(code, "thermal", {"file": eid, "ambient": 22.0})
        store.save_event(
            code,
            "Temperature file received",
            source="Thermocouple",
            category="Sensor",
            lo=305,
            available=305,
            links=[eid],
            kind="observed",
        )
        titles = [
            "Increased heat generation",
            "Reduced cooling effectiveness",
            "Temperature sensor offset",
            "Other / Unknown",
        ]
        missing = [
            "Baseline heat input and capacity",
            "Independent cooling test",
            "Reference thermometer",
            "Further measurements",
        ]
        link = events["PLC"]
        note = "One effective thermal transient cannot distinguish changes from a baseline, calibration error or shutdown cause."
    elif category == "aviation":
        eid = files["Radar A"]
        titles = ["Recorder interruption", "Transfer loss", "Other / Unknown"]
        missing = [
            "Recorder power log",
            "Independent transfer audit",
            "Recovered recorder bytes",
        ]
        link = events["Training scenario"]
        note = "Radar coverage alone does not distinguish the mechanism of recorder loss."
    else:
        eid = files["Door camera"]
        store.document_review(
            code,
            eid,
            "Reviewed",
            "Synthetic footage log examined",
            "Single camera, clock not calibrated",
            "Entry reported at 12–13 s",
            "No identity attribution",
        )

        titles = [
            "Earlier entry with delayed account",
            "Later entry with clock offset",
            "Other / Unknown",
        ]
        missing = [
            "Independent time reference",
            "Camera clock calibration",
            "Additional access records",
        ]
        link = events["Door camera"]
        note = "Accounts refer to one alleged entry. Clock accuracy and identity remain unresolved."
        store.assess(
            code,
            "travel",
            {
                "first": events["Access controller"],
                "second": link,
                "from_location": "Access reader",
                "to_location": "Door camera",
                "distance_m": 12,
                "minimum_s": 3,
                "maximum_s": 12,
                "max_speed_mps": 2,
                "cutoff": 60,
                "assumptions": "Synthetic same-route test only. Common clock and a hypothetical single traveler.",
            },
        )
    model = {
        "mode": "qualitative",
        "exclude": [],
        "hypotheses": [
            {
                "title": title,
                "description": note,
                "assumptions": "Illustrative alternative only",
                "support": [],
                "against": [],
                "missing": gap,
                "links": [link, eid],
                "justification": note,
            }
            for title, gap in zip(titles, missing, strict=True)
        ],
        "blocks": [],
        "candidates": [],
    }
    if category == "aviation":
        for h, p in zip(model["hypotheses"], [0.4, 0.4, 0.2], strict=True):
            h["prior"] = p
        model.update(
            mode="bayesian",
            prior_basis="Synthetic teaching priors only, not calibrated",
            exclusive_exhaustive="Single primary mechanism or all remaining mechanisms in Other",
            independence="",
            blocks=[
                {
                    "evidence": [eid],
                    "likelihood": [0.8, 0.8, 0.5],
                    "basis": "Synthetic probabilities of retained independent radar coverage during the gap. No empirical calibration.",
                }
            ],
            candidates=[
                {
                    "name": "Inspect power log",
                    "outcomes": ["interruption", "no interruption"],
                    "conditional": [[0.95, 0.05], [0.1, 0.9], [0.5, 0.5]],
                    "basis": "Synthetic conditional outcome model given each cause and radar record",
                    "cost": 2,
                },
                {
                    "name": "Inspect transfer record",
                    "outcomes": ["loss", "no loss"],
                    "conditional": [[0.2, 0.8], [0.85, 0.15], [0.5, 0.5]],
                    "basis": "Synthetic conditional outcomes given each cause and radar record",
                    "cost": 1,
                },
            ],
        )
    store.assess(code, "hypotheses", model)
