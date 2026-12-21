param([Parameter(Mandatory=$true)][string]$Work,
      [string]$Python="python.exe",[string]$Wheelhouse="")
$ErrorActionPreference="Stop"
$root=(Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Work=[IO.Path]::GetFullPath($Work)
if ((Test-Path -LiteralPath $Work) -or $Work.StartsWith($root+"\",[StringComparison]::OrdinalIgnoreCase)) {throw "Choose a new build directory outside the repository."}
function Invoke-CheckedPython {
    & $script:interpreter @args
    if ($LASTEXITCODE -ne 0) {throw "Python failed with status $LASTEXITCODE"}
}
$script:interpreter=$Python
Invoke-CheckedPython -c "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8"
Invoke-CheckedPython -m venv "$Work\env"
$script:interpreter="$Work\env\Scripts\python.exe"
Push-Location $root
try {
    $options=@()
    if ($Wheelhouse) {$options=@("--no-index","--find-links",$Wheelhouse)}
    Invoke-CheckedPython -m pip install @options --only-binary=:all: -r packaging/requirements-build.txt
    Invoke-CheckedPython packaging/icon.py
    Invoke-CheckedPython -m pip wheel --no-index --no-deps --no-build-isolation -w $Work .
    Invoke-CheckedPython -m pip install --no-index --no-deps "$Work\reverse-1.0.0-py3-none-any.whl"
    Invoke-CheckedPython -m pip check
    Push-Location $Work
    try {Invoke-CheckedPython -I "$root\packaging\wheel_check.py"} finally {Pop-Location}
    Invoke-CheckedPython -I -m PyInstaller --distpath "$Work\dist" --workpath "$Work\build" packaging/REVERSE.spec
    Invoke-CheckedPython packaging/manual.py
    Invoke-CheckedPython packaging/notices.py "$Work\dist\REVERSE"
    Invoke-CheckedPython packaging/validate.py "$Work\dist\REVERSE"
    Invoke-CheckedPython packaging/portable.py "$Work\dist\REVERSE" $Work
    $extracted=Get-ChildItem -LiteralPath $Work -Directory -Filter "Release check *"
    Invoke-CheckedPython packaging/validate.py (Join-Path $extracted.FullName "REVERSE")
} finally {Pop-Location}
