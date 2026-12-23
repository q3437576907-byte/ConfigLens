"""JSON-RPC 2.0 stdio server used inside the plugin worker process."""

from __future__ import annotations

import json
import sys
import traceback
from contextlib import redirect_stdout
from collections.abc import Mapping, Sequence
from typing import Any, BinaryIO

from configlens.plugins.api import (
    API_VERSION,
    JSON_RPC_VERSION,
    MAX_MESSAGE_BYTES,
    ConfigLensPlugin,
    PluginContext,
    PluginFeature,
    validate_feature_arguments,
)

METHOD_INITIALIZE = "plugin.initialize"
METHOD_INFO = "plugin.info"
METHOD_REGISTER = "plugin.register"
METHOD_EXECUTE = "plugin.execute"
METHOD_SHUTDOWN = "plugin.shutdown"
ALLOWED_METHODS = frozenset({METHOD_INITIALIZE, METHOD_INFO, METHOD_REGISTER, METHOD_EXECUTE, METHOD_SHUTDOWN})


class RPCFault(Exception):
    """Internal JSON-RPC fault with a stable wire code."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class PluginRPCServer:
    """Serve one plugin over newline-delimited JSON-RPC on stdio."""

    def __init__(self, plugin: ConfigLensPlugin, manifest: Mapping[str, Any], max_message_bytes: int = MAX_MESSAGE_BYTES) -> None:
        self.plugin = plugin
        self.manifest = dict(manifest)
        self.max_message_bytes = max_message_bytes
        self.context: PluginContext | None = None
        self.features: dict[str, PluginFeature] = {}
        self.shutdown_requested = False
        self._manifest_permissions = frozenset(self.manifest.get("permissions", []))

    def _error(self, request_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": JSON_RPC_VERSION, "id": request_id, "error": {"code": code, "message": message}}

    def handle_request(self, request: Any) -> dict[str, Any]:
        if not isinstance(request, dict):
            return self._error(None, -32600, "Request must be a JSON object")
        request_id = request.get("id")
        if request.get("jsonrpc") != JSON_RPC_VERSION or not isinstance(request_id, (str, int)) or isinstance(request_id, bool):
            return self._error(request_id, -32600, "Invalid JSON-RPC request")
        method = request.get("method")
        params = request.get("params", {})
        if not isinstance(method, str) or not isinstance(params, dict):
            return self._error(request_id, -32602, "Method and params are invalid")
        if method not in ALLOWED_METHODS:
            return self._error(request_id, -32601, "Method is not authorized")
        try:
            result = self._dispatch(method, params)
            return {"jsonrpc": JSON_RPC_VERSION, "id": request_id, "result": result}
        except RPCFault as exc:
            return self._error(request_id, exc.code, exc.message)
        except Exception as exc:
            # Never return plugin exception text because it may contain config data.
            traceback.print_exc(file=sys.stderr)
            return self._error(request_id, -32000, f"Plugin operation failed ({type(exc).__name__})")

    def _dispatch(self, method: str, params: dict[str, Any]) -> Any:
        if method == METHOD_INITIALIZE:
            if self.context is not None:
                raise RPCFault(-32600, "Plugin is already initialized")
            if params.get("api_version") != API_VERSION:
                raise RPCFault(-32001, "Host plugin API version is incompatible")
            permissions = params.get("granted_permissions", [])
            if not isinstance(permissions, list) or any(not isinstance(item, str) for item in permissions):
                raise RPCFault(-32602, "Granted permissions must be a list of strings")
            if not set(permissions).issubset(self._manifest_permissions):
                raise RPCFault(-32003, "Host requested a permission absent from the manifest")
            context = PluginContext(frozenset(permissions))
            with redirect_stdout(sys.stderr):
                self.plugin.initialize(context)
            self.context = context
            return {"api_version": API_VERSION, "initialized": True}
        if method == METHOD_INFO:
            self._require_initialized()
            with redirect_stdout(sys.stderr):
                metadata = self.plugin.info()
            if not isinstance(metadata, Mapping) or metadata.get("id") != self.manifest.get("id"):
                raise RPCFault(-32002, "Plugin info must be an object matching its manifest id")
            return dict(metadata)
        if method == METHOD_REGISTER:
            self._require_initialized()
            with redirect_stdout(sys.stderr):
                declared = self.plugin.register_features()
            if not isinstance(declared, Sequence) or isinstance(declared, (str, bytes)):
                raise RPCFault(-32002, "Plugin feature registration must return a list")
            features: dict[str, PluginFeature] = {}
            for feature in declared:
                if not isinstance(feature, PluginFeature):
                    raise RPCFault(-32002, "Plugin registered an invalid feature")
                if not feature.id or feature.id in features:
                    raise RPCFault(-32002, "Plugin feature ids must be unique and non-empty")
                if feature.permission not in self._manifest_permissions:
                    raise RPCFault(-32003, "Feature requests a permission absent from the manifest")
                features[feature.id] = feature
            self.features = features
            return [feature.to_json() for feature in features.values()]
        if method == METHOD_EXECUTE:
            context = self._require_initialized()
            if not self.features:
                raise RPCFault(-32600, "Plugin features have not been registered")
            feature_id = params.get("feature_id")
            if not isinstance(feature_id, str) or feature_id not in self.features:
                raise RPCFault(-32602, "Unknown feature id")
            feature = self.features[feature_id]
            if not context.allows(feature.permission):
                raise RPCFault(-32003, "Feature permission was not granted")
            try:
                arguments = validate_feature_arguments(feature, params.get("arguments", {}))
            except ValueError as exc:
                raise RPCFault(-32602, str(exc)) from exc
            with redirect_stdout(sys.stderr):
                result = self.plugin.execute(feature_id, arguments, context)
            try:
                json.dumps(result, ensure_ascii=False, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise RPCFault(-32002, "Plugin result is not JSON serializable") from exc
            return result
        if method == METHOD_SHUTDOWN:
            self.shutdown_requested = True
            return {"shutdown": True}
        raise RPCFault(-32601, "Method is not authorized")

    def _require_initialized(self) -> PluginContext:
        if self.context is None:
            raise RPCFault(-32001, "Plugin has not been initialized")
        return self.context

    def process_line(self, line: bytes) -> bytes:
        if len(line) > self.max_message_bytes:
            response = self._error(None, -32600, "Request exceeds the message size limit")
        else:
            try:
                request = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                response = self._error(None, -32700, "Request is not valid UTF-8 JSON")
            else:
                response = self.handle_request(request)
        try:
            encoded = json.dumps(response, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"
        except (TypeError, ValueError):
            encoded = b'{"jsonrpc":"2.0","id":null,"error":{"code":-32603,"message":"Internal protocol error"}}\n'
        return encoded

    def run_stdio(self, stdin: BinaryIO | None = None, stdout: BinaryIO | None = None) -> int:
        source = stdin or sys.stdin.buffer
        destination = stdout or sys.stdout.buffer
        while True:
            line = source.readline(self.max_message_bytes + 1)
            if not line:
                break
            response = self.process_line(line)
            destination.write(response)
            destination.flush()
            if len(line) > self.max_message_bytes or self.shutdown_requested:
                break
        return 0
