"""Plugin discovery and safe installation without executing plugin code."""

from __future__ import annotations

import json
import re
import shutil
import stat
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

from configlens import PLUGIN_API_VERSION
from configlens.core.storage import atomic_write_text

PLUGIN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
MAX_PLUGIN_BYTES = 64 * 1024 * 1024
MAX_FILE_BYTES = 16 * 1024 * 1024
ZIP_READ_CHUNK_BYTES = 64 * 1024


class PluginError(ValueError):
    """Raised when a plugin package or metadata state is invalid."""


@dataclass(frozen=True)
class PluginInfo:
    id: str
    name: str
    version: str
    author: str
    api_version: str
    entry: str
    description: str
    permissions: tuple[str, ...]
    path: Path
    enabled: bool
    granted_permissions: tuple[str, ...]
    source: str
    signed: bool = False

    @property
    def risk_text(self) -> str:
        source_label = "官方内置" if self.source == "official" else "社区/手动安装"
        return f"来源：{source_label}；数字签名：未签名。运行时为同用户普通子进程，未提供 OS 级隔离。"


def validate_manifest(directory: str | Path) -> dict[str, Any]:
    """Read and validate a plugin manifest and the entry file it declares."""
    root = Path(directory).resolve()
    manifest_path = root / "manifest.json"
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PluginError(f"Cannot read manifest.json ({type(exc).__name__}).") from exc
    if not isinstance(raw, dict):
        raise PluginError("manifest.json must contain a JSON object")
    required_strings = ("id", "name", "version", "author", "api_version", "entry", "description")
    for field in required_strings:
        if not isinstance(raw.get(field), str) or not raw[field].strip():
            raise PluginError(f"Manifest field '{field}' must be a non-empty string")
    plugin_id = raw["id"]
    if not PLUGIN_ID_RE.fullmatch(plugin_id) or ".." in plugin_id:
        raise PluginError("Plugin id must use lowercase letters, digits, dot, underscore, or hyphen")
    if not VERSION_RE.fullmatch(raw["version"]):
        raise PluginError("Plugin version must use semantic versioning (for example 1.0.0)")
    if raw["api_version"] != PLUGIN_API_VERSION:
        raise PluginError(f"Unsupported plugin API version: {raw['api_version']}")
    entry = PurePosixPath(raw["entry"].replace("\\", "/"))
    if entry.is_absolute() or ".." in entry.parts or not entry.parts:
        raise PluginError("Plugin entry must be a relative path inside the plugin folder")
    entry_path = (root / Path(*entry.parts)).resolve()
    try:
        entry_path.relative_to(root)
    except ValueError as exc:
        raise PluginError("Plugin entry escapes its plugin folder") from exc
    if not entry_path.is_file():
        raise PluginError("The declared plugin entry file does not exist")
    permissions = raw.get("permissions", [])
    if not isinstance(permissions, list) or any(not isinstance(value, str) or not value for value in permissions):
        raise PluginError("Manifest permissions must be a list of non-empty strings")
    if len(set(permissions)) != len(permissions):
        raise PluginError("Manifest permissions must be unique")
    return raw


