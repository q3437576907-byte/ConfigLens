# ConfigLens 0.1.1 — Windows x64

ConfigLens 0.1.1 is a bug-fix release for the Windows x64 offline-first configuration editor. It fixes the clean-profile first-launch crash and empty-database initialization failure reported on a fresh machine.

## Fixed in 0.1.1

- First launch on a clean Windows profile no longer crashes when `%LOCALAPPDATA%\ConfigLens` cannot be created or written. The data folder falls back to `ConfigLens-data` next to the program and then `%TEMP%\ConfigLens`, and the status bar shows where data is stored.
- Startup failures now show a readable dialog with the error message and a log path (`%TEMP%\ConfigLens-startup-error.log`) instead of an unhandled exception window.
- An empty, damaged, or replaced SQLite history database is re-initialized automatically; connections are closed after use, and saving/converting keeps working with a clear notice if history is unavailable.
- Two leftover Traditional Chinese UI strings are now Simplified Chinese.
- Standard Qt dialog buttons are now localized (保存/取消/丢弃/是/否 instead of English Save/Cancel/Discard/Yes/No).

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
| `ConfigLens-0.1.1-windows-x64-portable.zip` | 58,671,343 | `55d2455e13dc5add1ebcda89645327c08ca57655fa36edc179e24c16f061d87f` |
| `ConfigLens-0.1.1-windows-x64-Setup.exe` | 43,398,771 | `faab46810b769588e22c87e0edec64c8f4d5c2156cfef30ae6c21af0ce8eb2a6` |

Each artifact has a `.sha256` sidecar file beside it, in the `<sha256>  <file name>` format written by `scripts/make_release_archive.ps1`; `Get-FileHash <file> -Algorithm SHA256` prints the same value in uppercase. The installer and the portable executables are not code-signed.

## Verification status and known limitations

Verified on Windows 11 x64 (build 26300):

- Automated test suite: 35 passed.
- Portable folder: `ConfigLens.exe` and `ConfigLensPluginWorker.exe` are present.
- Installer: compiled with Inno Setup 6.7.3. Silent per-user installation to `%LOCALAPPDATA%\Programs\ConfigLens` and bundled plugin-worker execution were tested in 0.1.0 and the installer source is unchanged apart from the version.
- Clean-profile first launch of the frozen portable build was tested with the real `%LOCALAPPDATA%\ConfigLens` folder removed: the window opened, `history.sqlite3` and the plugin folder were created, and the app exited normally.
- GUI flow tested on the frozen build: open JSON, edit and save (history recorded), view local version history, restore a version (backup created, restore record written), run the JSON Tools format plugin, invalid-JSON save shows the Chinese syntax-error dialog, exit with unsaved changes shows Chinese 保存/取消/丢弃 buttons.
- Fallback was tested by pointing `LOCALAPPDATA` at an unwritable path: the app used `C:\Users\<user>\.configlens` and reported the fallback directory in the status bar.

Known limitations:

- The installer has not been tested on a clean Windows machine or a separate Windows user account.
- The application is unsigned. Windows SmartScreen warnings may occur.