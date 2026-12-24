from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox, QInputDialog, QMenu

from configlens.database.history import HistoryStore
from configlens.editor.dialogs import ConversionPreviewDialog, PluginManagerDialog
from configlens.ui import main_window as main_window_module
from configlens.ui.main_window import MainWindow


def make_window(qtbot, monkeypatch, tmp_path) -> MainWindow:
    monkeypatch.setattr(main_window_module, "HistoryStore", lambda: HistoryStore(tmp_path / "history.sqlite3"))
    window = MainWindow()
    # Plugin edit tests intentionally leave the editor dirty; keep teardown from
    # opening the real unsaved-changes modal dialog.
    monkeypatch.setattr(window, "_confirm_discard_changes", lambda: True)
    qtbot.addWidget(window)
    return window


def test_plugin_menu_and_manager_show_builtin_risk(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    plugins_menu = next(menu for menu in window.menuBar().findChildren(QMenu) if menu.title() == "插件")
    assert any(action.text() == "JSON Tools" for action in plugins_menu.actions())
    assert any(action.text().startswith("转换当前配置") for action in plugins_menu.actions())

    dialog = PluginManagerDialog(window.plugins, window)
    qtbot.addWidget(dialog)
    assert dialog.list.count() == 3
    assert "未签名" in dialog.details.text()
    assert "OS 级隔离" in dialog.details.text()
    assert not dialog.uninstall_button.isEnabled()


def test_json_plugin_action_updates_editor(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text('{"count":1}', encoding="utf-8")
    window._open_path(document)
    window._run_json_tool("format")
    assert window.editor.toPlainText() == '{\n  "count": 1\n}\n'
    assert window.editor.document().isModified()


def test_secret_scanner_gui_summary_contains_no_secret(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.yaml"
    secret = "gui-fake-secret-value-12345"
    document.write_text(f"api_key: {secret}\n", encoding="utf-8")
    window._open_path(document)
    shown: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: shown.append(str(args[2])))
    window._scan_secrets()
    assert shown and "<redacted>" in shown[0]
    assert secret not in shown[0]


def test_converter_preview_confirmation_saves_new_format(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    source = tmp_path / "settings.json"
    target = tmp_path / "settings.toml"
    source.write_text('{"app":{"enabled":true}}', encoding="utf-8")
    window._open_path(source)
    monkeypatch.setattr(QInputDialog, "getItem", lambda *args, **kwargs: ("toml", True))
    monkeypatch.setattr(ConversionPreviewDialog, "exec", lambda self: ConversionPreviewDialog.DialogCode.Accepted)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(target), "TOML (*.toml)"))
    window._convert_config()
    assert target.read_text(encoding="utf-8") == "[app]\nenabled = true\n"
    assert window.current_path == target.resolve()
    assert not window.editor.document().isModified()


def test_window_starts_when_history_store_is_unavailable(qtbot, monkeypatch, tmp_path) -> None:
    from PySide6.QtWidgets import QMessageBox

    from configlens.database import history as history_module

    def broken_store() -> object:
        raise history_module.HistoryUnavailableError("本地历史记录不可用：模拟的无写入权限")

    monkeypatch.setattr(main_window_module, "HistoryStore", broken_store)
    window = MainWindow()
    monkeypatch.setattr(window, "_confirm_discard_changes", lambda: True)
    qtbot.addWidget(window)

    assert window.history is None
    assert "模拟的无写入权限" in (window.history_error or "")
    assert "历史记录不可用" in window.statusBar().currentMessage()

    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text, *args, **kwargs: shown.append((title, text)))
    window.show_history()
    assert shown and shown[0][0] == "本地历史不可用"
