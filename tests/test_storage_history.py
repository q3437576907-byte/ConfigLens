from __future__ import annotations

from configlens.core.storage import atomic_write_text
from configlens.database.history import HistoryStore


def test_atomic_save_and_history_restore_make_backup(tmp_path) -> None:
    document = tmp_path / "settings.json"
    database = tmp_path / "history.sqlite3"
    store = HistoryStore(database)

    atomic_write_text(document, '{"version": 1}\n')
    first_id = store.record(document, document.read_text(encoding="utf-8"))
    atomic_write_text(document, '{"version": 2}\n')
    store.record(document, document.read_text(encoding="utf-8"))
    assert len(store.list_versions(document)) == 2

    backup = store.restore(first_id)
    assert document.read_text(encoding="utf-8") == '{"version": 1}\n'
    assert backup.is_file()
    assert backup.read_text(encoding="utf-8") == '{"version": 2}\n'
    assert store.list_versions(document)[0].source == f"restore:{first_id}"


def test_restore_recreates_missing_file_without_claiming_backup(tmp_path) -> None:
    document = tmp_path / "settings.json"
    database = tmp_path / "history.sqlite3"
    store = HistoryStore(database)

    document.write_text('{"version": 1}\n', encoding="utf-8")
    version_id = store.record(document, document.read_text(encoding="utf-8"))
    document.unlink()

    backup = store.restore(version_id)

    assert backup is None
    assert document.read_text(encoding="utf-8") == '{"version": 1}\n'
    assert not list(tmp_path.glob("*backup-missing"))


def test_atomic_write_replaces_existing_text(tmp_path) -> None:
    target = tmp_path / "item.yaml"
    target.write_text("old: true\n", encoding="utf-8")
    atomic_write_text(target, "new: true\n")
    assert target.read_text(encoding="utf-8") == "new: true\n"
    assert not list(tmp_path.glob("*.tmp"))


def test_atomic_write_preserves_crlf_and_bom_when_requested(tmp_path) -> None:
    from configlens.core.storage import detect_newline_style

    target = tmp_path / "item.yaml"
    atomic_write_text(target, "a: 1\nb: 2\n", encoding="utf-8", newline="\r\n")
    assert target.read_bytes() == b"a: 1\r\nb: 2\r\n"
    assert detect_newline_style(target.read_bytes().decode("utf-8")) == "\r\n"

    atomic_write_text(target, "a: 1\r\nb: 2\r\n", encoding="utf-8-sig", newline="\r\n")
    raw = target.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert raw == b"\xef\xbb\xbfa: 1\r\nb: 2\r\n"


def test_atomic_write_retries_transient_replace_denied(tmp_path, monkeypatch) -> None:
    import os
    import configlens.core.storage as storage

    target = tmp_path / "item.yaml"
    target.write_text("old: true\n", encoding="utf-8")
    real_replace = os.replace
    attempts = {"count": 0}

    def flaky_replace(source, destination):
        attempts["count"] += 1
        if attempts["count"] <= 2:
            raise PermissionError(13, "Access is denied", str(destination))
        real_replace(source, destination)

    monkeypatch.setattr(storage.os, "replace", flaky_replace)
    monkeypatch.setattr(storage.time, "sleep", lambda seconds: None)
    atomic_write_text(target, "new: true\n")

    assert attempts["count"] == 3
    assert target.read_text(encoding="utf-8") == "new: true\n"
    assert not list(tmp_path.glob("*.tmp"))


def test_restore_keeps_existing_crlf_style(tmp_path) -> None:
    document = tmp_path / "settings.json"
    database = tmp_path / "history.sqlite3"
    store = HistoryStore(database)
    document.write_text('{"version": 1}\n', encoding="utf-8")
    first_id = store.record(document, document.read_text(encoding="utf-8"))
    document.write_bytes(b'{\r\n  "version": 2\r\n}\r\n')

    store.restore(first_id)

    assert document.read_bytes() == b'{"version": 1}\r\n'


