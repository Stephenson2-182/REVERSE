"""Exercise installed-style imports from a working directory without experiments."""

import subprocess
import sys
from importlib.resources import files

from PIL import Image


def test_isolated_demo(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            """
import sys
class Guard:
    def find_spec(self, fullname, *args):
        if fullname.split('.')[0]=='experiments':
            raise ModuleNotFoundError(fullname)
sys.meta_path.insert(0,Guard())
from reverse.ui.controller import Worker
from reverse import __version__
assert __version__=="1.0.0"
w=Worker(None,True)
rows=[]
w.completed.connect(lambda cases,*args:rows.extend(cases))
w.failed.connect(print)
w.perform("load","",{})
assert len(rows)==5
assert w.store.history("RV-003")[0]["status"]=="success"
assert all(w.store.evaluations(k) for k in ("RV-003","RV-004","RV-005"))
w.store.db.close()
w.folder.cleanup()
""",
        ],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_windows_resources():
    root = files("reverse")
    assert root.joinpath("ui/dark.qss").is_file()
    assert all(root.joinpath(f"storage/migrations/{i:03}.sql").is_file() for i in range(1, 6))
    with Image.open(root.joinpath("ui/assets/reverse.ico")) as icon:
        assert icon.ico.sizes() == {(s, s) for s in (16, 24, 32, 48, 64, 128, 256)}


def test_single_generator():
    from experiments.baseline.synthetic import generate
    from experiments.workspace_demo import populate
    from reverse.demo import synthetic, workspace

    assert generate is synthetic.generate and populate is workspace.populate
