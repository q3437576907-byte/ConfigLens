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


def test_atomic_write_replaces_existing_text(tmp_path) -> None:
    target = tmp_path / "item.yaml"
    target.write_text("old: true\n", encoding="utf-8")
    atomic_write_text(target, "new: true\n")
    assert target.read_text(encoding="utf-8") == "new: true\n"
    assert not list(tmp_path.glob("*.tmp"))
