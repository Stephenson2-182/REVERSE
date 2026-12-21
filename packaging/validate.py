"""Exercise both released executables with isolated application data."""

import argparse
import base64
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
import time
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageStat


def check(root: Path):
    sandbox = Path(tempfile.mkdtemp(prefix="reverse-validation-")).resolve()
    print(sandbox, flush=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("PYTHON", "VIRTUAL_ENV", "QT_", "MPL", "CONDA"))
    }
    env.update(
        LOCALAPPDATA=str(sandbox),
        PATH=os.environ["SystemRoot"] + "\\System32;" + os.environ["SystemRoot"],
    )
    db = sandbox / "REVERSE" / "cases.sqlite3"
    stats = []
    for i in range(3):
        demo = i == 2
        exe = root / ("REVERSE Demo.exe" if demo else "REVERSE.exe")
        mode = "demo" if demo else "regular"
        result = sandbox / (mode + ".json")
        if demo:
            before = hashlib.sha256(db.read_bytes()).digest()
        start = time.perf_counter()
        proc = subprocess.Popen(
            [str(exe), "--validate-release"], cwd=root if i == 0 else sandbox, env=env
        )
        stamp = result.stat().st_mtime_ns if result.exists() else None
        first = None
        while proc.poll() is None:
            if result.exists() and result.stat().st_mtime_ns != stamp and first is None:
                first = time.perf_counter() - start
            if time.perf_counter() - start > 180:
                proc.terminate()
                raise TimeoutError(exe)
            time.sleep(0.02)
        print(mode, proc.returncode, first, flush=True)
        assert proc.returncode == 0
        data = json.loads(result.read_text("utf8"))
        assert data["platform"] == "windows"
        data["process_to_ready_s"] = first
        stats.append(data)
        if i == 0:
            assert data["recovery"]
        if i == 1:
            assert data["reopened"]
    assert hashlib.sha256(db.read_bytes()).digest() == before
    assert data["complete"] and data["cases"] == 5
    for x, y in zip(
        data["posterior"] + [data["bits"]] + data["gains"],
        [0.432432, 0.432432, 0.135135, 1.436220, 0.536859, 0.287616],
        strict=True,
    ):
        assert math.isclose(x, y, abs_tol=1e-6)
    assert any(abs(v[0] - 83.24) < 0.001 for v in data["parameters"].values())
    for text, expected in zip(
        data["routes"], ["Incompatible", "Indeterminate", "Compatible"], strict=True
    ):
        assert expected in text
    for html in sandbox.glob("RV-*.html"):
        images = re.findall('base64,([^"]+)', html.read_text("utf8"))
        assert len(images) >= (1 if html.stem == "RV-004" else 2)
        for image in images:
            with Image.open(BytesIO(base64.b64decode(image))) as pic:
                assert ImageStat.Stat(pic.convert("L")).stddev[0] > 4
        assert html.with_suffix(".pdf").stat().st_size > 40000
    assert len(list(sandbox.glob("RV-*.html"))) == 3
    (sandbox / "validation.json").write_text(json.dumps(stats, indent=2), encoding="utf8")
    print("PASS", sandbox)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    check(parser.parse_args().root.resolve())
