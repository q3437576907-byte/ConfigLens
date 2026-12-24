from __future__ import annotations

from pathlib import Path

from configlens.plugins.manager import PluginManager
from configlens.plugins.service import PluginService

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def make_service(tmp_path) -> PluginService:
    manager = PluginManager(
        tmp_path / "installed-plugins",
        state_path=tmp_path / "plugin_state.json",
        official_dir=PROJECT_ROOT / "official_plugins",
    )
    return PluginService(manager, tmp_path / "plugin-logs")


def test_json_tools_run_through_rpc(tmp_path) -> None:
    service = make_service(tmp_path)
    formatted = service.invoke("json-tools", "format", {"text": '{"value":1}'})
    compacted = service.invoke("json-tools", "compact", {"text": '{ "value" : 1 }'})
    valid = service.invoke("json-tools", "validate", {"text": '{"value":1}'})
    invalid = service.invoke("json-tools", "validate", {"text": "{"})
    assert formatted == {"text": '{\n  "value": 1\n}\n'}
    assert compacted == {"text": '{"value":1}'}
    assert valid["valid"] is True
    assert invalid["valid"] is False


def test_secret_scanner_rpc_never_returns_matched_value(tmp_path) -> None:
    service = make_service(tmp_path)
    secret = "a-fake-secret-token-that-must-not-escape"
    result = service.invoke("secret-scanner", "scan", {"text": f"api_key={secret}\n"})
    assert result["findings"][0]["value"] == "<redacted>"
    assert secret not in repr(result)
    log = (tmp_path / "plugin-logs" / "secret-scanner.log").read_text(encoding="utf-8")
    assert secret not in log


def test_config_converter_rpc_reports_loss_and_converts(tmp_path) -> None:
    service = make_service(tmp_path)
    result = service.invoke(
        "config-converter",
        "convert",
        {"text": '{"app":{"enabled":true}}', "source_format": "json", "target_format": "toml"},
    )
    lossy = service.invoke(
        "config-converter",
        "convert",
        {"text": '{"value":null}', "source_format": "json", "target_format": "toml"},
    )
    assert result["text"] == "[app]\nenabled = true\n"
    assert result["warnings"] == []
    assert "no null value" in lossy["error"]


def test_config_converter_rpc_returns_parse_errors_instead_of_worker_failure(tmp_path) -> None:
    service = make_service(tmp_path)
    for source_format, text in (("json", "{"), ("yaml", "a: ["), ("toml", "a = ")):
        result = service.invoke(
            "config-converter",
            "convert",
            {"text": text, "source_format": source_format, "target_format": "json"},
        )
        assert isinstance(result.get("error"), str) and result["error"]
        assert "Plugin operation failed" not in result["error"]
