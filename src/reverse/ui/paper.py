"""Paginate report blocks in physical points, independent of monitor scaling."""

import base64

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPageSize, QPainter


def print_pages(printer, blocks: list, code: str) -> None:
    printer.setPageSize(QPageSize(QPageSize.A4))
    if hasattr(printer, "setFullPage"):
        printer.setFullPage(True)
    else:
        from PySide6.QtCore import QMarginsF

        printer.setPageMargins(QMarginsF())
    p = QPainter(printer)
    if not p.isActive():
        raise OSError("Cannot open printer")
    try:
        p.scale(printer.resolution() / 72, printer.resolution() / 72)
        page = 0

        def font(size, bold=False):
            f = QFont("Segoe UI")
            f.setPixelSize(size)
            f.setBold(bold)
            p.setFont(f)
            return QFontMetricsF(f)

        def text(x, y, s, color="#17344c"):
            p.setPen(QColor(color))
            p.drawText(x, y, s)

        def start():
            nonlocal page
            if page and not printer.newPage():
                raise OSError("Cannot create page")
            page += 1
            font(10, True)
            text(42, 32, "REVERSE    /    " + code, "#006a79")
            text(
                395,
                32,
                "DESKTOP   /   1.0.0" if code == "USER GUIDE" else "INVESTIGATION REPORT",
            )
            p.fillRect(42, 41, 510, 2, QColor("#0097a5"))
            p.fillRect(42, 795, 510, 1, QColor("#afc8d3"))
            text(
                42,
                813,
                "REVERSE  ·  1.0.0"
                if code == "USER GUIDE"
                else "Local case record     /     " + code,
            )
            text(493, 813, f"Page {page}")
            return 56

        y = start()
        for idx, (kind, value) in enumerate(blocks):
            if kind == "h2" and value == "Evidence and provenance" and page == 1 and y > 440:
                y = start()
            if (
                kind == "h2"
                and idx + 1 < len(blocks)
                and blocks[idx + 1][0] == "img"
                and y > 438
            ):
                y = start()
            if kind == "th":
                header = value
            if kind == "img":
                im = QImage.fromData(base64.b64decode(value))
                if im.isNull():
                    raise ValueError("Invalid figure")
                h = round(510 * im.height() / im.width())
                if y + h > 783:
                    y = start()
                p.drawImage(QRectF(42, y, 510, h), im)
                y += h + 10
                continue
            cells = value if isinstance(value, list) else [value]
            size = {"h1": 22, "h2": 15, "h3": 12, "td": 10, "th": 10}.get(kind, 11)
            step = size + 5
            width = 510 // len(cells)
            fm = font(size, kind in ("th", "h1", "h2", "h3"))

            def wrap(cell, fm=fm, width=width):
                lines = []
                for line in str(cell).splitlines() or [""]:
                    while fm.horizontalAdvance(line) > width - 14:
                        n = 1
                        while (
                            n < len(line) and fm.horizontalAdvance(line[: n + 1]) <= width - 14
                        ):
                            n += 1
                        n = line.rfind(" ", 0, n + 1) or n if " " in line[: n + 1] else n
                        lines.append(line[:n])
                        line = line[n:].lstrip()
                    lines.append(line)
                return lines

            lines = [wrap(c) for c in cells]
            count = max(map(len, lines))
            height = count * step + 6
            reserve = 55 if kind in ("h2", "h3", "th") else 0
            if y + min(height + reserve, 720) > 783:
                y = start()
                if kind == "td":
                    font(10, True)
                    for j, title in enumerate(header):
                        for i, s in enumerate(wrap(title)):
                            text(47 + j * width, y + 11 + 15 * i, s)
                    y += 15 * max(len(wrap(t)) for t in header) + 6
            font(size, kind in ("th", "h1", "h2", "h3"))
            for i in range(count):
                if y + step + 6 > 783:
                    y = start()
                    font(size, kind in ("th", "h1", "h2", "h3"))
                for j, col in enumerate(lines):
                    x = 42 + j * width
                    if kind in ("td", "th"):
                        p.fillRect(
                            x,
                            y,
                            width - 1,
                            step,
                            QColor("#d2eaf0" if kind == "th" else "#f0f5f8"),
                        )
                    if i < len(col):
                        text(
                            x + 5,
                            y + size + 1,
                            col[i],
                            "#006578" if kind.startswith("h") else "#17344c",
                        )
                y += step
            y += 2 if kind == "td" else 7
    finally:
        p.end()
