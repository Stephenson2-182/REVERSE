import pytest

from reverse.application.investigations import Investigations
from reverse.domain.graph import shortest


@pytest.mark.parametrize("kind", ["Same event", "Contradicts", "Precedes"])
def test_direction(kind):
    edges = {("x", "y", kind): {}}
    assert (shortest("y", "x", edges, True) is None) == (kind == "Precedes")


def test_graph_support(tmp_path):
    with Investigations(tmp_path / "case.db") as db:
        c = db.create("Case")
        f = tmp_path / "file.json"
        f.write_text('[[0,"E",1,2]]')
        a = db.register(c, f, "S", kind="json")
        b = db.save_event(c, "Reading")
        rid = db.relate(c, a, b, "Supports", "Recording")

        def state():
            g = db.graph(c)
            return g["nodes"][b]["support"], g["edges"][a, b, "Supports"]["state"]

        assert state() == ("Unsupported", "Pending")
        db.review_relation(c, rid, "Disputed")
        assert state() == ("Unsupported", "Disputed")
        assert any("disputed" in r for _, r, *_ in db.graph(c)["findings"])
        db.review_relation(c, rid, "Reviewed")
        assert state()[0] == "Verified support"
        db.review(c, a, "exclude")
        assert state() == ("Unsupported", "Excluded")
        db.review(c, a, "restore", exclude=False)
        with db.db:
            db.db.execute("UPDATE measurements SET value=value+100")
        assert state() == ("Unsupported", "Compromised")


from experiments.intelligence_demo import sensor_csv
from experiments.workspace_demo import populate
from reverse.science.inference import entropy, feasibility, rank_candidates, update
from reverse.science.thermal import fit
from reverse.storage.evaluations import temperatures
from reverse.storage.recovery import backup, verify


def test_bayes_and_gain():
    b = {"evidence": ["a"], "basis": "synthetic", "likelihood": [0.2, 0.8]}
    origins = {"a": ["same"], "b": ["same"]}
    assert update([0.5, 0.5], [b], origins)["posterior"] == pytest.approx([0.2, 0.8])
    for p in ([1, 1], [-1, 2], [float("nan"), 1]):
        with pytest.raises(ValueError):
            update(p, [b], origins)
    for blocks in (
        [b, b],
        [b, dict(b, evidence=["b"])],
        [dict(b, likelihood=[0, 0])],
        [dict(b, likelihood=[0, 1.1])],
    ):
        with pytest.raises(ValueError):
            update([0.5, 0.5], blocks, origins, "assumed")
    assert entropy([0.5, 0.5]) == 1
    c = {
        "name": "test",
        "outcomes": ["a", "b"],
        "conditional": [[1, 0], [0, 1]],
        "basis": "toy",
        "cost": 2,
    }
    assert rank_candidates([0.5, 0.5], [c])[0]["bits_per_cost"] == 0.5
    with pytest.raises(ValueError):
        rank_candidates([0.5, 0.5], [dict(c, conditional=[[1, 1], [0, 1]])])


def test_thermal():
    rows = temperatures(sensor_csv().encode())
    result = fit(rows, 22)
    for (_, low, high), truth in zip(
        result["parameters"].values(), [32, 0.9, 0.012, 1 / 0.012], strict=True
    ):
        assert low < truth < high
    assert "curve" not in fit(rows[:3], 22)
    assert "curve" not in fit([[i, 35, 0.1] for i in range(20)], 22)
    rows[9][1] += 25
    assert fit(rows, 22)["status"] == "model mismatch"
    with pytest.raises(ValueError):
        temperatures(b"t,T,s\n1,2,3")
    with pytest.raises(ValueError):
        temperatures(b"t_s,temperature_C,sigma_C\n1,2,-1")


def test_travel():
    x = {"lo": 0, "hi": 1, "kind": "reported", "links": [], "available": 10}
    y = dict(x, lo=5, hi=6)
    s = {
        "distance_m": 5,
        "minimum_s": 3,
        "maximum_s": 8,
        "from_location": "A",
        "to_location": "B",
        "assumptions": "same traveler",
    }
    assert feasibility(x, y, s)["status"] == "Compatible"
    assert feasibility(x, y, dict(s, minimum_s=5))["status"] == "Indeterminate"
    assert feasibility(x, y, dict(s, minimum_s=7))["status"].startswith("Incompatible")
    assert feasibility(x, y, dict(s, cutoff=9))["status"] == "Insufficient information"


def test_snapshots(tmp_path):
    with Investigations(tmp_path / "demo.db") as db:
        populate(db)
        item = db.evaluations("RV-003")[0]
        with pytest.raises(LookupError):
            db.assess("RV-004", "hypotheses", replay=item["seq"])
        db.assess("RV-003", "hypotheses", replay=item["seq"])
        assert db.evaluations("RV-003")[0]["result"] == item["result"]
        m = item["inputs"]["model"]
        db.review("RV-003", m["blocks"][0]["evidence"][0], "exclude")
        db.assess("RV-003", "hypotheses", m)
        assert "withheld" in db.evaluations("RV-003")[0]["result"]
        backup(db, tmp_path / "copy.zip")
    verify(tmp_path / "copy.zip", tmp_path / "copy.db")
    with Investigations(tmp_path / "copy.db") as db:
        assert db.evaluations("RV-005")[1]["result"]["status"] == "success"
        db.archive("RV-005")
        with pytest.raises(ValueError):
            db.assess("RV-005", "thermal", {})


def test_upgrade_and_escape(tmp_path):
    from reverse.application.datasets import details
    from reverse.application.report import report
    from reverse.application.workspace import snapshot

    path = tmp_path / "legacy.db"
    with Investigations(path) as db:
        code = db.create("<script>alert(1)</script>")
        db.db.executescript("DROP TABLE evaluations; DELETE FROM migrations WHERE version=5;")
    with Investigations(path) as db:
        assert db.evaluations(code) == []
        row = snapshot(db)[0]
        details(db, row, "inspect", {})
        html = report(row, False, {})
        assert code in html and "&lt;script&gt;" in html and "<script>" not in html
