"""Fictional records for an empty, temporary demo catalog only."""

import json

from reverse.application.investigations import Investigations

from .synthetic import Config, generate

FIXTURES = [
    (
        "River overflow",
        "environmental",
        "Northford · Mill Reach",
        "2025-10-17T06:40:00+00:00",
        "Water crossed the east embankment near the footbridge. Compare the gauge log with field observations to establish the extent of the overflow.",
        [
            ("Gauge log", "06:40 · Water at the footbridge marker."),
            ("Field note", "East bank overtopped. No reading available downstream."),
        ],
    ),
    (
        "Junction collision",
        "road",
        "Brookvale · Cedar Junction",
        "2025-10-14T17:15:00+00:00",
        "Two vehicles were reported at the intersection of Cedar Road and West Lane. The sequence of movements remains unresolved.",
        [("Scene note", "Two stopped vehicles reported near the crossing.")],
    ),
    (
        "Flight recorder gap",
        "aviation",
        "Kingsmere · Approach corridor",
        "2025-10-09T09:30:00+00:00",
        "A two-minute synthetic descent contains gaps in the recorded positions. A constant-velocity analysis tests whether the remaining samples constrain the trajectory.",
        [],
    ),
    (
        "Warehouse entry",
        "criminal",
        "Port Vale · Depot 4",
        "2025-10-04T22:05:00+00:00",
        "Review the access log and a witness account of an open side entrance. The identity of the entrant has not been established.",
        [
            ("Access log", "22:05 · Side door contact opened."),
            ("Witness statement", "The side door was open when I arrived."),
        ],
    ),
    (
        "Compressor shutdown",
        "industrial",
        "Eastworks · Unit 7",
        "2025-09-29T13:20:00+00:00",
        "An unexpected shutdown interrupted the compressor cycle. The independent casing heater and cooling circuit remained on throughout the 300 s thermal test. The motor trip is not a step change in the assumed heat input.",
        [
            ("Operator log", "13:20 · Unit 7 stopped during operation."),
            ("Maintenance record", "Filter inspection completed on the previous shift."),
        ],
    ),
]


def populate(store: Investigations) -> None:
    if store.search():
        raise ValueError("Demo requires an empty catalog")
    for title, category, location, incident, description, documents in FIXTURES:
        code = store.create(
            title,
            description,
            category,
            incident,
            location,
            initial_note="Synthetic training case. All locations and records are fictional.",
        )
        for label, body in documents:
            path = store.path.parent / (label + ".txt")
            path.write_text("SYNTHETIC\n" + body, encoding="utf8")
            store.register(
                code, path, label, kind="text", description=label, provenance="synthetic"
            )
        if category == "aviation":
            for trial, name in enumerate(("Radar A", "Radar B", "Epoch fix")):
                rows, _ = generate(Config(missing=0 if trial == 2 else 0.3), trial)
                if trial == 2:
                    rows = rows[:3]
                path = store.path.parent / (name + ".json")
                path.write_text(json.dumps(rows))
                store.register(
                    code,
                    path,
                    name,
                    kind="json",
                    independent=True,
                    provenance=f"Synthetic independent Gaussian stream {3 * trial + 1}, seed 42",
                    description="Scheduled ENU at 0 s"
                    if trial == 2
                    else "Scheduled ENU every second from 0 through 120 s",
                )
            for e, arrival in zip(store.evidence(code), [120, 160, 1], strict=True):
                store.set_available(code, e["id"], arrival)
                store.save_event(
                    code,
                    e["source"] + " received",
                    source=e["source"],
                    kind="observed",
                    category="Receipt",
                    lo=arrival,
                    available=arrival,
                    links=[e["id"]],
                )
            store.save_event(
                code,
                "Recorder coverage unknown",
                kind="unknown period",
                source="Training scenario",
                lo=38,
                hi=69,
                available=120,
                description="Recorder gap only. Independent radars remain available separately.",
            )
            store.reconstruct(code, times=range(121))
        if category in ("industrial", "criminal"):
            samples = (
                [
                    (
                        "Pressure sensor",
                        "Discharge pressure 8.4 bar",
                        5,
                        5,
                        6,
                        "observed",
                        "Sensor",
                        "",
                    ),
                    ("Alarm log", "High pressure alarm", 18, 18, 19, "observed", "Alarm", ""),
                    ("PLC", "Compressor shutdown", 25, 25, 26, "observed", "Shutdown", ""),
                    (
                        "Service log",
                        "Valve inspection reported",
                        32,
                        42,
                        72,
                        "reported",
                        "Maintenance",
                        "",
                    ),
                    (
                        "Engineer",
                        "Possible valve sticking",
                        9,
                        18,
                        85,
                        "inferred",
                        "Interpretation",
                        "",
                    ),
                ]
                if category == "industrial"
                else [
                    ("Access controller", "Badge read", 8, 8, 9, "observed", "Access", ""),
                    (
                        "Door camera",
                        "Single entry on video",
                        12,
                        13,
                        35,
                        "observed",
                        "Camera",
                        "entry-1",
                    ),
                    (
                        "Witness interview",
                        "Same entry reported later",
                        26,
                        31,
                        60,
                        "reported",
                        "Statement",
                        "entry-1",
                    ),
                    (
                        "Camera log",
                        "Camera coverage unknown",
                        15,
                        24,
                        35,
                        "unknown period",
                        "Gap",
                        "",
                    ),
                ]
            )
            for source, title, lo, hi, arrival, kind, group, identity in samples:
                path = store.path.parent / (source + ".txt")
                path.write_text(f"SYNTHETIC {source} | {title} | {lo} to {hi} s")
                eid = store.register(
                    code, path, source, kind="text", provenance="Synthetic training scenario"
                )
                store.set_available(code, eid, arrival)
                store.save_event(
                    code,
                    title,
                    category=group,
                    source=source,
                    kind=kind,
                    lo=lo,
                    hi=hi,
                    available=arrival,
                    identity=identity,
                    links=[eid],
                )

        if category in ("aviation", "criminal", "industrial"):
            populate_graph(store, code, category)
            from .intelligence import seed

            seed(store, code, category)


