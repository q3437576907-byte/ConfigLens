# ConfigLens 0.1.2 — Windows x64

ConfigLens 0.1.2 is a bug-fix release for the Windows x64 offline-first configuration editor. It fixes additional issues found during the 0.1.1 acceptance pass, and includes all changes from 0.1.1.

## Fixed in 0.1.2

- Failed Save As or first-save attempts no longer switch the active document path before validation and the atomic write succeed.
- A corrupted or unreadable history database now shows a readable error dialog instead of raising an uncaught exception, and restoring a version of a deleted file no longer reports a nonexistent backup path.
- Config Converter and JSON Tools now report invalid source configuration in Chinese instead of generic English worker errors; plugin lifecycle and permission errors are localized in the UI.
- JSON, YAML, and TOML syntax errors are shown as concise Chinese location messages instead of raw English parser exceptions.
- The frozen portable build starts its file browser in the portable program folder instead of the internal `_internal` bundle directory.
- Open, save, format, restore, and conversion status messages remain visible instead of being overwritten by the delayed syntax check.
- README and installation notes now document the data-directory fallback behavior.
- The portable build script now works with Windows PowerShell 5.1 as well as PowerShell 7.

## Included from 0.1.1

- First launch on a clean Windows profile no longer crashes when `%LOCALAPPDATA%\ConfigLens` cannot be created or written. The data folder falls back to `ConfigLens-data` next to the program and then `%TEMP%\ConfigLens`, and the status bar shows where data is stored.
- Startup failures now show a readable dialog with the error message and a log path (`%TEMP%\ConfigLens-startup-error.log`) instead of an unhandled exception window.
- An empty, damaged, or replaced SQLite history database is re-initialized automatically; connections are closed after use, and saving/converting keeps working with a clear notice if history is unavailable.
- Two leftover Traditional Chinese UI strings are now Simplified Chinese, and standard Qt dialog buttons are localized (保存/取消/丢弃/是/否).

## Included features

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
| `ConfigLens-0.1.2-windows-x64-portable.zip` | 57,222,529 | `a44160558cbf0e111bc4a50380ce2663caf557ef77bfc2c6d51b8f6811b69f1d` |
| `ConfigLens-0.1.2-windows-x64-Setup.exe` | 43,423,821 | `4d755591dc32b2ea374f1dfdc165ef16061968924c6fe50ff0a4983fd853b692` |

Each artifact has a `.sha256` sidecar file beside it, in the `<sha256>  <file name>` format written by `scripts/make_release_archive.ps1`; `Get-FileHash <file> -Algorithm SHA256` prints the same value in uppercase. The installer and the portable executables are not code-signed.

## Verification status and known limitations

Verified on Windows 11 x64 (build 26300):

- Automated test suite: 50 passed (`pytest`).
- Portable folder: `ConfigLens.exe` and `ConfigLensPluginWorker.exe` are present.
- Clean-profile first launch of the frozen 0.1.2 portable build with an isolated `LOCALAPPDATA`: the main window opened, `ConfigLens/plugins` and `history.sqlite3` (with the `versions` table and index) were created, and the app exited normally.
- Installer: compiled with Inno Setup 6.7.3. Silent per-user installation into an isolated directory succeeded; the installed `ConfigLens.exe` launched normally with an isolated `LOCALAPPDATA` and created its data folder and history database.
- Bundled plugin worker: the installed `ConfigLensPluginWorker.exe` completed JSON-RPC `plugin.initialize`, `plugin.info`, `plugin.register`, and `plugin.shutdown` with the bundled `json-tools` plugin.
- Silent uninstall removed the installed application directory (exit code 0) without touching user data.

Known limitations:

- GUI feature interactions on the frozen 0.1.2 build (open/edit/save/compare/history dialogs) were not re-run in this verification pass; they are covered by the 50-test suite and the 0.1.1 acceptance notes.
- The installer has not been tested on a clean Windows machine or a separate Windows user account.
- The application is unsigned. Windows SmartScreen warnings may occur.
