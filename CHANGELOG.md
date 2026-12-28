# Changelog

## 0.1.4 — 2026-12-28

### Changed

- README now includes a feature overview, download instructions, verification status, and a main-window screenshot.
- Release builds and installer metadata now use version 0.1.4. No application code changed since 0.1.3.

## 0.1.3 — 2026-12-27

### Added

- The editor now shows a line-number gutter and basic JSON/YAML/TOML syntax highlighting.
- Opening files larger than 5 MB asks for confirmation; non-UTF-8 files (GBK/ANSI or UTF-16) are rejected with a readable message instead of crashing or showing mojibake.

### Fixed

- Open, save, Save As, and history restore preserve the file's original line-ending style (CRLF or LF) and UTF-8 BOM.
- If the open file is changed, deleted, or moved by another program, the status bar reports it and saving asks before overwriting the external change.
- A corrupt history database is moved aside as `history.sqlite3.corrupt-<timestamp>` and rebuilt automatically; transient SQLite errors such as locks are no longer mistaken for corruption.
- Plugin calls run on a background thread, keeping the window responsive; the editor is read-only while a plugin runs, and closing the window waits briefly for a running plugin to finish.
- Host-side plugin logs now rotate (512 KB per file, 3 backups).
- ZIP plugin installation streams members in chunks and verifies the real byte count, rejecting archives whose forged size header would bypass the file-size limit.
- File and folder dialogs remember the last used directory.
- In portable/fallback data-directory modes, plugin data now stays beside the history database that was actually opened.
- Saving now retries briefly when Windows transiently denies the atomic replace (for example while a scanner holds the file open).
- The installer architecture check now uses `x64compatible`.

### Removed

- The unused `configlens.rpc` placeholder package.

## 0.1.2 — 2026-12-24

### Fixed

- Failed Save As or first-save attempts no longer switch the active document path before validation and the atomic write succeed.
- A corrupted or unreadable history database now shows a readable error dialog instead of raising an uncaught exception, and restoring a version of a deleted file no longer reports a nonexistent backup path.
- Config Converter and JSON Tools now report invalid source configuration in Chinese instead of generic English worker errors; plugin lifecycle and permission errors are localized in the UI.
- JSON, YAML, and TOML syntax errors are shown as concise Chinese location messages instead of raw English parser exceptions.
- The frozen portable build starts its file browser in the portable program folder instead of the internal `_internal` bundle directory.
- Open, save, format, restore, and conversion status messages remain visible instead of being overwritten by the delayed syntax check.
- README and installation notes now document the data-directory fallback behavior.
- The portable build script now works with Windows PowerShell 5.1 as well as PowerShell 7: the Python environment probe runs from a temporary script instead of an inline `-c` string whose quotes could be stripped.

## 0.1.1 — 2026-12-24

### Fixed

- First launch on a clean Windows profile no longer crashes when the `%LOCALAPPDATA%\ConfigLens` folder cannot be created: the data folder falls back to a portable `ConfigLens-data` folder next to the program and then `%TEMP%\ConfigLens`, and the status bar shows where data is stored.
- Startup failures now show a readable dialog with the error and a log file path instead of an unhandled exception window.
- An empty, damaged, or replaced SQLite history database is re-initialized automatically; connections are always closed, and save/convert keep working with a clear notice if history is unavailable.
- Replaced two leftover Traditional Chinese UI strings with Simplified Chinese.
- Loaded Qt's built-in Simplified Chinese translations so standard dialog buttons show 保存/取消/丢弃/是/否 instead of English Save/Cancel/Discard/Yes/No.

## 0.1.0 — 2026-12-23

### Added

- Local JSON, YAML, and TOML editing, validation, comparison, atomic saving, and SQLite version history.
- A versioned plugin API and bounded JSON-RPC communication with independent worker processes.
- JSON Tools, Secret Scanner, and Config Converter integrations.
- ZIP and directory plugin installation with manifest and path validation.
- Plugin management UI with permission grants and explicit unsigned/no-OS-isolation warnings.
- Windows x64 portable build and per-user Inno Setup installer source.

### Security and release notes

- Community plugins remain disabled by default and are not automatically installed or enabled.
- Plugin workers are ordinary same-user processes, not OS security sandboxes.
- Code signing and Microsoft certification are not provided.