def populate_graph(store: Investigations, code: str, category: str) -> None:
    files = {e["source"]: e["id"] for e in store.evidence(code)}
    events = {e["source"]: e["id"] for e in store.events(code)}

    def entity(name, kind="Device", description="Synthetic training entity"):
        return store.save_entity(code, name, kind, description=description)

    def connect(a, b, kind, reason, source=None):
        store.relate(code, a, b, kind, reason, [files[source]] if source else [])

    if category == "aviation":
        aircraft = entity("Training aircraft", "Object")
        for source in ("Radar A", "Radar B", "Epoch fix"):
            device = entity(source + " receiver")
            connect(
                files[source], device, "Observed by", "Synthetic acquisition instrument", source
            )
            connect(
                events[source],
                aircraft,
                "Involves",
                "Position acquisition concerns this aircraft",
                source,
            )
        connect(
            events["Training scenario"],
            aircraft,
            "Involves",
            "Recorder gap concerns this aircraft",
        )
    elif category == "industrial":
        asset = entity("Compressor", "Object")
        valve = entity("Discharge valve", "Object")
        claim = entity(
            "Valve malfunction?",
            "Analyst claim",
            "Unconfirmed possibility only. No cause established.",
        )
        for source, name in [
            ("Pressure sensor", "Pressure sensor"),
            ("Alarm log", "Alarm system"),
            ("PLC", "Controller"),
        ]:
            connect(
                files[source],
                entity(name),
                "Observed by",
                "Instrument named in training record",
                source,
            )
            connect(events[source], asset, "Involves", "Compressor sequence", source)
        connect(
            files["Maintenance record"],
            asset,
            "Associated with",
            "Previous shift filter inspection. No causal link asserted.",
            "Maintenance record",
        )
        connect(
            files["Operator log"],
            asset,
            "Associated with",
            "Operator report concerns the shutdown",
            "Operator log",
        )
        connect(
            events["Service log"],
            valve,
            "Involves",
            "Service entry concerns the valve",
            "Service log",
        )
        connect(
            events["Engineer"],
            claim,
            "Associated with",
            "Unconfirmed interpretation",
            "Engineer",
        )
        connect(claim, valve, "Involves", "Possible malfunction only")
        connect(
            claim,
            events["PLC"],
            "May explain",
            "Hypothesis only. No causal conclusion.",
            "Engineer",
        )
    else:
        site = entity("Warehouse", "Location")
        for source, name, kind in [
            ("Access controller", "Access controller", "Device"),
            ("Door camera", "Camera", "Device"),
            ("Witness interview", "Witness", "Person"),
        ]:
            connect(
                files[source],
                entity(name, kind),
                "Reported by" if kind == "Person" else "Observed by",
                "Synthetic source identification",
                source,
            )
            connect(
                events[source],
                site,
                "Located at",
                "Location of the reported occurrence",
                source,
            )
        connect(
            events["Camera log"],
            site,
            "Associated with",
            "Coverage gap at this location",
            "Camera log",
        )
        connect(
            files["Access log"], site, "Associated with", "Site access record", "Access log"
        )
        connect(
            files["Witness statement"],
            site,
            "Associated with",
            "Reported site only. No responsibility inferred.",
            "Witness statement",
        )
