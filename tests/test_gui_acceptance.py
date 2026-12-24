from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox

from configlens.database.history import HistoryStore
from configlens.ui import main_window as main_window_module
from configlens.ui.main_window import MainWindow


def make_window(qtbot, monkeypatch, tmp_path) -> MainWindow:
    monkeypatch.setattr(main_window_module, "HistoryStore", lambda: HistoryStore(tmp_path / "history.sqlite3"))
    window = MainWindow()
    monkeypatch.setattr(window, "_confirm_discard_changes", lambda: True)
    qtbot.addWidget(window)
    return window


def test_failed_save_as_keeps_original_path_and_label(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    original = tmp_path / "original.json"
    original.write_text('{"ok": true}\n', encoding="utf-8")
    target = tmp_path / "target.json"
    window._open_path(original)
    window.editor.setPlainText("{broken")

    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda parent, title, text, *args: shown.append((title, text)))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(target), ""))

    window.save_as()

    assert shown and shown[0][0] == "语法检查失败"
    assert window.current_path == original.resolve()
    assert window.document_label.text() == str(original.resolve())
    assert not target.exists()


def test_failed_first_save_keeps_document_unbound(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    target = tmp_path / "new.json"
    window.editor.setPlainText("{broken")

    monkeypatch.setattr(QMessageBox, "critical", lambda *args: None)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(target), ""))

    assert window.save_file() is False
    assert window.current_path is None
    assert window.document_label.text() == "尚未打开文件"
    assert not target.exists()


def test_save_as_rejects_unsupported_extension_without_switching_path(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    original = tmp_path / "original.json"
    original.write_text('{"ok": true}\n', encoding="utf-8")
    target = tmp_path / "notes.txt"
    window._open_path(original)
    window.editor.setPlainText('{"ok": false}\n')

    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda parent, title, text, *args: shown.append((title, text)))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(target), ""))

    window.save_as()

    assert shown and shown[0][0] == "不支持的格式"
    assert window.current_path == original.resolve()
    assert not target.exists()


def test_corrupt_history_database_shows_error_dialog_instead_of_crashing(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text('{"ok": true}\n', encoding="utf-8")
    window._open_path(document)
    database = window.history.database_path
    database.write_bytes(b"not a sqlite database")

    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda parent, title, text, *args: shown.append((title, text)))

    window.show_history()

    assert shown and shown[0][0] == "无法读取版本历史"
    assert "Traceback" not in shown[0][1]


def test_show_history_for_deleted_file_reports_no_backup(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text('{"ok": true}\n', encoding="utf-8")
    window._open_path(document)
    window.save_file()
    version = window.history.list_versions(document)[0]

    class FakeHistoryDialog:
        class DialogCode:
            Accepted = 1

        def __init__(self, *args, **kwargs) -> None:
            self.selected_version_id = version.id

        def exec(self) -> int:
            return self.DialogCode.Accepted

    monkeypatch.setattr(main_window_module, "HistoryDialog", FakeHistoryDialog)
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes)
    document.unlink()

    window.show_history()

    assert document.read_text(encoding="utf-8") == '{"ok": true}\n'
    assert "未创建备份" in window.statusBar().currentMessage()
    assert "backup-missing" not in window.statusBar().currentMessage()