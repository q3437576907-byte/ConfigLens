"""Safe readers and validators for common configuration formats."""

from __future__ import annotations

import json
import re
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


_JSON_ERROR_REASONS = {
    "Expecting value": "缺少有效的值",
    "Expecting property name enclosed in double quotes": "对象的属性名必须使用双引号",
    "Expecting ',' delimiter": "缺少逗号分隔符",
    "Expecting ':' delimiter": "缺少冒号分隔符",
    "Extra data": "JSON 结束后存在多余内容",
    "Unterminated string starting at": "字符串没有正确结束",
    "Invalid control character at": "字符串中包含无效的控制字符",
    "Invalid \\escape": "字符串中包含无效的转义字符",
}


def describe_syntax_error(exc: BaseException, format_name: str) -> str:
    """Return a concise, localized syntax-error description without a traceback."""
    normalized = format_name.lower()
    if normalized == "json":
        if isinstance(exc, json.JSONDecodeError):
            reason = _JSON_ERROR_REASONS.get(exc.msg, "语法格式不正确")
            return f"JSON 语法错误：第 {exc.lineno} 行、第 {exc.colno} 列附近{reason}。"
        return "JSON 语法错误：包含标准 JSON 不支持的写法，请检查后重试。"
    if normalized == "yaml":
        mark = getattr(exc, "problem_mark", None)
        if mark is not None:
            return f"YAML 语法错误：第 {mark.line + 1} 行、第 {mark.column + 1} 列附近格式不正确，请检查缩进、冒号和列表。"
        return "YAML 语法错误：请检查缩进、冒号、引号和列表格式。"
    if normalized == "toml":
        match = re.search(r"line (\d+), column (\d+)", str(exc))
        if match:
            return f"TOML 语法错误：第 {match.group(1)} 行、第 {match.group(2)} 列附近格式不正确。"
        return "TOML 语法错误：请检查键值对、引号和表头格式。"
    return "配置语法格式不正确，请检查后重试。"


def format_json(text: str) -> str:
    """Return valid JSON with two-space indentation and a final newline."""
    return json.dumps(json.loads(text, parse_constant=_reject_json_constant), ensure_ascii=False, indent=2) + "\n"


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"'{value}' is not valid standard JSON")
