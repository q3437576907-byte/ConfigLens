"""Host-side plugin invocation with enablement and permission enforcement."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from configlens.plugins.manager import PluginError, PluginInfo, PluginManager
from configlens.plugins.rpc_client import PluginRPCError, PluginRPCSession


class PluginService:
    """Start one worker per user action and pass only explicit JSON values."""

    def __init__(self, manager: PluginManager, log_dir: str | Path | None = None) -> None:
        self.manager = manager
        self.log_dir = Path(log_dir) if log_dir else manager.plugin_dir.parent / "data" / "plugin_logs"

    def plugin(self, plugin_id: str) -> PluginInfo:
        try:
            return self.manager.get_plugin(plugin_id)
        except PluginError as exc:
            raise PluginRPCError("plugin_missing", "Plugin is not installed.") from exc

    def invoke(self, plugin_id: str, feature_id: str, arguments: dict[str, Any]) -> Any:
        info = self.plugin(plugin_id)
        if not info.enabled:
            raise PluginRPCError("plugin_disabled", "Enable this plugin before using it.")
        with PluginRPCSession(info.path, info.entry, info.id, info.granted_permissions, log_dir=self.log_dir) as session:
            session.initialize()
            metadata = session.call("plugin.info", {})
            if not isinstance(metadata, dict) or metadata.get("id") != info.id:
                raise PluginRPCError("invalid_plugin_info", "Plugin identity did not match its manifest.")
            features = session.call("plugin.register", {})
            if not isinstance(features, list):
                raise PluginRPCError("invalid_features", "Plugin feature registration response is invalid.")
            feature = next((item for item in features if isinstance(item, dict) and item.get("id") == feature_id), None)
            if feature is None:
                raise PluginRPCError("feature_missing", "Plugin did not register the requested feature.")
            permission = feature.get("permission")
            if not isinstance(permission, str) or permission not in info.granted_permissions:
                raise PluginRPCError("permission_denied", "The plugin permission required for this feature was not granted.")
            return session.call("plugin.execute", {"feature_id": feature_id, "arguments": arguments})
