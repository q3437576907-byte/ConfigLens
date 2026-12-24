# Third-party notices

ConfigLens application source is distributed under the MIT License in `LICENSE`.

## Runtime components

- **Qt for Python / PySide6 and Qt libraries**: the Community Edition is available under LGPLv3/GPLv3 terms. ConfigLens uses the Community Edition packages. The portable build keeps the Qt runtime libraries in PyInstaller's separate `_internal` directory; it does not statically link Qt into ConfigLens. Review the applicable license texts and obligations before redistributing modified Qt components. Official references: [Qt for Python licensing](https://doc.qt.io/qtforpython-6/), [Qt commercial licensing overview](https://doc.qt.io/qtforpython-6/commercial/index.html), and [Qt LGPL overview](https://doc.qt.io/qtforpython-6/overviews/qtdoc-lgpl.html).
- **PyYAML**: MIT License. Used at runtime by the YAML parser and Config Converter.
- **Python standard library**: Python Software Foundation License; supplied by the Python runtime bundled by PyInstaller.

## Build and test tools

- **PyInstaller**: GPLv2-or-later with the PyInstaller bootloader exception that permits distribution of applications built with it. It is a build tool; the application does not expose PyInstaller as a runtime feature.
- **pytest and pytest-qt**: test-only dependencies and are not included in the portable application.

## Versions used for the 0.1.2 Windows build

The 0.1.2 Windows x64 portable build and installer were produced from the project virtual environment on Windows 11 x64 with the following packages:

| Component | Version | Role |
| --- | --- | --- |
| Python | 3.14.10 (64-bit) | Runtime bundled by PyInstaller (PSF License) |
| PySide6, PySide6-Essentials, PySide6-Addons, shiboken6 | 6.12.1 | Qt 6.12.1 runtime (LGPLv3/GPLv3, Community Edition) |
| PyYAML | 6.0.5 | Runtime dependency (MIT) |
| PyInstaller | 6.22.3 | Build tool |
| pyinstaller-hooks-contrib | 2026.11 | Build tool |
| altgraph | 0.17.5 | Build tool dependency |
| pefile | 2024.8.26 | Build tool dependency |
| pywin32-ctypes | 0.2.3 | Build tool dependency |
| packaging | 26.4 | Build tool dependency |
| setuptools | 84.2.1 | Build tool dependency |
| pytest | 9.2.0 | Test-only |
| pytest-qt | 4.5.0 | Test-only |
| pluggy | 1.7.0 | Test-only dependency |
| iniconfig | 2.3.1 | Test-only dependency |
| Pygments | 2.21.1 | Test-only dependency |
| colorama | 0.4.6 | Test-only dependency |
| typing_extensions | 4.16.0 | Build tool dependency |

No third-party plugin dependencies are installed automatically.
