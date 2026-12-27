"""Bounded JSON-RPC client for a single short-lived plugin subprocess."""

from __future__ import annotations

import json
import logging
import logging.handlers
import os
import queue
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any

from configlens.plugins.api import API_VERSION, JSON_RPC_VERSION, MAX_MESSAGE_BYTES
from configlens.plugins.rpc import ALLOWED_METHODS, METHOD_SHUTDOWN

LOG_MAX_BYTES = 512 * 1024
LOG_BACKUP_COUNT = 3


class PluginRPCError(RuntimeError):
    """Safe, user-displayable plugin communication error."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class PluginRPCSession:
    """One plugin process and its newline-delimited JSON-RPC channel."""

    def __init__(
        self,
        plugin_root: str | Path,
        entry: str,
        plugin_id: str,
        granted_permissions: list[str] | tuple[str, ...],
        *,
        timeout: float = 5.0,
        max_message_bytes: int = MAX_MESSAGE_BYTES,
        log_dir: str | Path | None = None,
        python_executable: str | None = None,
    ) -> None:
        self.plugin_root = Path(plugin_root).resolve()
        self.entry = entry
        self.plugin_id = plugin_id
        self.granted_permissions = tuple(granted_permissions)
        self.timeout = timeout
        self.max_message_bytes = max_message_bytes
        self.log_dir = Path(log_dir) if log_dir else self.plugin_root.parent.parent / "data" / "plugin_logs"
        self.python_executable = python_executable or sys.executable
        self._process: subprocess.Popen[bytes] | None = None
        self._responses: queue.Queue[bytes | Exception | None] = queue.Queue()
        self._stderr_thread: threading.Thread | None = None
        self._reader_thread: threading.Thread | None = None
        self._closed = False
        self._request_lock = threading.Lock()
        self._logger = self._make_logger()

    def _make_logger(self) -> logging.Logger:
        logger = logging.getLogger(f"configlens.plugin.{self.plugin_id}.{uuid.uuid4().hex}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            handler = logging.handlers.RotatingFileHandler(
                self.log_dir / f"{self.plugin_id}.log",
                maxBytes=LOG_MAX_BYTES,
                backupCount=LOG_BACKUP_COUNT,
                encoding="utf-8",
            )
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            logger.addHandler(handler)
        except OSError:
            logger.addHandler(logging.NullHandler())
        return logger

    @staticmethod
    def _child_environment() -> dict[str, str]:
        """Pass only Windows runtime paths; omit proxy and credential variables."""
        environment: dict[str, str] = {}
        for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
            value = os.environ.get(key)
            if value:
                environment[key] = value
        system_root = environment.get("SYSTEMROOT", r"C:\Windows")
        environment["PATH"] = os.pathsep.join((str(Path(sys.executable).parent), str(Path(system_root) / "System32")))
        return environment

    def _command(self) -> list[str]:
        if getattr(sys, "frozen", False):
            worker = Path(sys.executable).with_name("ConfigLensPluginWorker.exe")
            if not worker.is_file():
                raise PluginRPCError("worker_missing", "The bundled ConfigLens plugin worker is missing.")
            return [str(worker), "--plugin-root", str(self.plugin_root)]
        entry_path = (self.plugin_root / self.entry).resolve()
        try:
            entry_path.relative_to(self.plugin_root)
        except ValueError as exc:
            raise PluginRPCError("invalid_entry", "Plugin entry escapes its folder.") from exc
        if not entry_path.is_file():
            raise PluginRPCError("invalid_entry", "Plugin entry file is missing.")
        runner = Path(__file__).with_name("runner.py")
        return [self.python_executable, "-I", str(runner), "--plugin-root", str(self.plugin_root)]

    def start(self) -> None:
        if self._process is not None:
            return
        if not self.plugin_root.is_dir():
            raise PluginRPCError("plugin_missing", "Plugin folder is missing.")
        command = self._command()
        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=self.plugin_root,
                env=self._child_environment(),
                shell=False,
                bufsize=-1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            self._log("start_failed")
            raise PluginRPCError("start_failed", f"Plugin process could not start ({type(exc).__name__}).") from exc
        self._reader_thread = threading.Thread(target=self._read_stdout, name=f"plugin-rpc-{self.plugin_id}", daemon=True)
        self._stderr_thread = threading.Thread(target=self._drain_stderr, name=f"plugin-stderr-{self.plugin_id}", daemon=True)
        self._reader_thread.start()
        self._stderr_thread.start()
        self._log("process_started")

    def _read_stdout(self) -> None:
        assert self._process is not None and self._process.stdout is not None
        try:
            while True:
                line = self._process.stdout.readline(self.max_message_bytes + 1)
                if not line:
                    self._responses.put(None)
                    return
                if len(line) > self.max_message_bytes:
                    self._responses.put(PluginRPCError("response_too_large", "Plugin response exceeds the size limit."))
                    return
                self._responses.put(line)
        except Exception:
            self._responses.put(PluginRPCError("response_read_failed", "Could not read plugin response."))

    def _drain_stderr(self) -> None:
        """Drain plugin logs to avoid blocking; do not persist raw text or secrets."""
        assert self._process is not None and self._process.stderr is not None
        try:
            while self._process.stderr.read(4096):
                pass
        except OSError:
            return

    def _log(self, event: str) -> None:
        # Per-plugin logs contain only fixed events, never arguments or file text.
        self._logger.info("%s", event)

    def call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        if method not in ALLOWED_METHODS:
            raise PluginRPCError("unauthorized_method", "The requested plugin method is not authorized.")
        if self._closed:
            raise PluginRPCError("closed", "Plugin session is closed.")
        self.start()
        arguments = params or {}
        if not isinstance(arguments, dict):
            raise PluginRPCError("invalid_params", "RPC params must be a JSON object.")
        request_id = uuid.uuid4().hex
        request = {"jsonrpc": JSON_RPC_VERSION, "id": request_id, "method": method, "params": arguments}
        try:
            payload = json.dumps(request, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"
        except (TypeError, ValueError) as exc:
            raise PluginRPCError("invalid_params", "RPC params must contain JSON values only.") from exc
        if len(payload) > self.max_message_bytes:
            raise PluginRPCError("request_too_large", "RPC request exceeds the size limit.")
        assert self._process is not None and self._process.stdin is not None
        with self._request_lock:
            if self._process.poll() is not None:
                raise PluginRPCError("plugin_crashed", "Plugin process exited before handling the request.")
            try:
                self._process.stdin.write(payload)
                self._process.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                self._log("request_pipe_broken")
                raise PluginRPCError("plugin_crashed", "Plugin process stopped unexpectedly.") from exc
            self._log("request_sent")
            try:
                raw = self._responses.get(timeout=self.timeout)
            except queue.Empty as exc:
                self._log("request_timed_out")
                self._terminate()
                raise PluginRPCError("timeout", "Plugin request timed out.") from exc
        if raw is None:
            self._log("plugin_exited")
            try:
                code = self._process.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                self._terminate()
                code = self._process.poll()
            raise PluginRPCError("plugin_crashed", f"Plugin process exited unexpectedly (code {code}).")
        if isinstance(raw, Exception):
            self._log("invalid_response")
            self._terminate()
            raise raw
        try:
            response = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._log("invalid_response")
            self._terminate()
            raise PluginRPCError("invalid_response", "Plugin sent an invalid JSON-RPC response.") from exc
        if not isinstance(response, dict) or response.get("jsonrpc") != JSON_RPC_VERSION or response.get("id") != request_id:
            self._log("mismatched_response")
            self._terminate()
            raise PluginRPCError("invalid_response", "Plugin response id or protocol version did not match.")
        if "error" in response:
            error = response["error"]
            if not isinstance(error, dict) or not isinstance(error.get("message"), str):
                raise PluginRPCError("invalid_response", "Plugin returned a malformed error response.")
            raise PluginRPCError(f"remote_{error.get('code', 'unknown')}", error["message"])
        if "result" not in response:
            raise PluginRPCError("invalid_response", "Plugin response has no result.")
        self._log("response_received")
        return response["result"]

    def initialize(self) -> dict[str, Any]:
        result = self.call("plugin.initialize", {"api_version": API_VERSION, "granted_permissions": list(self.granted_permissions)})
        if not isinstance(result, dict):
            raise PluginRPCError("invalid_response", "Plugin initialization result is invalid.")
        return result

    def close(self) -> None:
        if self._closed:
            return
        process = self._process
        if process is not None and process.poll() is None:
            try:
                self.call(METHOD_SHUTDOWN, {})
            except PluginRPCError:
                pass
            if process.stdin:
                try:
                    process.stdin.close()
                except OSError:
                    pass
            try:
                process.wait(timeout=min(self.timeout, 1.0))
            except subprocess.TimeoutExpired:
                self._terminate()
        self._closed = True
        for handler in list(self._logger.handlers):
            handler.close()
            self._logger.removeHandler(handler)

    def _terminate(self) -> None:
        if self._process is None or self._process.poll() is not None:
            return
        self._process.terminate()
        try:
            self._process.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait(timeout=0.5)

    def __enter__(self) -> "PluginRPCSession":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback_obj: Any) -> None:
        self.close()
