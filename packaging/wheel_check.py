"""Run via python -I from outside the repository after a noneditable wheel install."""

import sys
from importlib.metadata import version
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

import reverse
from reverse.ui.app import application
from reverse.ui.controller import Worker

assert find_spec("experiments") is None
assert Path(reverse.__file__).is_relative_to(Path(sys.prefix))
assert reverse.__version__ == version("reverse") == "1.0.0"
app = application()
with TemporaryDirectory() as d:
    worker = Worker(Path(d) / "never.db", True)
    result = []
    worker.completed.connect(lambda rows, *_: result.extend(rows))
    worker.failed.connect(print)
    worker.perform("load", "", {})
    assert len(result) == 5 and not (Path(d) / "never.db").exists()
    db = worker.store
    assert db.history("RV-003")[0]["status"] == "success"
    assert db.evaluations("RV-003")[0]["result"]["bayesian"]["posterior"]
    assert db.evaluations("RV-004")[1]["result"]["status"].startswith("Incompatible")
    assert db.evaluations("RV-005")[1]["result"]["status"] == "success"
    db.db.close()
    worker.folder.cleanup()
print(reverse.__version__, "wheel isolated, five cases, three scientific checks passed")
