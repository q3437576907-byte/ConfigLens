# ConfigLens 0.1.4 — Windows x64

ConfigLens 0.1.4 is a documentation refresh release for the Windows x64 offline-first configuration editor. It includes all changes from 0.1.3. No application code changed between 0.1.3 and 0.1.4.

## Changed in 0.1.4

- README now includes a feature overview, download instructions, verification status, and a main-window screenshot (`docs/screenshot-main.png`).
- Release builds, installer metadata, and bundled documentation now use version 0.1.4.

## Security limits

Community plugins are disabled by default. Plugin workers run as ordinary same-user child processes; they are not OS sandboxes. Plugins are unsigned. This release does not claim code signing or Microsoft certification.

## Downloads and checksums

| Artifact | Size (bytes) | SHA256 |
| --- | ---: | --- |
| `ConfigLens-0.1.4-windows-x64-portable.zip` | 57,295,369 | `574d204c4000f8d695eb95c92ed853ccc2090f229a74ef102a8f8d258111be17` |
| `ConfigLens-0.1.4-windows-x64-Setup.exe` | 43,491,610 | `0343157ff5e055640142398e93c4cb3775f548ff0bbbd22e5004766b2cbc739c` |

Each artifact has a `.sha256` sidecar file beside it, in the `<sha256>  <file name>` format; `Get-FileHash <file> -Algorithm SHA256` prints the same value in uppercase. The installer and the portable executables are not code-signed.

## Verification status and known limitations

Verified on Windows 11 x64 (build 26300):

- Automated test suite: 74 passed (`pytest`, offscreen Qt, Python 3.14.10).
- Portable folder: built with PyInstaller 6.22.3 / Python 3.14.10; `ConfigLens.exe` and `ConfigLensPluginWorker.exe` are present. A frozen-build smoke launch with an isolated `LOCALAPPDATA` opened the main window and created its data directory.
- Installer: compiled with Inno Setup 6.7.3. Silent per-user installation into an isolated directory succeeded (exit code 0); the installed `ConfigLens.exe` launched with an isolated `LOCALAPPDATA` and showed its window; silent uninstall removed the installed application directory (exit code 0) and left user data in place.
- The full real-window GUI pass recorded in the [0.1.3 release notes](RELEASE_NOTES-0.1.3.md) applies to the same application code: open/edit/save and history restore with BOM and CRLF preserved.

Known limitations:

- Not tested on a clean Windows machine: no second clean Windows machine or VM was available.
- Not tested under a separate Windows user account: creating one requires administrator rights and the current shell is a standard user.
- The installer and executable files are not code-signed (no certificate); Windows SmartScreen warnings may occur.
- Format conversion, format comparison, JSON Tools, and plugin dialogs are covered only by the automated test suite, not by a manual GUI pass.
- Plugin workers are ordinary same-user processes, not OS sandboxes; community plugins are unsigned and disabled by default.
