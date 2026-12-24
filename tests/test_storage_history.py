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
