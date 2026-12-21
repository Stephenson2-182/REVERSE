"""Local preview and export using only Qt."""

import base64
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage, QPainter
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import QFileDialog, QMessageBox, QTextBrowser, QVBoxLayout, QWidget

from reverse.application.report import report

from .figures import figure
from .graph_scene import Canvas
from .paper import print_pages
from .tables import button, line


def png(pix):
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    if not pix.save(buf, "PNG"):
        raise ValueError("Unable to encode figure")
    return base64.b64encode(bytes(buf.data())).decode("ascii")


class Reports(QWidget):
    def __init__(self, ws):
        super().__init__()
        self.ws = ws
        self.data = ws.row["graph"]
        v = QVBoxLayout(self)
        v.addWidget(
            line(
                button("Refresh preview", self.render),
                button("Export HTML", lambda: self.export("html"), True),
                button("Export PDF", lambda: self.export("pdf")),
                button("Print", self.print_report),
            )
        )
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.setStyleSheet("background:white;color:#142f48;padding:14px;")
        v.addWidget(self.browser)
        self.html = ""

    def showEvent(self, event):
        super().showEvent(event)
        if not self.html:
            self.render()

    def render(self):
        images = {}
        if self.data["nodes"]:
            view = Canvas(self)
            view.draw_graph(self.data["nodes"], self.data["edges"])
            pix = QImage(1400, 840, QImage.Format_RGB32)
            pix.fill("#091421")
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.Antialiasing)
            try:
                view.scene().render(
                    painter, source=view.scene().itemsBoundingRect().adjusted(-12, -12, 12, 12)
                )
            finally:
                painter.end()
            images["graph"] = png(pix)
            view.deleteLater()
        for run in self.ws.row["runs"]:
            if "estimate" in run and run.get("path"):
                images[run["id"]] = figure(run)
        for e in self.ws.row["evaluations"]:
            if e["kind"] == "thermal" and e["result"]["status"] == "success":
                images[e["seq"]] = figure(e, True)
        self.blocks = []
        self.html = report(self.ws.row, self.ws.host.demo, images, self.blocks)
        self.browser.setHtml(self.html)

    def export(self, ext):
        filename = QFileDialog.getSaveFileName(
            self, "Export report", self.ws.row["code"] + "." + ext, "Report (*." + ext + ")"
        )[0]
        if not filename:
            return
        try:
            if ext == "html":
                Path(filename).write_text(self.html, encoding="utf8")
            else:
                self.pdf(filename)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Export failed", str(exc))

    def pdf(self, path):
        from PySide6.QtGui import QPdfWriter

        printer = QPdfWriter(str(path))
        printer.setResolution(600)
        printer.setTitle("REVERSE · " + self.ws.row["code"])
        print_pages(printer, self.blocks, self.ws.row["code"])

    def print_report(self):
        printer = QPrinter(QPrinter.HighResolution)
        if QPrintDialog(printer, self).exec():
            print_pages(printer, self.blocks, self.ws.row["code"])
