from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from configlens.database.history import HistoryStore
from configlens.plugins.manager import PluginManager
from configlens.plugins.service import PluginService
from configlens.ui import main_window as main_window_module
from configlens.ui.main_window import MainWindow

PROJECT_ROOT = Path(__file__).resolve().parents[1]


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


def test_json_tools_format_invalid_json_shows_chinese_warning(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text("{broken", encoding="utf-8")
    window._open_path(document)

    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text, *args: shown.append((title, text)))
    window._run_json_tool("format")

    assert shown and shown[0][0] == "JSON 无效"
    assert "Traceback" not in shown[0][1]
    assert "JSON 语法错误" in shown[0][1]
    assert "Expecting" not in shown[0][1]
    assert window.editor.toPlainText() == "{broken"


def test_converter_invalid_source_shows_chinese_warning_without_worker_error(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text("{broken", encoding="utf-8")
    window._open_path(document)

    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text, *args: shown.append((title, text)))
    window._convert_config()

    assert shown and shown[0][0] == "无法转换"
    assert "Plugin operation failed" not in shown[0][1]


def test_disabled_plugin_error_is_localized(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    manager = PluginManager(
        tmp_path / "plugins",
        state_path=tmp_path / "plugin_state.json",
        official_dir=PROJECT_ROOT / "official_plugins",
    )
    window.plugins = manager
    window.plugin_service = PluginService(manager, log_dir=tmp_path / "plugin_logs")
    manager.set_enabled("json-tools", False)
    document = tmp_path / "settings.json"
    document.write_text('{"ok": true}\n', encoding="utf-8")
    window._open_path(document)

    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text, *args: shown.append((title, text)))
    window._run_json_tool("validate")

    assert shown and shown[0][0] == "插件操作失败"
    assert "停用" in shown[0][1]
    assert "Enable this plugin" not in shown[0][1]


def test_frozen_window_browses_program_folder_not_internal_bundle(qtbot, monkeypatch, tmp_path) -> None:
    portable = tmp_path / "ConfigLens-Portable"
    portable.mkdir()
    bundle = portable / "_internal"
    (bundle / "official_plugins").mkdir(parents=True)
    fake_exe = portable / "ConfigLens.exe"
    fake_exe.write_bytes(b"")
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.setattr(MainWindow, "_safe_data_dir", staticmethod(lambda: data_dir))
    monkeypatch.setattr(main_window_module, "HistoryStore", lambda: HistoryStore(tmp_path / "history.sqlite3"))

    window = MainWindow()
    monkeypatch.setattr(window, "_confirm_discard_changes", lambda: True)
    qtbot.addWidget(window)

    assert window.project_root == portable.resolve()
    assert window.folder_label.text() == str(portable.resolve())
    assert window.plugins.official_dir == (bundle / "official_plugins").resolve()


def test_open_and_save_status_messages_are_not_overwritten_by_syntax_timer(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text('{"ok": true}\n', encoding="utf-8")

    window._open_path(document)
    QTest.qWait(350)
    assert "已打开本地文件" in window.statusBar().currentMessage()

    window.editor.setPlainText('{"ok": false}\n')
    assert window.save_file() is True
    QTest.qWait(350)
    assert "已保存并记录本地版本" in window.statusBar().currentMessage()