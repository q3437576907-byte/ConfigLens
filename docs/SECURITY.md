# Security notes

## Plugin process boundary

Enabled plugins run in a separate process using bounded JSON-RPC over stdin/stdout. Requests are limited to 1 MiB, have a timeout and request ID, and are checked against an allowlist and the plugin's declared/granted permissions. Plugin stdout is redirected to the worker's stderr so ordinary `print()` calls do not corrupt the protocol. Host-side plugin logs record fixed lifecycle events only; worker stderr is drained and is not copied into host logs.

**A separate process is not a security sandbox.** The worker runs as the current Windows user. It can access files and network resources available to that user and may start other processes. ConfigLens does not provide OS-level isolation, resource quotas, signature verification, or a trusted publisher allowlist. Application-level permission checks do not reduce the worker's Windows account privileges.

Community plugins are unsigned and disabled by default. Enable only plugins whose source you trust. Installation validates manifests and archive paths, but it does not prove that plugin code is safe. Installing a plugin does not execute an install script or automatically install dependencies.

## Configuration and secrets

ConfigLens is local-first and does not upload configuration data. The Secret Scanner returns line numbers, rule names, and a fixed `<redacted>` marker; it does not return matched values. ConfigLens host logs do not store configuration text or plugin request parameters. The local SQLite history intentionally stores saved configuration snapshots and should be protected like the original files.

History, plugin state, installed community plugins, and host plugin logs live under `%LOCALAPPDATA%\ConfigLens`. The portable folder and per-user installer are separate from that data directory. Uninstall does not delete user data.

## Reporting

Do not include configuration contents, passwords, tokens, or API keys in an issue report. Include the ConfigLens version, Windows version, and a sanitized reproduction where possible. No dedicated security contact has been configured for this pre-release project.
