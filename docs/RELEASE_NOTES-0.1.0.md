# ConfigLens 0.1.0 — Windows x64

ConfigLens 0.1.0 is the first prepared Windows x64 release of the offline-first configuration editor.

## Included

- JSON, YAML, and TOML editing, syntax checks, JSON formatting, diff comparison, and local SQLite history.
- JSON Tools for formatting, minifying, and validating JSON.
- Secret Scanner for local, redacted scans of the current document.
- Config Converter with a preview and explicit warnings before the user saves converted output.
- A plugin manager that supports ZIP and folder installation, manifest checks, enable/disable, and community plugin removal.

## Security limits

Community plugins are disabled by default. Plugin workers run as ordinary same-user child processes; they are not OS sandboxes. Plugins are unsigned. This release does not claim code signing or Microsoft certification.

## Downloads and checksums

| Artifact | Size (bytes) | SHA256 |
| --- | ---: | --- |
| `ConfigLens-0.1.0-windows-x64-portable.zip` | 60,765,945 | `f1bc64180c514b3c94e3bc9e2028db9eb1e94f8d0a1e9e81c296c254dca8921f` |
| `ConfigLens-0.1.0-windows-x64-Setup.exe` | 45,010,169 | `057d529c4f8d19298807aac85e4460f256caf85a3acfb978d4596311fc192500` |

Each artifact has a `.sha256` sidecar file beside it, in the `<sha256>  <file name>` format written by `scripts/make_release_archive.ps1`; `Get-FileHash <file> -Algorithm SHA256` prints the same value in uppercase. The installer and the portable executables are not code-signed.

## Verification status and known limitations

Verified on Windows 11 x64 (build 26300):

- Automated test suite: 31 passed.
- Portable folder: `ConfigLens.exe` and `ConfigLensPluginWorker.exe` are present; the portable ZIP extracts to the same 233 files as the portable folder.
- Installer: compiled with Inno Setup 6.7.3. Silent per-user installation to `%LOCALAPPDATA%\Programs\ConfigLens`, the bundled plugin worker (JSON Tools, Secret Scanner, Config Converter) and silent uninstallation were tested. Uninstall removed the application files and the uninstall registry entry and left `%LOCALAPPDATA%\ConfigLens` (SQLite history) unchanged.
- The installed application's first graphical launch was tested in an isolated environment.
- The main window opened and closed normally.
- The isolated launch created its database and plugin directory under the redirected test profile.
- The existing user data directory remained unchanged, including its database hash, size, and modification time.
- No unexpected application processes, startup entries, or shortcuts were detected.

Known limitations:

- GUI acceptance covered initial startup and normal shutdown only; GUI feature interactions were not tested.
- The installer has not been tested on a clean Windows machine or a separate Windows user account.
- The application is unsigned. Windows SmartScreen warnings may occur.
- Windows-level shell caches and other operating-system artifacts were not exhaustively audited. The isolation result applies to the checked application data paths, not to a claim of zero system-wide traces.
