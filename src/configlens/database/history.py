"""SQLite-backed, local-only document versions."""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from configlens.core.storage import atomic_write_text

APP_DIR_NAME = "ConfigLens"
SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_path TEXT NOT NULL,
        content TEXT NOT NULL,
        saved_at TEXT NOT NULL,
        source TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_versions_file ON versions(file_path, id DESC)",
)


class HistoryUnavailableError(RuntimeError):
    """Raised when no writable local data directory can be prepared."""


@dataclass(frozen=True)
class Version:
    id: int
    file_path: str
    content: str
    saved_at: str
    source: str


def default_data_dir() -> Path:
    """Return the per-user Windows application data directory (the folder may not exist yet)."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / APP_DIR_NAME


def portable_data_dir() -> Path:
    """Return the fallback data directory used when the per-user profile is not writable."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "ConfigLens-data"
    return Path.home() / ".configlens"


def data_dir_candidates() -> list[Path]:
    """Return candidate data directories in priority order: profile, portable, temp."""
    candidates = (
        default_data_dir(),
        portable_data_dir(),
        Path(tempfile.gettempdir()) / APP_DIR_NAME,
    )
    result: list[Path] = []
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            resolved = candidate
        if resolved not in result:
            result.append(resolved)
    return result


def _ensure_writable_dir(path: Path) -> None:
    """Create the directory if needed and prove that files can be written into it."""
    path.mkdir(parents=True, exist_ok=True)
    probe = path / f".configlens-write-test-{os.getpid()}.tmp"
    with open(probe, "w", encoding="utf-8") as handle:
        handle.write("ok")
    try:
        probe.unlink()
    except OSError:
        pass


def resolve_data_dir() -> Path:
    """Return the first writable data directory; raise HistoryUnavailableError when none works."""
    errors: list[str] = []
    for candidate in data_dir_candidates():
        try:
            _ensure_writable_dir(candidate)
            return candidate
        except OSError as exc:
            errors.append(f"{candidate}：{exc}")
    detail = "\n".join(errors)
    raise HistoryUnavailableError(
        "无法准备本地数据目录。请确认当前用户对以下位置的写入权限，"
        f"或以普通用户身份重新运行：\n{detail}"
    )


class HistoryStore:
    """Store saved text snapshots in a local SQLite database."""

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.fallback_reason: str | None = None
        if database_path is not None:
            self.database_path = Path(database_path)
            self._prepare_database()
            return
        errors: list[str] = []
        for candidate in data_dir_candidates():
            database = candidate / "history.sqlite3"
            try:
                _ensure_writable_dir(candidate)
                self.database_path = database
                self._prepare_database()
                return
            except (OSError, sqlite3.Error) as exc:
                errors.append(f"{candidate}：{exc}")
        detail = "\n".join(errors)
        raise HistoryUnavailableError(
            "本地历史记录不可用：没有可写入的数据目录。\n"
            "文件仍可正常打开和保存，但不会记录版本历史。\n\n"
            f"{detail}"
        )

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _prepare_database(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as connection:
            for statement in SCHEMA_STATEMENTS:
                connection.execute(statement)
            row = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='versions'"
            ).fetchone()
            if row is None:
                raise sqlite3.OperationalError("history table could not be created")

    def _ensure_ready(self) -> None:
        """Re-create the schema if the database file was replaced or emptied at runtime."""
        try:
            with self._transaction() as connection:
                row = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='versions'"
                ).fetchone()
        except sqlite3.DatabaseError:
            row = None
        if row is None:
            self._prepare_database()

    def record(self, file_path: str | Path, content: str, source: str = "save") -> int:
        """Record one version; contents remain on this device."""
        self._ensure_ready()
        normalized = str(Path(file_path).resolve())
        saved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._transaction() as connection:
            cursor = connection.execute(
                "INSERT INTO versions(file_path, content, saved_at, source) VALUES (?, ?, ?, ?)",
                (normalized, content, saved_at, source),
            )
            return int(cursor.lastrowid)

    def list_versions(self, file_path: str | Path) -> list[Version]:
        self._ensure_ready()
        normalized = str(Path(file_path).resolve())
        with self._transaction() as connection:
            rows = connection.execute(
                "SELECT id, file_path, content, saved_at, source FROM versions WHERE file_path=? ORDER BY id DESC",
                (normalized,),
            ).fetchall()
        return [Version(int(row["id"]), row["file_path"], row["content"], row["saved_at"], row["source"]) for row in rows]

    def get_version(self, version_id: int) -> Version:
        self._ensure_ready()
        with self._transaction() as connection:
            row = connection.execute(
                "SELECT id, file_path, content, saved_at, source FROM versions WHERE id=?", (version_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Version {version_id} was not found")
        return Version(int(row["id"]), row["file_path"], row["content"], row["saved_at"], row["source"])

    def restore(self, version_id: int) -> Path:
        """Back up current file bytes, atomically restore a snapshot, and record the result."""
        version = self.get_version(version_id)
        target = Path(version.file_path)
        if target.exists():
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            backup = target.with_name(f"{target.name}.configlens-backup-{timestamp}")
            shutil.copy2(target, backup)
        else:
            backup = target.with_name(f"{target.name}.configlens-backup-missing")
        atomic_write_text(target, version.content)
        self.record(target, version.content, source=f"restore:{version.id}")
        return backup