def test_restore_keeps_existing_utf8_bom(tmp_path) -> None:
    document = tmp_path / "settings.json"
    database = tmp_path / "history.sqlite3"
    store = HistoryStore(database)
    document.write_bytes(b'\xef\xbb\xbf{"version": 1}\r\n')
    first_id = store.record(document, document.read_text(encoding="utf-8-sig"))
    document.write_bytes(b'\xef\xbb\xbf{"version": 2}\r\n')

    store.restore(first_id)

    assert document.read_bytes() == b'\xef\xbb\xbf{"version": 1}\r\n'


def test_history_store_falls_back_when_profile_dir_is_not_writable(tmp_path, monkeypatch) -> None:
    from configlens.database import history as history_module

    blocked = tmp_path / "blocked-file"
    blocked.write_text("not a directory", encoding="utf-8")
    fallback = tmp_path / "fallback-data"
    monkeypatch.setattr(history_module, "data_dir_candidates", lambda: [blocked, fallback])

    store = history_module.HistoryStore()

    assert store.database_path == fallback.resolve() / "history.sqlite3"
    assert store.database_path.is_file()


def test_history_store_raises_readable_error_when_no_dir_is_usable(tmp_path, monkeypatch) -> None:
    import pytest

    from configlens.database import history as history_module

    blocked = tmp_path / "blocked-file"
    blocked.write_text("not a directory", encoding="utf-8")
    monkeypatch.setattr(history_module, "data_dir_candidates", lambda: [blocked])

    with pytest.raises(history_module.HistoryUnavailableError) as error:
        history_module.HistoryStore()
    assert "本地历史记录不可用" in str(error.value)
    assert str(blocked) in str(error.value)


def test_history_store_recovers_when_table_was_dropped(tmp_path) -> None:
    import sqlite3

    database = tmp_path / "history.sqlite3"
    document = tmp_path / "settings.json"
    document.write_text("{}", encoding="utf-8")
    store = HistoryStore(database)

    with sqlite3.connect(database) as connection:
        connection.execute("DROP TABLE versions")
    connection.close()

    version_id = store.record(document, "{}")
    assert [version.id for version in store.list_versions(document)] == [version_id]


def test_corrupt_database_on_startup_is_backed_up_and_rebuilt(tmp_path) -> None:
    database = tmp_path / "history.sqlite3"
    database.write_bytes(b"not a sqlite database")
    document = tmp_path / "settings.json"
    document.write_text("{}", encoding="utf-8")

    store = HistoryStore(database)

    backups = list(tmp_path.glob("history.sqlite3.corrupt-*"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"not a sqlite database"
    assert store.corrupt_backup_path == backups[0]
    version_id = store.record(document, '{"recovered": true}')
    assert [version.id for version in store.list_versions(document)] == [version_id]


def test_corrupt_database_at_runtime_is_backed_up_and_rebuilt(tmp_path) -> None:
    database = tmp_path / "history.sqlite3"
    document = tmp_path / "settings.json"
    document.write_text("{}", encoding="utf-8")
    store = HistoryStore(database)
    store.record(document, '{"version": 1}')

    database.write_bytes(b"not a sqlite database")

    assert store.list_versions(document) == []
    backups = list(tmp_path.glob("history.sqlite3.corrupt-*"))
    assert len(backups) == 1
    assert store.corrupt_backup_path == backups[0]
    version_id = store.record(document, '{"version": 2}')
    assert [version.id for version in store.list_versions(document)] == [version_id]


def test_fallback_skips_only_unusable_dirs_not_corrupt_database(tmp_path, monkeypatch) -> None:
    from configlens.database import history as history_module

    profile = tmp_path / "profile"
    profile.mkdir()
    (profile / "history.sqlite3").write_bytes(b"garbage bytes")
    fallback = tmp_path / "fallback"
    monkeypatch.setattr(history_module, "data_dir_candidates", lambda: [profile, fallback])

    store = history_module.HistoryStore()

    # A corrupt database in the preferred directory is rebuilt in place, not skipped.
    assert store.database_path == (profile / "history.sqlite3").resolve()
    assert list(profile.glob("history.sqlite3.corrupt-*"))
    assert not (fallback / "history.sqlite3").exists()
