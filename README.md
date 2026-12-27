# ConfigLens

ConfigLens 0.1.3 is a free, offline-first Windows desktop application for editing and checking local JSON, YAML, and TOML configuration files. It does not need an account, server, or API.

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

The 0.1.3 installer, `ConfigLens-0.1.3-windows-x64-Setup.exe`, has been compiled with Inno Setup 6.7.3 and passed silent per-user install, installed first-launch and silent uninstall tests; checksums and test notes are in the [0.1.3 release notes](docs/RELEASE_NOTES-0.1.3.md). The frozen 0.1.3 portable build was also exercised in a real window on this machine (open, edit, save, line numbers and syntax highlighting, local history restore preserving BOM and CRLF). Testing on a clean Windows machine or a separate Windows user account has not been verified.

## Plugin execution and security

Enabled plugin operations run in a separate worker process over bounded, newline-delimited JSON-RPC. Plugins receive no database object or SQL connection. Worker stderr is kept out of the protocol channel; host-side plugin logs record fixed lifecycle events and never store request text.

**A separate process is not a security sandbox.** It runs as the same Windows user and may still read user files, access the network, or start other processes. OS-level isolation and code-signature verification are not implemented. Community plugins are unsigned and disabled by default. ConfigLens does not install plugin dependencies automatically.

See [installation notes](docs/INSTALL.md), [security notes](docs/SECURITY.md), [third-party notices](THIRD_PARTY_NOTICES.md), and the [plugin API](docs/plugin_api.md).
