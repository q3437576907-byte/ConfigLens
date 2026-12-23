from __future__ import annotations

import runpy
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_plugin(name: str):
    return runpy.run_path(str(PROJECT_ROOT / "official_plugins" / name / "plugin.py"))


def test_json_tools_format_minify_validate() -> None:
    plugin = load_plugin("json-tools")
    formatted = plugin["format_json"]('{"count":2}')
    assert formatted == '{\n  "count": 2\n}\n'
    assert plugin["minify_json"](formatted) == '{"count":2}'
    assert plugin["validate_json"](formatted) == (True, None)
    assert plugin["validate_json"]("{")[0] is False


def test_secret_scanner_results_are_redacted() -> None:
    plugin = load_plugin("secret-scanner")
    secret = "a-very-fake-secret-value"
    findings = plugin["scan_text"](f"password={secret}\nordinary=true\n")
    assert len(findings) == 1
    assert findings[0].line == 1
    assert findings[0].value == "<redacted>"
    assert secret not in repr(findings)


def test_config_converter_warns_or_rejects_lossy_values() -> None:
    plugin = load_plugin("config-converter")
    result = plugin["convert_text"]('{"app":{"enabled":true}}', "json", "toml")
    assert result.text == "[app]\nenabled = true\n"
    with pytest.raises(plugin["ConversionError"], match="no null value"):
        plugin["convert_text"]('{"value":null}', "json", "toml")
