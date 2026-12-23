"""Safe readers and validators for common configuration formats."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

import yaml

SUPPORTED_FORMATS = {".json": "json", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml"}


def format_for_path(path: str | Path) -> str:
    """Return the format name for a supported file path."""
    suffix = Path(path).suffix.lower()
    try:
        return SUPPORTED_FORMATS[suffix]
    except KeyError as exc:
        raise ValueError(f"Unsupported configuration extension: {suffix or '(none)'}") from exc


def parse_config(text: str, format_name: str) -> Any:
    """Parse configuration text without constructing arbitrary Python objects."""
    normalized = format_name.lower()
    if normalized == "json":
        return json.loads(text, parse_constant=_reject_json_constant)
    if normalized == "yaml":
        return yaml.safe_load(text)
    if normalized == "toml":
        return tomllib.loads(text)
    raise ValueError(f"Unsupported format: {format_name}")


def validate_config(text: str, format_name: str) -> None:
    """Raise the parser's clear error when text is invalid."""
    parse_config(text, format_name)


def format_json(text: str) -> str:
    """Return valid JSON with two-space indentation and a final newline."""
    return json.dumps(json.loads(text, parse_constant=_reject_json_constant), ensure_ascii=False, indent=2) + "\n"


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"'{value}' is not valid standard JSON")
