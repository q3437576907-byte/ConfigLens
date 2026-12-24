# Changelog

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
