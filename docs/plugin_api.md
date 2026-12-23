# Plugin package and API notes (API version 1)

Plugins are folders under `plugins/`. A package contains a UTF-8 `manifest.json` and the entry file it declares:

```json
{
  "id": "json-tools",
  "name": "JSON Tools",
  "version": "1.0.0",
  "author": "ConfigLens Team",
  "api_version": "1",
  "entry": "plugin.py",
  "description": "JSON formatting and validation",
  "permissions": ["config.read", "config.validate"]
}
```

The plugin id uses lowercase letters, digits, dots, underscores, and hyphens. Versions use `major.minor.patch`; `api_version` must match the host's `1`. The declared entry must be a relative file within the plugin folder and export `create_plugin(manifest)`.

## Worker protocol

When a user runs an enabled feature, ConfigLens starts a worker for that operation. Requests and responses are UTF-8 JSON-RPC 2.0 objects, one per line on stdin/stdout. The protocol is limited to 1 MiB per message and uses string request ids.

Allowed methods are `plugin.initialize`, `plugin.info`, `plugin.register`, `plugin.execute`, and `plugin.shutdown`. Feature registration returns an id, display name, description, permission name, and a small object-parameter schema. Execution passes only the JSON arguments for that feature. Unknown methods, ungranted feature permissions, invalid parameters, malformed responses, oversized messages, timeouts, and worker exits are errors.

`PluginContext` contains the granted ConfigLens permission names only. It has no reference to the main window, database, SQLite connection, history store, or application internals. Permissions are enforced for host calls and again by the worker before feature execution.

## Security limits

Local ZIP and directory installation validates metadata and paths without importing code or installing dependencies. Bundled official plugins are enabled by default; community plugins are disabled by default. Every plugin currently reports as unsigned because cryptographic signature verification is not implemented. The management UI displays that status and the permission/risk warning before enabling a community plugin.

The worker is a normal subprocess under the same Windows user account. It is **not** an OS sandbox: it may read user files, access the network, or spawn child processes. Process separation helps contain crashes and keeps protocol output separate from stderr, but it does not enforce filesystem or network isolation. Per-plugin log files store only fixed host lifecycle events; raw stderr and document text are not written to those logs.

The worker protocol is a compatibility and permission boundary, not a claim of safe execution for untrusted code. OS-level isolation, signing, and dependency packaging for third-party plugins remain future work.
