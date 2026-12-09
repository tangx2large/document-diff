# Third-party notices

Document Diff itself is released under the MIT License (see `LICENSE`).
It depends on the components below, each under its own licence. This file
must be shipped with every binary distribution.

| Component | Used for | Licence |
| --- | --- | --- |
| [Qt 6](https://www.qt.io/) and [PySide6-Essentials](https://pypi.org/project/PySide6-Essentials/) | User interface | LGPL-3.0-only (Qt also offers GPL and commercial licences) |
| [shiboken6](https://pypi.org/project/shiboken6/) | Qt bindings runtime | LGPL-3.0-only |
| [pypdf](https://github.com/py-pdf/pypdf) | PDF text extraction | BSD-3-Clause |
| [python-docx](https://github.com/python-openxml/python-docx) | DOCX package access | MIT |
| [lxml](https://lxml.de/) (dependency of python-docx) | XML parsing inside python-docx | BSD-3-Clause; bundles libxml2 and libxslt (MIT) |
| [typing_extensions](https://github.com/python/typing_extensions) (dependency of python-docx) | Typing helpers | PSF-2.0 |
| [Python](https://www.python.org/) runtime (binary builds only) | Interpreter | PSF-2.0 |
| [PyInstaller](https://pyinstaller.org/) bootloader (binary builds only) | Program launcher | GPL-2.0-or-later with a special exception that permits distributing bundled programs under any licence |

Licence texts: each Python package ships its own licence file inside its
`*.dist-info` folder. The Windows build (`scripts/collect_licenses.py`) copies
those files into `licenses/` next to the program.

The PySide6 packages do not contain the LGPL and GPL texts themselves, so this
repository keeps verbatim copies from <https://www.gnu.org/licenses/> in
`packaging/licenses/` (`lgpl-3.0.txt`, `gpl-3.0.txt`). The build copies them
into `licenses/` as well and checks their SHA-256 hashes, so every build,
local or released, carries them; the release build refuses to continue
without them.

## Qt and the LGPL

Qt and PySide6 are used unmodified and are dynamically linked. To keep the
rights the LGPL gives you:

* The Windows build is a **folder** (PyInstaller "onedir"), not a single
  self-extracting executable. The Qt libraries are ordinary `.dll` files
  inside `_internal/PySide6/`, and you may replace them with your own build
  of a compatible Qt version.
* The Qt and PySide6 source code is available from
  <https://download.qt.io/official_releases/> and
  <https://code.qt.io/cgit/pyside/pyside-setup.git/>.
* Released builds carry the full LGPL-3.0 and GPL-3.0 texts under `licenses/`
  (see above).

Only the "Essentials" part of PySide6 is used (QtCore, QtGui, QtWidgets), and
the build leaves out Qt's networking library. No Qt add-on module, and nothing
under a GPL-only or commercial-only Qt licence, is included.

## What was deliberately not used

* **PyMuPDF / MuPDF** — AGPL-3.0 (or a commercial licence). Bundling it would
  put the whole distribution under the AGPL, so pypdf is used instead even
  though its layout analysis is simpler.
* No telemetry, analytics, crash-reporting or update-check library of any kind.
