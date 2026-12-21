# REVERSE 1.0.0 · component notices

REVERSE is an academic prototype. No license to the project source is granted by this notice. Third-party components retain their original terms. See the portable licenses directory for included texts, copyright notices and the inventory. Use the release dependency locks to identify exact versions.

## Qt runtime

This application uses unmodified, dynamically loaded Qt 6.8.3, PySide6 Essentials and Shiboken6 under the GNU Lesser General Public License version 3 option. See licenses/LGPL-3.0-only.txt and licenses/GPL-3.0-only.txt. No commercial Qt license is represented. The distribution retains separate libraries in _internal/PySide6 and _internal/shiboken6. Users may replace these components with compatible modified builds, and may reverse engineer the application to debug such modifications. Keep a separate copy and the same DLL names, ABI and relative layout.

Upstream source references include [Qt 6.8.3 sources](https://download.qt.io/archive/qt/6.8/6.8.3/submodules/) and [Qt for Python sources](https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.8.3). Before public redistribution, arrange access to the exact corresponding source and build instructions, check each plugin and its third-party notices and review [Qt redistribution obligations](https://www.qt.io/development/open-source-lgpl-obligations). Links alone are not a completed source distribution.

## Other components

- CPython 3.12 and bundled SQLite, OpenSSL and libffi components. See the interpreter license and incorporated acknowledgments. SQLite is public domain.
- NumPy and SciPy include native BLAS libraries and associated terms. See their bundled license files for OpenBLAS, compiler runtime exceptions and other incorporated works.
- PyQtGraph, Matplotlib, DejaVu and STIX fonts, Pillow, contourpy, cycler, kiwisolver, pyparsing, packaging, fontTools, dateutil, colorama and tzdata. See the included component notices. Color map data includes separate attribution terms.
- PyInstaller bootloader and its [distribution exception](https://pyinstaller.org/en/stable/license.html). The build tools themselves are not required for use.
- Microsoft runtime DLLs accompany the Windows Python and Qt binaries. Confirm redistributable rights for the final compiler runtime set before publishing.

This local build is unsigned. A complete distribution clearance review, including source availability, is outstanding.