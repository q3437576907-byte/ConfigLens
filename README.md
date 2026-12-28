# ConfigLens

ConfigLens is a free, local-first Windows desktop application for editing, validating, and managing JSON, YAML, and TOML configuration files. It is built for developers and system administrators who edit config files by hand and want syntax-aware editing, safe saves, local version history, format tools, and a plugin runtime without an account, server, or API.

Current release: **0.1.4** for Windows x64 ([release notes](docs/RELEASE_NOTES-0.1.4.md)). MIT licensed.

![ConfigLens main window](docs/screenshot-main.png)

## Download and run

- **Portable:** download `ConfigLens-0.1.4-windows-x64-portable.zip` from [GitHub Releases](https://github.com/q3437576907-byte/ConfigLens/releases/latest), extract it, and run `ConfigLens.exe`. Python is not required.
- **Installer:** download and run `ConfigLens-0.1.4-windows-x64-Setup.exe`. It installs per-user and does not require administrator rights. Uninstalling keeps your data in `%LOCALAPPDATA%\ConfigLens`.
- SHA256 sidecar files sit beside both downloads. The binaries are not code-signed, so Windows SmartScreen may show a warning.

## Features

- **Syntax-aware editor:** line-number gutter and syntax highlighting for JSON, YAML, and TOML, with validation before saving.
- **Safe file handling:** atomic saves that retry brief Windows sharing violations; preserves the original CRLF/LF line endings and UTF-8 BOM; asks before opening files over 5 MB; rejects non-UTF-8 files (GBK/ANSI, UTF-16) with a readable message.
- **External-change guard:** the status bar reports when another program changes, deletes, or moves the open file; saving asks before overwriting the external change or recreating a deleted file.
- **Local history:** saved versions are stored in a local SQLite database and can be restored (with a backup of the current file first). A corrupted history database is moved aside as `history.sqlite3.corrupt-<timestamp>` and rebuilt automatically.
- **Format tools:** compare two configuration files and convert JSON, YAML, or TOML to another format with a preview and conversion warnings before saving; JSON Tools adds format, compact, and validate actions.
- **Secret scanner:** reports line numbers and rule names for suspected credentials using a fixed `<redacted>` marker, never the matched values.
- **Plugin runtime:** enabled plugins run in a separate worker process over bounded JSON-RPC with declared permissions; plugins are unsigned and disabled by default. A separate process is not a security sandbox — see [Security notes](docs/SECURITY.md).
- **Predictable local storage:** history, plugin state, and logs live under `%LOCALAPPDATA%\ConfigLens`, with fallbacks beside the program and then in `%TEMP%`; running the portable build does not write user data into the program folder.

## Verification status

- Automated suite: 74 tests pass, run three times in a row (offscreen Qt, Python 3.14).
- Real-window check on the frozen 0.1.3 portable build (same application code as 0.1.4): open a JSON file with UTF-8 BOM and CRLF, line numbers and syntax highlighting visible, edit and save, open local history and restore an older version — BOM and CRLF preserved.
- Installer built with Inno Setup 6.7.3: silent per-user install, installed first launch, and silent uninstall passed (user data kept on uninstall).
- Not yet verified: clean Windows machine, separate Windows user account, and code signing. Format conversion, comparison, JSON Tools, and plugin dialogs were covered by automated tests, not the manual GUI pass. Details are in the [0.1.4 release notes](docs/RELEASE_NOTES-0.1.4.md).

## Requirements

- Windows 10 or Windows 11, x64
- Python 3.11 or later for development; the Windows release is bundled and does not require Python

## Set up a development environment

From this directory in PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test,build]"
```

If the Python launcher is unavailable, create the virtual environment with an installed Python executable. ConfigLens and build dependencies stay in `.venv`.

## Run from source

```powershell
python -m configlens
```

The left pane browses local files and the main pane edits them. Saving validates the document and uses atomic replacement. Saved versions are stored in a local SQLite database under `%LOCALAPPDATA%\ConfigLens`; if that folder cannot be written, ConfigLens falls back to `ConfigLens-data` next to the program and then `%TEMP%\ConfigLens`, and the status bar shows the directory in use. Opening and saving keep the file's original line endings (CRLF or LF) and UTF-8 BOM; files larger than 5 MB ask for confirmation before opening, non-UTF-8 files are rejected with a readable message, and if the open file is changed or deleted by another program, saving asks before overwriting. If the history database is corrupt, it is renamed to `history.sqlite3.corrupt-<timestamp>` and a fresh one is created automatically. Plugin calls run on a background thread so slow workers do not freeze the window.

## Run checks

```powershell
python -m compileall -q src tests official_plugins
python -m pytest
```

## Windows portable build

The release build uses the project virtual environment, checks for 64-bit Python and a Python 3.14-compatible PyInstaller, and creates:

```text
dist/ConfigLens-Portable/ConfigLens.exe
dist/ConfigLens-Portable/ConfigLensPluginWorker.exe
```

Build it with:

```powershell
.\scripts\build_portable.ps1
```

The portable folder can be copied and launched from another directory. User data is stored in `%LOCALAPPDATA%\ConfigLens`, outside the portable folder; when that location is not writable, the fallback locations described above are used. Create a release ZIP and SHA256 sidecar after testing with:

```powershell
.\scripts\make_release_archive.ps1
```

## Windows installer

The Inno Setup source is `installer/ConfigLens.iss`. It is configured for a per-user installation (`ArchitecturesAllowed=x64compatible`), optional desktop and Start Menu shortcuts, and leaves `%LOCALAPPDATA%\ConfigLens` untouched on uninstall. Compile it with Inno Setup after building and testing the portable folder.

The 0.1.4 installer, `ConfigLens-0.1.4-windows-x64-Setup.exe`, has been compiled with Inno Setup 6.7.3 and passed silent per-user install, installed first-launch and silent uninstall tests; checksums and test notes are in the [0.1.4 release notes](docs/RELEASE_NOTES-0.1.4.md). The frozen 0.1.3 portable build (same application code as 0.1.4) was also exercised in a real window on this machine (open, edit, save, line numbers and syntax highlighting, local history restore preserving BOM and CRLF). Testing on a clean Windows machine or a separate Windows user account has not been verified.

## Plugin execution and security

Enabled plugin operations run in a separate worker process over bounded, newline-delimited JSON-RPC. Plugins receive no database object or SQL connection. Worker stderr is kept out of the protocol channel; host-side plugin logs record fixed lifecycle events and never store request text.

**A separate process is not a security sandbox.** It runs as the same Windows user and may still read user files, access the network, or start other processes. OS-level isolation and code-signature verification are not implemented. Community plugins are unsigned and disabled by default. ConfigLens does not install plugin dependencies automatically.

## Documentation and contributing

- [Installation notes](docs/INSTALL.md)
- [Security notes](docs/SECURITY.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)
- [Plugin API](docs/plugin_api.md)
- [Contributing guidelines](CONTRIBUTING.md)

Issues and focused pull requests are welcome. ConfigLens is an early public release maintained by a single primary maintainer; adoption is still growing.

## License

MIT. See [LICENSE](LICENSE).
