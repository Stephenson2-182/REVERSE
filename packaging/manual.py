"""Render the plain Markdown guide using the same A4 engine as reports."""

from pathlib import Path

from PySide6.QtGui import QPdfWriter

from reverse.ui.app import application
from reverse.ui.paper import print_pages

app = application()
docs = Path(__file__).resolve().parents[1] / "docs"
blocks = []
for s in (docs / "USER_GUIDE.md").read_text(encoding="utf8").splitlines():
    if not s:
        continue
    n = len(s) - len(s.lstrip("#"))
    blocks.append((f"h{n}" if n else "p", s[n:].strip()))
pdf = QPdfWriter(str(docs / "REVERSE-User-Guide.pdf"))
pdf.setResolution(600)
pdf.setTitle("REVERSE · User guide")
print_pages(pdf, blocks, "USER GUIDE")
del pdf
