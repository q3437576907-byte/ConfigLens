# ConfigLens 0.1.3 — Windows x64

ConfigLens 0.1.3 is a feature and bug-fix release for the Windows x64 offline-first configuration editor. It includes all changes from 0.1.2.

## Added in 0.1.3

- The editor now shows a line-number gutter and basic JSON/YAML/TOML syntax highlighting.
- Opening files larger than 5 MB asks for confirmation; non-UTF-8 files (GBK/ANSI or UTF-16) are rejected with a readable message instead of crashing or showing mojibake.

## Fixed in 0.1.3

- Open, save, Save As, and history restore preserve the file's original line-ending style (CRLF or LF) and UTF-8 BOM.
- If the open file is changed, deleted, or moved by another program, the status bar reports it and saving asks before overwriting the external change.
- A corrupt history database is moved aside as `history.sqlite3.corrupt-<timestamp>` and rebuilt automatically; transient SQLite errors such as locks are no longer mistaken for corruption.
- Plugin calls run on a background thread, keeping the window responsive; the editor is read-only while a plugin runs, and closing the window waits briefly for a running plugin to finish.
- Host-side plugin logs now rotate (512 KB per file, 3 backups).
- ZIP plugin installation streams members in chunks and verifies the real byte count, rejecting archives whose forged size header would bypass the file-size limit.
- File and folder dialogs remember the last used directory.
- In portable/fallback data-directory modes, plugin data now stays beside the history database that was actually opened.
- Saving retries briefly when Windows transiently denies the atomic replace (for example while a scanner holds the file open).
- The installer architecture check now uses `x64compatible`.

## Removed in 0.1.3

- The unused `configlens.rpc` placeholder package.

## Security limits

Community plugins are disabled by default. Plugin workers run as ordinary same-user child processes; they are not OS sandboxes. Plugins are unsigned. This release does not claim code signing or Microsoft certification.

## Downloads and checksums

| Artifact | Size (bytes) | SHA256 |
| --- | ---: | --- |
| `ConfigLens-0.1.3-windows-x64-portable.zip` | 57,294,587 | `3a8d5aa01faaf00267edef27056639eb0194321153651d8fc61fbe5dbdd5c4cd` |
| `ConfigLens-0.1.3-windows-x64-Setup.exe` | 43,488,669 | `d220272230c00a3a5925a2cd0ab09f2e7bc17f58c9775441458c8e45e65dd3ac` |

Each artifact has a `.sha256` sidecar file beside it, in the `<sha256>  <file name>` format written by `scripts/make_release_archive.ps1`; `Get-FileHash <file> -Algorithm SHA256` prints the same value in uppercase. The installer and the portable executables are not code-signed.

## Verification status and known limitations

Verified on Windows 11 x64 (build 26300):

- Automated test suite: 74 passed (`pytest`, offscreen Qt, run three times in a row).
- Portable folder: built with PyInstaller 6.22.3 / Python 3.14.10; `ConfigLens.exe` and `ConfigLensPluginWorker.exe` are present.
- Real-window GUI pass on the frozen 0.1.3 portable build with an isolated `LOCALAPPDATA`: opened a JSON file with UTF-8 BOM and CRLF, saw the line-number gutter and syntax highlighting, edited and saved (BOM and CRLF preserved), opened local version history, and restored an older version (BOM and CRLF preserved).
- Installer: compiled with Inno Setup 6.7.3. Silent per-user installation into an isolated directory succeeded (exit code 0); the installed `ConfigLens.exe` launched with an isolated `LOCALAPPDATA` and created its `plugins` folder and `history.sqlite3`.
- Silent uninstall removed the installed application directory (exit code 0) and left user data in place.

Known limitations:

- Not tested on a clean Windows machine: no second clean Windows machine or VM was available.
- Not tested under a separate Windows user account: creating one requires administrator rights and the current shell is a standard user.
- The installer and executable files are not code-signed (no certificate); Windows SmartScreen warnings may occur.
- The real-window GUI pass covered open/edit/save and history restore; format conversion, format comparison, JSON Tools, and plugin dialogs were checked only by the automated test suite.
- Plugin workers are ordinary same-user processes, not OS sandboxes; community plugins are unsigned and disabled by default.
