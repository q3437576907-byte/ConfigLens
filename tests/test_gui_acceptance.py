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