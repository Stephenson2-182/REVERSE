@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
 echo The REVERSE virtual environment is missing. Follow README.md to install it.
 pause
 exit /b 1
)
"%PY%" -c "import reverse, PySide6.QtWidgets, PySide6.QtSvg, numpy, scipy, pyqtgraph" || (
 echo Dependencies unavailable. Follow the installation instructions in README.md.
 pause
 exit /b 1
)
"%PY%" -m reverse gui --demo
if errorlevel 1 (
 echo REVERSE could not start. Review the error above.
 pause
 exit /b 1
)
popd
endlocal
