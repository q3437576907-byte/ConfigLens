from __future__ import annotations

import json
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


def test_corrupt_history_database_is_backed_up_and_rebuilt(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text('{"ok": true}\n', encoding="utf-8")
    window._open_path(document)
    database = window.history.database_path
    database.write_bytes(b"not a sqlite database")

    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda parent, title, text, *args: shown.append((title, text)))

    # Reading the damaged database quarantines it instead of crashing or silently overwriting it.
    assert window.history.list_versions(document) == []
    backups = list(database.parent.glob("history.sqlite3.corrupt-*"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"not a sqlite database"
    assert window.history.corrupt_backup_path == backups[0]
    assert not shown

    # The rebuilt database works again for new saves.
    assert window.save_file() is True
    assert len(window.history.list_versions(document)) == 1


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
    qtbot.waitUntil(lambda: window._plugin_thread is None, timeout=15000)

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


def test_frozen_window_keeps_plugin_data_beside_actual_history_database(qtbot, monkeypatch, tmp_path) -> None:
    portable = tmp_path / "ConfigLens-Portable"
    portable.mkdir()
    fake_exe = portable / "ConfigLens.exe"
    fake_exe.write_bytes(b"")
    # _safe_data_dir() points at a different folder than the directory HistoryStore actually opened.
    elsewhere = tmp_path / "other-data"
    elsewhere.mkdir()
    actual_history = tmp_path / "portable-data" / "history.sqlite3"

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(portable / "_internal"), raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.setattr(MainWindow, "_safe_data_dir", staticmethod(lambda: elsewhere))
    monkeypatch.setattr(main_window_module, "HistoryStore", lambda: HistoryStore(actual_history))

    window = MainWindow()
    monkeypatch.setattr(window, "_confirm_discard_changes", lambda: True)
    qtbot.addWidget(window)

    expected = actual_history.parent
    assert window.plugins.plugin_dir == (expected / "plugins").resolve()
    assert window.plugins.state_path == expected / "plugin_state.json"
    assert window.plugin_service.log_dir == expected / "plugin_logs"
    assert not (elsewhere / "plugins").exists()


def test_frozen_window_falls_back_to_safe_data_dir_when_history_unavailable(qtbot, monkeypatch, tmp_path) -> None:
    from configlens.database import history as history_module

    portable = tmp_path / "ConfigLens-Portable"
    portable.mkdir()
    fake_exe = portable / "ConfigLens.exe"
    fake_exe.write_bytes(b"")
    fallback = tmp_path / "fallback-data"
    fallback.mkdir()

    def broken_store() -> object:
        raise history_module.HistoryUnavailableError("模拟的历史库不可用")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(portable), raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.setattr(MainWindow, "_safe_data_dir", staticmethod(lambda: fallback))
    monkeypatch.setattr(main_window_module, "HistoryStore", broken_store)

    window = MainWindow()
    monkeypatch.setattr(window, "_confirm_discard_changes", lambda: True)
    qtbot.addWidget(window)

    assert window.history is None
    assert window.plugins.plugin_dir == (fallback / "plugins").resolve()
    assert window.plugin_service.log_dir == fallback / "plugin_logs"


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


def test_open_strips_utf8_bom_and_save_keeps_it(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "bom.json"
    document.write_bytes(b'\xef\xbb\xbf{"ok": true}\n')

    window._open_path(document)
    assert window.editor.toPlainText() == '{"ok": true}\n'

    window.editor.setPlainText('{"ok": false}\n')
    assert window.save_file() is True
    assert document.read_bytes() == b'\xef\xbb\xbf{"ok": false}\n'


def test_open_and_save_keep_crlf_line_endings(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "crlf.json"
    document.write_bytes(b'{\r\n  "ok": true\r\n}\r\n')

    window._open_path(document)
    assert window.editor.toPlainText() == '{\n  "ok": true\n}\n'

    window.editor.setPlainText('{\n  "ok": false\n}\n')
    assert window.save_file() is True
    assert document.read_bytes() == b'{\r\n  "ok": false\r\n}\r\n'


def test_non_utf8_file_shows_readable_error(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "gbk.yaml"
    document.write_bytes("名称: 测试\n".encode("gbk"))
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda parent, title, text, *args: shown.append((title, text)))

    window._open_path(document)

    assert shown and shown[0][0] == "无法打开文件"
    assert "UTF-8" in shown[0][1]
    assert window.current_path is None


def test_large_file_asks_before_opening(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "big.json"
    document.write_text('{"data": "' + "x" * 200 + '"}', encoding="utf-8")
    monkeypatch.setattr(main_window_module, "MAX_OPEN_FILE_BYTES", 32)
    asked: list[str] = []
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]

    def fake_question(parent, title, text, *args, **kwargs):
        asked.append(title)
        return answers.pop(0)

    monkeypatch.setattr(QMessageBox, "question", fake_question)

    window._open_path(document)
    assert asked == ["文件较大"]
    assert window.current_path is None

    window._open_path(document)
    assert window.current_path == document.resolve()


def test_external_modification_requires_confirmation_before_overwrite(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text('{"version": 1}\n', encoding="utf-8")
    window._open_path(document)

    document.write_text('{"version": 2, "changed": true}\n', encoding="utf-8")
    window._on_watched_path_changed(str(document))
    assert "其他程序修改" in window.statusBar().currentMessage()
    assert window._has_external_change()

    window.editor.setPlainText('{"version": 3}\n')
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: answers.pop(0))

    assert window.save_file() is False
    assert json.loads(document.read_text(encoding="utf-8")) == {"version": 2, "changed": True}

    assert window.save_file() is True
    assert json.loads(document.read_text(encoding="utf-8")) == {"version": 3}
    assert not window._has_external_change()


def test_file_dialogs_remember_last_directory(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    workdir = tmp_path / "configs"
    workdir.mkdir()
    document = workdir / "settings.json"
    document.write_text('{"ok": true}\n', encoding="utf-8")
    window._open_path(document)

    seen: list[str] = []

    def fake_open(parent, caption, directory, file_filter):
        seen.append(str(directory))
        return ("", "")

    monkeypatch.setattr(QFileDialog, "getOpenFileName", fake_open)
    window.open_file()
    assert seen and Path(seen[0]) == workdir.resolve()

    folders: list[str] = []

    def fake_dir(parent, caption, directory):
        folders.append(str(directory))
        return ""

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", fake_dir)
    window.choose_folder()
    assert folders and Path(folders[0]) == workdir.resolve()


def test_editor_has_line_numbers_and_syntax_highlighting(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text('{\n  "count": 1,\n  "enabled": true\n}\n', encoding="utf-8")

    window._open_path(document)

    assert window.editor.line_number_area_width() > 0
    window._highlighter.rehighlight()
    second_line = window.editor.document().findBlockByNumber(1)
    assert second_line.layout().formats()


def test_show_history_restore_keeps_bom_and_updates_editor(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "bom.json"
    document.write_bytes(b'\xef\xbb\xbf{"ok": true}\n')
    window._open_path(document)
    assert window.save_file() is True
    version = window.history.list_versions(document)[0]
    window.editor.setPlainText('{"ok": false}\n')
    assert window.save_file() is True

    class FakeHistoryDialog:
        class DialogCode:
            Accepted = 1

        def __init__(self, *args, **kwargs) -> None:
            self.selected_version_id = version.id

        def exec(self) -> int:
            return self.DialogCode.Accepted

    monkeypatch.setattr(main_window_module, "HistoryDialog", FakeHistoryDialog)
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes)

    window.show_history()

    assert document.read_bytes() == b'\xef\xbb\xbf{"ok": true}\n'
    assert window.editor.toPlainText() == '{"ok": true}\n'


def test_save_as_to_existing_file_keeps_its_bom_and_crlf(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    source = tmp_path / "source.json"
    source.write_text('{"ok": true}\n', encoding="utf-8")
    target = tmp_path / "target.json"
    target.write_bytes(b'\xef\xbb\xbf{\r\n  "old": true\r\n}\r\n')
    window._open_path(source)
    window.editor.setPlainText('{"ok": false}\n')
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(target), ""))

    window.save_as()

    assert target.read_bytes() == b'\xef\xbb\xbf{"ok": false}\r\n'


def test_external_deletion_warns_and_save_confirms_before_recreating(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text('{"version": 1}\n', encoding="utf-8")
    window._open_path(document)
    document.unlink()

    window._on_watched_path_changed(str(document))
    assert "删除或移动" in window.statusBar().currentMessage()
    assert window._has_external_change()

    window.editor.setPlainText('{"version": 2}\n')
    asked: list[str] = []
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: asked.append(args[1]) or QMessageBox.StandardButton.Yes,
    )
    assert window.save_file() is True
    assert asked
    assert document.read_text(encoding="utf-8") == '{"version": 2}\n'


def test_utf16_file_is_rejected_with_readable_error(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "utf16.json"
    document.write_bytes('{"ok": true}\n'.encode("utf-16"))
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda parent, title, text, *args: shown.append((title, text)))

    window._open_path(document)

    assert shown and shown[0][0] == "无法打开文件"
    assert "UTF-16" in shown[0][1]
    assert window.current_path is None