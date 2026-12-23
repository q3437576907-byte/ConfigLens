# Installing and running ConfigLens

## Portable folder

1. Extract `ConfigLens-0.1.0-windows-x64-portable.zip` to a folder you can write to, such as a folder under Downloads or Documents.
2. Run `ConfigLens.exe` from the extracted `ConfigLens-Portable` folder. Python is not required.
3. The application can be launched with any current working directory. The plugin worker executable must remain beside `ConfigLens.exe`.

Config files are saved to the locations the user chooses. SQLite history, plugin state, installed community plugins, and host-side plugin logs are stored separately under `%LOCALAPPDATA%\ConfigLens`; they are not written into the portable folder.

## Per-user installer

The source installer is `installer/ConfigLens.iss`. It requires Inno Setup 6 to compile. Its default destination is `%LOCALAPPDATA%\Programs\ConfigLens`, and it offers optional desktop and Start Menu shortcuts without requesting administrator privileges.

Uninstall removes application files from the chosen install folder. It does not remove `%LOCALAPPDATA%\ConfigLens`, which contains user history, plugin state, and installed community plugins. Review and back up that data separately if you want to remove it manually.

An installer is a release artifact only after the `.iss` file has been compiled and the resulting installer has passed install, launch, and uninstall tests. ConfigLens does not claim code-signing or Microsoft certification.

## Build from source

Use the project virtual environment and the Windows x64 build script:

```powershell
Set-Location E:\Projects\ConfigLens
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test,build]"
.\scripts\build_portable.ps1
.\scripts\make_release_archive.ps1
```

The portable builder requires a 64-bit Python 3.14 or later virtual environment and PyInstaller 6.15 or later. It does not install packages or modify system Python.
