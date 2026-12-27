from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from configlens.plugins.api import PluginContext, PluginFeature
from configlens.plugins.manager import PluginManager
from configlens.plugins.rpc import PluginRPCServer
from configlens.plugins.rpc_client import PluginRPCError, PluginRPCSession
from configlens.plugins.service import PluginService


def write_worker_plugin(root: Path, plugin_id: str = "rpc-test", extra_permissions: list[str] | None = None) -> Path:
    root.mkdir(parents=True)
    permissions = extra_permissions or ["config.read"]
    manifest = {
        "id": plugin_id,
        "name": "RPC Test",
        "version": "1.0.0",
        "author": "ConfigLens tests",
        "api_version": "1",
        "entry": "plugin.py",
        "description": "Temporary test worker",
        "permissions": permissions,
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (root / "plugin.py").write_text(
        '''from __future__ import annotations
print("plugin import noise is stderr only")
import os
import time
from typing import Any, Mapping
from configlens.plugins.api import PluginContext, PluginFeature

class Worker:
    def __init__(self, manifest):
        self.manifest = manifest
        self.context = None
    def initialize(self, context: PluginContext):
        print("plugin initialization noise is stderr only")
        self.context = context
    def info(self):
        return dict(self.manifest)
    def register_features(self):
        return [
            PluginFeature("echo", "Echo", "Return text.", "config.read", {"type":"object", "properties":{"text":{"type":"string"}}, "required":["text"], "additionalProperties":False}),
            PluginFeature("sleep", "Sleep", "Wait for a duration.", "config.read", {"type":"object", "properties":{"seconds":{"type":"number"}}, "required":["seconds"], "additionalProperties":False}),
            PluginFeature("crash", "Crash", "Exit the worker.", "config.read", {"type":"object", "properties":{}, "required":[], "additionalProperties":False}),
        ]
    def execute(self, feature_id: str, arguments: Mapping[str, Any], context: PluginContext):
        if feature_id == "echo":
            print("plugin execution noise is stderr only")
            return {"text": arguments["text"]}
        if feature_id == "sleep":
            time.sleep(arguments["seconds"])
            return {"done": True}
        if feature_id == "crash":
            os._exit(17)
        raise ValueError("unknown feature")

def create_plugin(manifest):
    return Worker(manifest)
''',
        encoding="utf-8",
    )
    return root


def worker_session(root: Path, tmp_path: Path, *, timeout: float = 2.0, grants: list[str] | None = None, max_bytes: int = 1024 * 1024):
    return PluginRPCSession(
        root,
        "plugin.py",
        root.name,
        grants if grants is not None else ["config.read"],
        timeout=timeout,
        max_message_bytes=max_bytes,
        log_dir=tmp_path / "plugin-logs",
    )


def handshake(session: PluginRPCSession) -> None:
    assert session.initialize()["initialized"] is True
    assert session.call("plugin.info", {})["id"]
    assert session.call("plugin.register", {})


def test_rpc_normal_call_and_separate_redacted_logs(tmp_path) -> None:
    root = write_worker_plugin(tmp_path / "rpc-test")
    with worker_session(root, tmp_path) as session:
        handshake(session)
        assert session.call("plugin.execute", {"feature_id": "echo", "arguments": {"text": "hello"}}) == {"text": "hello"}
    logs = (tmp_path / "plugin-logs" / "rpc-test.log").read_text(encoding="utf-8")
    assert "process_started" in logs
    assert "hello" not in logs


def test_plugin_log_rotates_and_keeps_backup_count(tmp_path, monkeypatch) -> None:
    from configlens.plugins import rpc_client

    monkeypatch.setattr(rpc_client, "LOG_MAX_BYTES", 256)
    monkeypatch.setattr(rpc_client, "LOG_BACKUP_COUNT", 2)
    root = write_worker_plugin(tmp_path / "rpc-test")
    session = worker_session(root, tmp_path)
    for index in range(80):
        session._log(f"event-{index:03d}-" + "x" * 30)
    for handler in session._logger.handlers:
        handler.close()
    log_dir = tmp_path / "plugin-logs"
    current = log_dir / "rpc-test.log"
    assert current.is_file()
    assert current.stat().st_size <= 256 + 128
    assert (log_dir / "rpc-test.log.1").is_file()
    assert (log_dir / "rpc-test.log.2").is_file()
    assert not (log_dir / "rpc-test.log.3").exists()


def test_unauthorized_rpc_method_is_rejected_by_server_and_client(tmp_path) -> None:
    root = write_worker_plugin(tmp_path / "rpc-test")
    server = PluginRPCServer(object(), json.loads((root / "manifest.json").read_text(encoding="utf-8")))
    response = server.handle_request({"jsonrpc": "2.0", "id": "request-1", "method": "os.exec", "params": {}})
    assert response["error"]["code"] == -32601
    session = worker_session(root, tmp_path)
    with pytest.raises(PluginRPCError) as error:
        session.call("os.exec", {})
    assert error.value.code == "unauthorized_method"
    session.close()


def test_rpc_timeout_terminates_the_worker(tmp_path) -> None:
    root = write_worker_plugin(tmp_path / "rpc-test")
    with worker_session(root, tmp_path, timeout=2.0) as session:
        handshake(session)
        with pytest.raises(PluginRPCError) as error:
            session.call("plugin.execute", {"feature_id": "sleep", "arguments": {"seconds": 5}})
        assert error.value.code == "timeout"
        assert session._process is not None and session._process.poll() is not None


def test_plugin_abnormal_exit_is_reported(tmp_path) -> None:
    root = write_worker_plugin(tmp_path / "rpc-test")
    with worker_session(root, tmp_path) as session:
        handshake(session)
        with pytest.raises(PluginRPCError) as error:
            session.call("plugin.execute", {"feature_id": "crash", "arguments": {}})
        assert error.value.code == "plugin_crashed"


def test_invalid_json_oversize_and_parameter_type_are_rejected(tmp_path) -> None:
    root = write_worker_plugin(tmp_path / "rpc-test")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    server = PluginRPCServer(object(), manifest, max_message_bytes=100)
    assert json.loads(server.process_line(b"{bad json\n"))["error"]["code"] == -32700
    assert json.loads(server.process_line(b" " * 101))["error"]["code"] == -32600

    with worker_session(root, tmp_path) as session:
        handshake(session)
        with pytest.raises(PluginRPCError) as error:
            session.call("plugin.execute", {"feature_id": "echo", "arguments": {"text": 42}})
        assert error.value.code == "remote_-32602"


def test_request_size_limit_is_enforced_before_write(tmp_path) -> None:
    root = write_worker_plugin(tmp_path / "rpc-test")
    session = worker_session(root, tmp_path, max_bytes=160)
    with session:
        session.initialize()
        with pytest.raises(PluginRPCError) as error:
            session.call("plugin.execute", {"feature_id": "echo", "arguments": {"text": "x" * 300}})
        assert error.value.code == "request_too_large"


def test_ungranted_feature_permission_is_denied(tmp_path) -> None:
    root = write_worker_plugin(tmp_path / "rpc-test")
    with worker_session(root, tmp_path, grants=[]) as session:
        handshake(session)
        with pytest.raises(PluginRPCError) as error:
            session.call("plugin.execute", {"feature_id": "echo", "arguments": {"text": "no"}})
        assert error.value.code == "remote_-32003"


def test_plugin_context_does_not_expose_database() -> None:
    context = PluginContext(frozenset({"config.read"}))
    assert context.allows("config.read")
    assert not hasattr(context, "database")
    with pytest.raises(PermissionError):
        context.require("config.write")


def test_service_rejects_disabled_community_plugin(tmp_path) -> None:
    root = write_worker_plugin(tmp_path / "plugins" / "rpc-test")
    manager = PluginManager(tmp_path / "plugins", tmp_path / "state.json", tmp_path / "official")
    service = PluginService(manager, tmp_path / "logs")
    assert manager.get_plugin("rpc-test").enabled is False
    with pytest.raises(PluginRPCError) as error:
        service.invoke("rpc-test", "echo", {"text": "not run"})
    assert error.value.code == "plugin_disabled"