class PluginManager:
    """Manage bundled plugins and files installed below a single plugin folder."""

    def __init__(
        self,
        plugin_dir: str | Path,
        state_path: str | Path | None = None,
        official_dir: str | Path | None = None,
    ) -> None:
        self.plugin_dir = Path(plugin_dir).resolve()
        self.plugin_dir.mkdir(parents=True, exist_ok=True)
        self.official_dir = Path(official_dir) if official_dir else self.plugin_dir.parent / "official_plugins"
        self.official_dir = self.official_dir.resolve()
        self.state_path = Path(state_path) if state_path else self.plugin_dir.parent / "data" / "plugin_state.json"
        self.state_path.parent.mkdir(parents=True, exist_ok=True)

    def _state(self) -> dict[str, dict[str, Any]]:
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise PluginError(f"Cannot read plugin state ({type(exc).__name__}).") from exc
        if not isinstance(raw, dict):
            raise PluginError("Plugin state must be a JSON object")
        values = raw.get("plugins", raw)
        if not isinstance(values, dict):
            raise PluginError("Plugin state 'plugins' field must be an object")
        state: dict[str, dict[str, Any]] = {}
        for plugin_id, item in values.items():
            if plugin_id == "schema_version":
                continue
            if isinstance(item, bool):  # Read the v0.1 boolean-only state format.
                state[plugin_id] = {"enabled": item, "granted_permissions": []}
                continue
            if not isinstance(item, dict) or not isinstance(item.get("enabled"), bool):
                raise PluginError("Plugin state entries must contain an enabled boolean")
            grants = item.get("granted_permissions", [])
            if not isinstance(grants, list) or any(not isinstance(permission, str) for permission in grants):
                raise PluginError("Granted permissions must be a list of strings")
            state[plugin_id] = {"enabled": item["enabled"], "granted_permissions": grants}
        return state

    def _save_state(self, state: dict[str, dict[str, Any]]) -> None:
        document = {"schema_version": 1, "plugins": state}
        atomic_write_text(self.state_path, json.dumps(document, ensure_ascii=False, indent=2) + "\n")

    def _plugin_folders(self) -> Iterable[tuple[Path, str]]:
        if self.official_dir.is_dir():
            for child in sorted(self.official_dir.iterdir(), key=lambda path: path.name.casefold()):
                if child.is_dir() and not child.is_symlink() and (child / "manifest.json").is_file():
                    yield child, "official"
        for child in sorted(self.plugin_dir.iterdir(), key=lambda path: path.name.casefold()):
            if child.is_dir() and not child.is_symlink() and (child / "manifest.json").is_file():
                yield child, "community"

    def list_plugins(self) -> list[PluginInfo]:
        state = self._state()
        plugins: list[PluginInfo] = []
        seen: set[str] = set()
        for folder, source in self._plugin_folders():
            raw = validate_manifest(folder)
            plugin_id = raw["id"]
            if source == "community" and folder.name != plugin_id:
                raise PluginError(f"Plugin folder '{folder.name}' does not match id '{plugin_id}'")
            if plugin_id in seen:
                raise PluginError(f"Duplicate plugin id '{plugin_id}' was found")
            seen.add(plugin_id)
            declared = tuple(raw.get("permissions", []))
            saved = state.get(plugin_id)
            enabled = bool(saved["enabled"]) if saved is not None else source == "official"
            grants = tuple(saved["granted_permissions"]) if saved is not None else declared if source == "official" else ()
            if not set(grants).issubset(declared):
                grants = tuple(permission for permission in grants if permission in declared)
            plugins.append(
                PluginInfo(
                    id=plugin_id,
                    name=raw["name"],
                    version=raw["version"],
                    author=raw["author"],
                    api_version=raw["api_version"],
                    entry=raw["entry"],
                    description=raw["description"],
                    permissions=declared,
                    path=folder,
                    enabled=enabled,
                    granted_permissions=grants,
                    source=source,
                    signed=False,
                )
            )
        return plugins

    def get_plugin(self, plugin_id: str) -> PluginInfo:
        for plugin in self.list_plugins():
            if plugin.id == plugin_id:
                return plugin
        raise PluginError(f"Plugin '{plugin_id}' is not installed")

    def _safe_target(self, plugin_id: str) -> Path:
        if not PLUGIN_ID_RE.fullmatch(plugin_id) or ".." in plugin_id:
            raise PluginError("Invalid plugin id")
        target = (self.plugin_dir / plugin_id).resolve()
        try:
            target.relative_to(self.plugin_dir)
        except ValueError as exc:
            raise PluginError("Plugin destination is outside the plugin directory") from exc
        return target

    def _ensure_id_available(self, plugin_id: str) -> None:
        if any(info.id == plugin_id for info in self.list_plugins()):
            raise PluginError(f"Plugin '{plugin_id}' is already installed")

    @staticmethod
    def _copy_tree_without_links(source: Path, destination: Path) -> None:
        for item in source.rglob("*"):
            if item.is_symlink():
                raise PluginError("Plugin directories may not contain symbolic links")
        shutil.copytree(source, destination, symlinks=True)

    def install_directory(self, source_directory: str | Path) -> PluginInfo:
        """Copy a manually prepared plugin directory without executing it."""
        source = Path(source_directory).resolve()
        if not source.is_dir():
            raise PluginError("Plugin source directory does not exist")
        raw = validate_manifest(source)
        target = self._safe_target(raw["id"])
        self._ensure_id_available(raw["id"])
        if target.exists():
            raise PluginError(f"Plugin '{raw['id']}' is already installed")
        with tempfile.TemporaryDirectory(prefix=".configlens-install-", dir=self.plugin_dir) as temp_name:
            staged = Path(temp_name) / raw["id"]
            self._copy_tree_without_links(source, staged)
            if validate_manifest(staged)["id"] != raw["id"]:
                raise PluginError("Plugin manifest changed while it was copied")
            staged.rename(target)
        return self.get_plugin(raw["id"])

    def install_zip(self, archive_path: str | Path) -> PluginInfo:
        """Safely extract and install a ZIP without running contained files."""
        archive_file = Path(archive_path)
        if archive_file.stat().st_size > MAX_PLUGIN_BYTES:
            raise PluginError("Plugin ZIP exceeds the 64 MiB package limit")
        with tempfile.TemporaryDirectory(prefix=".configlens-zip-", dir=self.plugin_dir) as temp_name:
            stage_root = Path(temp_name).resolve()
            extracted = stage_root / "contents"
            extracted.mkdir()
            total = 0
            seen_paths: set[str] = set()
            try:
                with zipfile.ZipFile(archive_file) as archive:
                    for member in archive.infolist():
                        raw_name = member.filename.replace("\\", "/")
                        posix = PurePosixPath(raw_name)
                        if posix.is_absolute() or not posix.parts or ".." in posix.parts or ":" in posix.parts[0]:
                            raise PluginError("Unsafe ZIP path: archive contains a traversal or malformed entry")
                        normalized_name = "/".join(posix.parts).casefold()
                        if normalized_name in seen_paths:
                            raise PluginError("ZIP contains duplicate paths")
                        seen_paths.add(normalized_name)
                        if stat.S_ISLNK(member.external_attr >> 16):
                            raise PluginError("Plugin ZIP may not contain symbolic links")
                        if member.file_size > MAX_FILE_BYTES:
                            raise PluginError("ZIP member exceeds the 16 MiB file limit")
                        total += member.file_size
                        if total > MAX_PLUGIN_BYTES:
                            raise PluginError("Expanded plugin exceeds the 64 MiB package limit")
                        destination = (extracted / Path(*posix.parts)).resolve()
                        try:
                            destination.relative_to(extracted.resolve())
                        except ValueError as exc:
                            raise PluginError("Unsafe ZIP path: archive contains a traversal or malformed entry") from exc
                        if member.is_dir():
                            destination.mkdir(parents=True, exist_ok=True)
                        else:
                            destination.parent.mkdir(parents=True, exist_ok=True)
                            # Stream in chunks and count real bytes so a forged file_size header cannot bypass the limit.
                            written = 0
                            with archive.open(member) as source_stream, destination.open("wb") as destination_stream:
                                while True:
                                    chunk = source_stream.read(ZIP_READ_CHUNK_BYTES)
                                    if not chunk:
                                        break
                                    written += len(chunk)
                                    if written > MAX_FILE_BYTES:
                                        raise PluginError("ZIP member expands beyond the file limit")
                                    destination_stream.write(chunk)
                            if written != member.file_size:
                                raise PluginError("ZIP member size does not match its header")
            except zipfile.BadZipFile as exc:
                raise PluginError("The selected file is not a valid ZIP archive") from exc
            if (extracted / "manifest.json").is_file():
                source = extracted
            else:
                candidates = [folder for folder in extracted.iterdir() if folder.is_dir() and (folder / "manifest.json").is_file()]
                if len(candidates) != 1:
                    raise PluginError("ZIP must contain one plugin manifest at its root")
                source = candidates[0]
            raw = validate_manifest(source)
            target = self._safe_target(raw["id"])
            self._ensure_id_available(raw["id"])
            if target.exists():
                raise PluginError(f"Plugin '{raw['id']}' is already installed")
            staged = stage_root / f"install-{raw['id']}"
            self._copy_tree_without_links(source, staged)
            validate_manifest(staged)
            staged.rename(target)
        return self.get_plugin(raw["id"])

    def set_enabled(
        self,
        plugin_id: str,
        enabled: bool,
        granted_permissions: Iterable[str] | None = None,
    ) -> None:
        """Update enablement and explicit grants; this alone does not execute code."""
        info = self.get_plugin(plugin_id)
        state = self._state()
        previous = state.get(plugin_id, {"enabled": info.enabled, "granted_permissions": list(info.granted_permissions)})
        if granted_permissions is None:
            grants = list(previous["granted_permissions"])
        else:
            grants = sorted(set(granted_permissions))
        if not set(grants).issubset(info.permissions):
            raise PluginError("Granted permissions must be listed in the plugin manifest")
        state[plugin_id] = {"enabled": bool(enabled), "granted_permissions": grants}
        self._save_state(state)

    def uninstall(self, plugin_id: str) -> None:
        """Remove an installed community plugin folder below the plugin root."""
        target = self._safe_target(plugin_id)
        info = self.get_plugin(plugin_id)
        if info.source == "official":
            raise PluginError("Bundled official plugins cannot be uninstalled")
        if not target.is_dir() or target.is_symlink():
            raise PluginError(f"Plugin '{plugin_id}' is not installed")
        shutil.rmtree(target)
        state = self._state()
        state.pop(plugin_id, None)
        self._save_state(state)
