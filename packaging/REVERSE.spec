from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, copy_metadata
here=Path(SPECPATH)
data=collect_data_files("reverse",includes=["ui/assets/*","ui/*.qss","storage/migrations/*.sql"])
for name in ("reverse","numpy","scipy","matplotlib","pyqtgraph","PySide6_Essentials","shiboken6"):
    data+=copy_metadata(name)
a=Analysis([str(here/"desktop.py")],pathex=[str(here)],datas=data,
 hiddenimports=["matplotlib.backends.backend_agg","PySide6.QtPrintSupport","PySide6.QtSvg","reverse.demo.workspace","reverse.demo.intelligence"],
 hooksconfig={"matplotlib":{"backends":["Agg"]}},
 excludes=["pytest","pip","ruff","coverage","IPython","tkinter","experiments","PyQt5","PyQt6","PySide2","scipy.tests","numpy.tests","matplotlib.tests"])
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name="REVERSE",console=False,upx=False,
 icon=str(here.parent/"src/reverse/ui/assets/reverse.ico"),version=str(here/"version.txt"))
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name="REVERSE")
