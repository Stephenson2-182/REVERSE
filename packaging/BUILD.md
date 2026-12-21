# Rebuild the portable release

Use Windows x64 with a trusted CPython 3.12 x64, writable temporary space and a logged-in desktop. Allow at least 3 GB of free space. Open PowerShell in the project root. Select a new work folder outside the checkout. No global package installation is needed.

```powershell
$python = py -3.12 -c "import sys; print(sys.executable)"
$work = Join-Path $env:TEMP ("reverse-build-" + [guid]::NewGuid())
.\packaging\build.ps1 -Python $python -Work $work
```

For a disconnected build, stage the pinned wheels using pip download --only-binary=:all: -r packaging/requirements-build.txt and pass -Wheelhouse with their directory. The recorded reference build used pip 26.3. No compiler is needed for the supplied wheel set. Do not enable Python optimization because the validation gates use assertions.

The workflow generates the icon, installs the noneditable wheel, verifies it outside the source tree using isolated Python, then analyzes the installed application. The GUI entry point uses freeze_support and never dispatches CLI experiments. Copying only the small entry executable provides demo selection by filename. The shared runtime remains beside it. The PyInstaller spec includes selected metadata, SVG and QSS assets, migrations and Qt print and image support. Matplotlib uses Agg for reports. The original experiments paths are compatibility exports.

The acceptance harness uses disposable local application data and separate settings. It launches actual Windows executables with --validate-release and an isolated environment, verifies database persistence, numerical references and exports, and writes measurements in a fresh reverse-validation folder under TEMP. Treat these checks as development-host validation. The first-run timing includes startup and readiness polling. It does not flush operating-system caches. Allow a few minutes. The ZIP is extracted to a Unicode path, compared byte for byte and retested.

The same steps were executed in stages for 1.0.0. Build timestamps, generated case IDs, report dates, signatures and filesystem locations can change artifact hashes. Repeat validation for each candidate. Keep release artifacts outside the checkout.

## Optional installer

Use Inno Setup 6.4 or later. From a developer prompt with ISCC, supply the verified portable folder to the compiler using the command below. The installer is per user and references the complete portable folder. It has no rule that deletes data from the separate user profile catalog. Test install, launch, upgrade and uninstall in a disposable Windows account before distribution.

```powershell
ISCC.exe "/DPortable=$work\dist\REVERSE" "/O$work" packaging\setup.iss
```

No installer was compiled for the current release. Preserve bundled notices. Review Qt corresponding source delivery, plugin licensing and Windows redistributable rights before external redistribution.
