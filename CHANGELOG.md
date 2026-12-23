# Changelog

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
