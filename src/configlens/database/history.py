"""SQLite-backed, local-only document versions."""

from __future__ import annotations

import sqlite3
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from configlens.core.storage import atomic_write_text


@dataclass(frozen=True)
class Version:
    id: int
    file_path: str
    content: str
    saved_at: str
    source: str


def default_data_dir() -> Path:
    """Return the per-user Windows application data directory."""
    import os

    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "ConfigLens"


class HistoryStore:
    """Store saved text snapshots in a local SQLite database."""

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.database_path = Path(database_path) if database_path else default_data_dir() / "history.sqlite3"
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_path TEXT NOT NULL,
                    content TEXT NOT NULL,
                    saved_at TEXT NOT NULL,
                    source TEXT NOT NULL
                )"""
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_versions_file ON versions(file_path, id DESC)")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def record(self, file_path: str | Path, content: str, source: str = "save") -> int:
        """Record one version; contents remain on this device."""
        normalized = str(Path(file_path).resolve())
        saved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO versions(file_path, content, saved_at, source) VALUES (?, ?, ?, ?)",
                (normalized, content, saved_at, source),
            )
            return int(cursor.lastrowid)

    def list_versions(self, file_path: str | Path) -> list[Version]:
        normalized = str(Path(file_path).resolve())
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, file_path, content, saved_at, source FROM versions WHERE file_path=? ORDER BY id DESC",
                (normalized,),
            ).fetchall()
        return [Version(int(row["id"]), row["file_path"], row["content"], row["saved_at"], row["source"]) for row in rows]

    def get_version(self, version_id: int) -> Version:
        with self._connect() as connection:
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
