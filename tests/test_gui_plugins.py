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


def wait_for_plugin(window: MainWindow, qtbot, timeout: int = 15000) -> None:
    """Plugin calls run on a worker thread; wait until the result has been handled on the GUI thread."""
    qtbot.waitUntil(lambda: window._plugin_thread is None, timeout=timeout)


def test_json_plugin_action_updates_editor(qtbot, monkeypatch, tmp_path) -> None:
    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text('{"count":1}', encoding="utf-8")
    window._open_path(document)
    window._run_json_tool("format")
    wait_for_plugin(window, qtbot)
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
    wait_for_plugin(window, qtbot)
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
    wait_for_plugin(window, qtbot)
    assert target.read_text(encoding="utf-8") == "[app]\nenabled = true\n"
    assert window.current_path == target.resolve()
    assert not window.editor.document().isModified()


def test_plugin_invocation_runs_off_gui_thread_and_keeps_window_responsive(qtbot, monkeypatch, tmp_path) -> None:
    import threading

    window = make_window(qtbot, monkeypatch, tmp_path)
    document = tmp_path / "settings.json"
    document.write_text('{"count":1}', encoding="utf-8")
    window._open_path(document)

    started = threading.Event()
    release = threading.Event()
    worker_threads: list[int] = []
    original_invoke = window.plugin_service.invoke

    def slow_invoke(plugin_id, feature_id, arguments):
        worker_threads.append(threading.get_ident())
        started.set()
        release.wait(5)
        return original_invoke(plugin_id, feature_id, arguments)

    monkeypatch.setattr(window.plugin_service, "invoke", slow_invoke)

    window._run_json_tool("format")
    assert started.wait(3), "plugin worker did not start"
    # The GUI thread returned immediately: the window is not blocked while the worker runs.
    assert window._plugin_thread is not None
    assert window.editor.isReadOnly()
    assert window.editor.toPlainText() == '{"count":1}'
    assert worker_threads and worker_threads[0] != threading.get_ident()
    # A second request while busy is ignored instead of piling up another worker.
    window._run_json_tool("compact")
    assert len(worker_threads) == 1

    release.set()
    wait_for_plugin(window, qtbot)
    assert not window.editor.isReadOnly()
    assert window.editor.toPlainText() == '{\n  "count": 1\n}\n'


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


def test_close_event_waits_for_running_plugin_worker(qtbot, monkeypatch, tmp_path) -> None:
    from PySide6.QtCore import QThread
    from PySide6.QtGui import QCloseEvent

    window = make_window(qtbot, monkeypatch, tmp_path)

    class SlowWorker(QThread):
        def run(self) -> None:
            self.msleep(150)

    worker = SlowWorker(window)
    worker.start()
    window._plugin_thread = worker
    event = QCloseEvent()

    window.closeEvent(event)
    worker.wait()

    assert event.isAccepted()
