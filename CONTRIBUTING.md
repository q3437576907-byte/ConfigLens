# Contributing

Thanks for helping improve ConfigLens.

- Keep the core usable offline and avoid adding telemetry or network calls.
- Keep user data on the local machine and never put configuration contents or secrets in logs.
- Add type hints and focused tests for changes to parsing, saving, history, or plugin management.
- Do not execute plugin code from installation or discovery paths.
- Run `python -m compileall -q src tests official_plugins` and `python -m pytest` before proposing changes.
- Keep runtime dependencies small. Prefer the Python standard library when it is sufficient.

Plugin authors should read `docs/plugin_api.md` before preparing a plugin manifest.
