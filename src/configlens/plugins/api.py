"""Versioned plugin API data types shared by the host and worker process.

Plugin workers receive only JSON values and a permission list. They are never
given the application's database, SQL connections, or internal objects.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Sequence

API_VERSION = "1"
JSON_RPC_VERSION = "2.0"
MAX_MESSAGE_BYTES = 1024 * 1024


@dataclass(frozen=True)
class PluginFeature:
    """A single operation offered by a plugin."""

    id: str
    name: str
    description: str
    permission: str
    parameters: Mapping[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "permission": self.permission,
            "parameters": dict(self.parameters),
        }


@dataclass(frozen=True)
class PluginContext:
    """Limited worker context; no database or host object is exposed."""

    granted_permissions: frozenset[str]

    def allows(self, permission: str) -> bool:
        return permission in self.granted_permissions

    def require(self, permission: str) -> None:
        if not self.allows(permission):
            raise PermissionError(f"Permission not granted: {permission}")


class ConfigLensPlugin(Protocol):
    """Plugin object contract used only inside a worker subprocess."""

    def initialize(self, context: PluginContext) -> None: ...

    def info(self) -> Mapping[str, Any]: ...

    def register_features(self) -> Sequence[PluginFeature]: ...

    def execute(self, feature_id: str, arguments: Mapping[str, Any], context: PluginContext) -> Any: ...


def validate_feature_arguments(feature: PluginFeature, arguments: Any) -> dict[str, Any]:
    """Validate the small JSON Schema subset used by ConfigLens features."""
    if not isinstance(arguments, dict):
        raise ValueError("Feature arguments must be a JSON object")
    schema = feature.parameters
    if schema.get("type", "object") != "object":
        raise ValueError("Feature parameter schema must describe an object")
    properties = schema.get("properties", {})
    required = schema.get("required", [])
    if not isinstance(properties, dict) or not isinstance(required, list):
        raise ValueError("Feature parameter schema is invalid")
    missing = [key for key in required if isinstance(key, str) and key not in arguments]
    if missing:
        raise ValueError("Missing required argument(s): " + ", ".join(missing))
    if schema.get("additionalProperties", False) is False:
        unexpected = set(arguments) - set(properties)
        if unexpected:
            raise ValueError("Unexpected argument(s): " + ", ".join(sorted(str(key) for key in unexpected)))
    for key, value in arguments.items():
        definition = properties.get(key)
        if not isinstance(definition, dict):
            if key in properties:
                raise ValueError(f"Schema for '{key}' is invalid")
            continue
        expected = definition.get("type")
        matches = {
            "string": lambda item: isinstance(item, str),
            "object": lambda item: isinstance(item, dict),
            "array": lambda item: isinstance(item, list),
            "boolean": lambda item: isinstance(item, bool),
            "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
            "number": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
        }
        if expected in matches and not matches[expected](value):
            raise ValueError(f"Argument '{key}' must be {expected}")
    return dict(arguments)
