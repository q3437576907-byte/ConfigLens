"""Pure local JSON helpers for the ConfigLens official plugin bundle."""

from __future__ import annotations

import json
from typing import Any, Mapping

from configlens.plugins.api import PluginContext, PluginFeature


def format_json(text: str) -> str:
    """Pretty-print standard JSON using two spaces per level."""
    return json.dumps(json.loads(text, parse_constant=_reject_constant), ensure_ascii=False, indent=2) + "\n"


def minify_json(text: str) -> str:
    """Remove insignificant whitespace from standard JSON."""
    return json.dumps(json.loads(text, parse_constant=_reject_constant), ensure_ascii=False, separators=(",", ":"))


def validate_json(text: str) -> tuple[bool, str | None]:
    """Return validity and a parser message without raising to callers."""
    try:
        json.loads(text, parse_constant=_reject_constant)
    except (ValueError, json.JSONDecodeError) as exc:
        return False, str(exc)
    return True, None


def _reject_constant(value: str) -> None:
    raise ValueError(f"'{value}' is not valid standard JSON")


_TEXT_SCHEMA = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
    "additionalProperties": False,
}


class JsonToolsPlugin:
    """JSON operations exposed only through the worker's JSON-RPC protocol."""

    def __init__(self, manifest: Mapping[str, Any]) -> None:
        self._manifest = dict(manifest)
        self._context: PluginContext | None = None

    def initialize(self, context: PluginContext) -> None:
        self._context = context

    def info(self) -> Mapping[str, Any]:
        return dict(self._manifest)

    def register_features(self) -> list[PluginFeature]:
        return [
            PluginFeature("format", "Format JSON", "Pretty-print a JSON document.", "config.read", _TEXT_SCHEMA),
            PluginFeature("compact", "Compact JSON", "Remove insignificant JSON whitespace.", "config.read", _TEXT_SCHEMA),
            PluginFeature("validate", "Validate JSON", "Check JSON syntax and return a safe parser message.", "config.validate", _TEXT_SCHEMA),
        ]

    def execute(self, feature_id: str, arguments: Mapping[str, Any], context: PluginContext) -> dict[str, Any]:
        if feature_id == "format":
            context.require("config.read")
            return {"text": format_json(arguments["text"])}
        if feature_id == "compact":
            context.require("config.read")
            return {"text": minify_json(arguments["text"])}
        if feature_id == "validate":
            context.require("config.validate")
            valid, message = validate_json(arguments["text"])
            return {"valid": valid, "message": message}
        raise ValueError("Unknown JSON Tools feature")


def create_plugin(manifest: Mapping[str, Any]) -> JsonToolsPlugin:
    """Worker factory called by the trusted runner in the child process."""
    return JsonToolsPlugin(manifest)
