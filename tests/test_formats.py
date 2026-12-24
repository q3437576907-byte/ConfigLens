from __future__ import annotations

import json

import pytest

from configlens.core.formats import describe_syntax_error, format_json, parse_config, validate_config


def test_json_parse_and_validation() -> None:
    assert parse_config('{"name":"ConfigLens","enabled":true}', "json") == {"name": "ConfigLens", "enabled": True}
    validate_config('{"valid":true}', "json")
    with pytest.raises(json.JSONDecodeError):
        validate_config('{"valid":}', "json")


def test_yaml_parse() -> None:
    assert parse_config("name: ConfigLens\nenabled: true\n", "yaml") == {"name": "ConfigLens", "enabled": True}


def test_toml_parse() -> None:
    assert parse_config('name = "ConfigLens"\n[app]\nenabled = true\n', "toml") == {
        "name": "ConfigLens",
        "app": {"enabled": True},
    }


def test_json_format_is_indented_and_valid() -> None:
    formatted = format_json('{"items":[1,2],"ok":true}')
    assert formatted == '{\n  "items": [\n    1,\n    2\n  ],\n  "ok": true\n}\n'
    assert json.loads(formatted) == {"items": [1, 2], "ok": True}


def test_standard_json_rejects_nan() -> None:
    with pytest.raises(ValueError):
        validate_config('{"value":NaN}', "json")


@pytest.mark.parametrize(
    ("format_name", "text", "prefix"),
    [
        ("json", '{"valid":}', "JSON 语法错误"),
        ("yaml", "a: [1,", "YAML 语法错误"),
        ("toml", "a = ", "TOML 语法错误"),
    ],
)
def test_syntax_errors_are_described_in_chinese_without_traceback(format_name: str, text: str, prefix: str) -> None:
    with pytest.raises(Exception) as error:
        validate_config(text, format_name)
    message = describe_syntax_error(error.value, format_name)
    assert message.startswith(prefix)
    assert "Traceback" not in message
    assert "Expecting" not in message and "line " not in message
