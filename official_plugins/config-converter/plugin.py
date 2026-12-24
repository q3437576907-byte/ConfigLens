"""Basic JSON, YAML, and TOML conversion with explicit loss handling."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

import yaml

from configlens.plugins.api import PluginContext, PluginFeature


class ConversionError(ValueError):
    """Raised when conversion cannot preserve the source data safely."""


@dataclass(frozen=True)
class ConversionResult:
    text: str
    warnings: tuple[str, ...] = ()


def convert_text(text: str, source_format: str, target_format: str) -> ConversionResult:
    source = source_format.lower()
    target = target_format.lower()
    if source not in {"json", "yaml", "toml"} or target not in {"json", "yaml", "toml"}:
        raise ConversionError("Supported formats are JSON, YAML, and TOML")
    if source == target:
        if target == "json":
            value = json.loads(text, parse_constant=_reject_constant)
            return ConversionResult(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        if target == "yaml":
            value = yaml.safe_load(text)
            return ConversionResult(yaml.safe_dump(value, allow_unicode=True, sort_keys=False))
        value = _load_toml(text)
        return ConversionResult(_dump_toml(value))

    value = _load(text, source)
    warnings: list[str] = []
    if target == "json":
        value = _json_compatible(value, warnings)
        result = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    elif target == "yaml":
        value = _yaml_compatible(value, warnings)
        result = yaml.safe_dump(value, allow_unicode=True, sort_keys=False)
    else:
        result = _dump_toml(value)
    return ConversionResult(result, tuple(warnings))


def _load(text: str, format_name: str) -> Any:
    if format_name == "json":
        return json.loads(text, parse_constant=_reject_constant)
    if format_name == "yaml":
        return yaml.safe_load(text)
    return _load_toml(text)


def _load_toml(text: str) -> dict[str, Any]:
    import tomllib

    return tomllib.loads(text)


def _reject_constant(value: str) -> None:
    raise ConversionError(f"'{value}' is not valid standard JSON")


def _json_compatible(value: Any, warnings: list[str]) -> Any:
    if isinstance(value, (datetime, date, time)):
        warnings.append("Date/time values were converted to strings for JSON.")
        return value.isoformat()
    if value is None or isinstance(value, (str, int, float, bool)):
        if isinstance(value, float) and not math.isfinite(value):
            raise ConversionError("JSON cannot represent NaN or infinity values.")
        return value
    if isinstance(value, list):
        return [_json_compatible(item, warnings) for item in value]
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise ConversionError("JSON object keys must be strings; conversion stopped to avoid data loss.")
        return {key: _json_compatible(item, warnings) for key, item in value.items()}
    raise ConversionError(f"Unsupported value for JSON conversion: {type(value).__name__}")


def _yaml_compatible(value: Any, warnings: list[str]) -> Any:
    if isinstance(value, (datetime, date, time, str, int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        return [_yaml_compatible(item, warnings) for item in value]
    if isinstance(value, dict):
        if any(not isinstance(key, (str, int, float, bool, date, datetime, time)) for key in value):
            raise ConversionError("YAML mapping contains an unsupported key type.")
        return {key: _yaml_compatible(item, warnings) for key, item in value.items()}
    raise ConversionError(f"Unsupported value for YAML conversion: {type(value).__name__}")


def _dump_toml(value: Any) -> str:
    if not isinstance(value, dict):
        raise ConversionError("TOML requires a top-level table; this data cannot be represented losslessly.")
    if any(not isinstance(key, str) for key in value):
        raise ConversionError("TOML table keys must be strings; conversion stopped to avoid data loss.")
    lines: list[str] = []
    _emit_table(value, (), lines, include_header=False)
    return "\n".join(lines).rstrip() + ("\n" if lines else "")


def _emit_table(table: dict[str, Any], path: tuple[str, ...], lines: list[str], include_header: bool) -> None:
    if include_header:
        if lines and lines[-1] != "":
            lines.append("")
        lines.append("[" + ".".join(_toml_key(part) for part in path) + "]")
    for key, item in table.items():
        if not isinstance(key, str):
            raise ConversionError("TOML table keys must be strings; conversion stopped to avoid data loss.")
        if isinstance(item, dict) or _is_array_of_tables(item):
            continue
        lines.append(f"{_toml_key(key)} = {_toml_value(item)}")
    for key, item in table.items():
        child_path = (*path, key)
        if isinstance(item, dict):
            _emit_table(item, child_path, lines, include_header=True)
        elif _is_array_of_tables(item):
            for row in item:
                if not isinstance(row, dict):
                    raise ConversionError("A TOML array of tables must contain only objects.")
                if lines and lines[-1] != "":
                    lines.append("")
                lines.append("[[" + ".".join(_toml_key(part) for part in child_path) + "]]")
                _emit_table(row, child_path, lines, include_header=False)


def _is_array_of_tables(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(item, dict) for item in value)


def _toml_key(value: str) -> str:
    if value and all(char.isalnum() or char in "_-" for char in value):
        return value
    return json.dumps(value, ensure_ascii=False)


def _toml_value(value: Any) -> str:
    if value is None:
        raise ConversionError("TOML has no null value; conversion stopped to avoid data loss.")
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return "nan"
        if math.isinf(value):
            return "-inf" if value < 0 else "inf"
        return repr(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, list):
        if any(isinstance(item, dict) for item in value):
            raise ConversionError("Nested objects in TOML arrays must be arrays of tables.")
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    raise ConversionError(f"Unsupported value for TOML conversion: {type(value).__name__}")


class ConfigConverterPlugin:
    """Convert text within the worker; the host owns every file write."""

    def __init__(self, manifest: Any) -> None:
        self._manifest = dict(manifest)

    def initialize(self, context: PluginContext) -> None:
        self._context = context

    def info(self) -> Any:
        return dict(self._manifest)

    def register_features(self) -> list[PluginFeature]:
        return [
            PluginFeature(
                "convert",
                "Convert configuration",
                "Convert JSON, YAML, or TOML and report representational warnings.",
                "config.read",
                {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "source_format": {"type": "string"},
                        "target_format": {"type": "string"},
                    },
                    "required": ["text", "source_format", "target_format"],
                    "additionalProperties": False,
                },
            )
        ]

    def execute(self, feature_id: str, arguments: Any, context: PluginContext) -> dict[str, Any]:
        context.require("config.read")
        if feature_id != "convert":
            raise ValueError("Unknown Config Converter feature")
        try:
            result = convert_text(arguments["text"], arguments["source_format"], arguments["target_format"])
        except (ValueError, yaml.YAMLError) as exc:
            return {"error": str(exc) or type(exc).__name__}
        return {"text": result.text, "warnings": list(result.warnings)}


def create_plugin(manifest: Any) -> ConfigConverterPlugin:
    """Worker factory called by the trusted runner in the child process."""
    return ConfigConverterPlugin(manifest)
