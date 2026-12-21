"""Stage redistributable notice texts from the pinned build environment."""

import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path


def stage(target: Path):
    here = Path(__file__).resolve().parent
    out = target / "licenses"
    shutil.copytree(here / "licenses", out, dirs_exist_ok=True)
    shutil.copy2(Path(sys.base_prefix) / "LICENSE.txt", out / "CPython.txt")
    names = [x.split("==")[0] for x in (here / "runtime.txt").read_text().splitlines()]
    inventory = []
    for name in [*names, "pyinstaller"]:
        d = distribution(name)
        inventory.append(f"{name} {d.version}")
        for entry in d.files:
            if not any(
                k in entry.name.lower()
                for k in ("license", "copying", "authors", "notice", "copyright", "bundled")
            ):
                continue
            if entry.suffix.lower() in (".py", ".pyc", ".dll", ".pyd", ".so", ".exe"):
                continue
            if ".." in entry.parts or "Commercial" in entry.name:
                continue
            dest = out / name / entry
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(entry.locate(), dest)
    (out / "inventory.txt").write_text("\n".join(inventory) + "\n", encoding="utf8")
    shutil.copyfile(here.parent / "THIRD_PARTY_NOTICES.md", target / "THIRD_PARTY_NOTICES.md")
    for name in [
        "USER_GUIDE.md",
        "DEMO_GUIDE.md",
        "DEMO_GUIDE_FR.md",
        "REVERSE-User-Guide.pdf",
    ]:
        shutil.copyfile(here.parent / "docs" / name, target / name)
    shutil.copyfile(target / "REVERSE.exe", target / "REVERSE Demo.exe")
    for f in (target / "_internal").glob("reverse-*.dist-info/direct_url.json"):
        f.unlink()


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
