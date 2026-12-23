# Third-party notices

ConfigLens application source is distributed under the MIT License in `LICENSE`.

## Runtime components

- **Qt for Python / PySide6 and Qt libraries**: the Community Edition is available under LGPLv3/GPLv3 terms. ConfigLens uses the Community Edition packages. The portable build keeps the Qt runtime libraries in PyInstaller's separate `_internal` directory; it does not statically link Qt into ConfigLens. Review the applicable license texts and obligations before redistributing modified Qt components. Official references: [Qt for Python licensing](https://doc.qt.io/qtforpython-6/), [Qt commercial licensing overview](https://doc.qt.io/qtforpython-6/commercial/index.html), and [Qt LGPL overview](https://doc.qt.io/qtforpython-6/overviews/qtdoc-lgpl.html).
- **PyYAML**: MIT License. Used at runtime by the YAML parser and Config Converter.
- **Python standard library**: Python Software Foundation License; supplied by the Python runtime bundled by PyInstaller.

## Build and test tools

- **PyInstaller**: GPLv2-or-later with the PyInstaller bootloader exception that permits distribution of applications built with it. It is a build tool; the application does not expose PyInstaller as a runtime feature.
- **pytest and pytest-qt**: test-only dependencies and are not included in the portable application.

Package versions used for the 0.1.0 Windows build are recorded in the release report. No third-party plugin dependencies are installed automatically.
