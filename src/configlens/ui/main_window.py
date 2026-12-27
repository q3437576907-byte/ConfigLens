"""Main ConfigLens desktop window."""

from __future__ import annotations

import codecs
import sqlite3
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QDir, QFileSystemWatcher, QObject, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QFileDialog,
    QFileSystemModel,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from configlens import __version__
from configlens.core.formats import describe_syntax_error, format_for_path, format_json, validate_config
from configlens.core.storage import DEFAULT_NEWLINE, atomic_write_text, detect_newline_style
from configlens.database.history import (
    HistoryStore,
    HistoryUnavailableError,
    default_data_dir,
    resolve_data_dir,
)
from configlens.editor.dialogs import (
    CompareDialog,
    ConversionPreviewDialog,
    HistoryDialog,
    PluginManagerDialog,
)
from configlens.plugins.manager import PluginManager
from configlens.plugins.rpc_client import PluginRPCError
from configlens.plugins.service import PluginService
from configlens.ui.editor import CodeEditor, ConfigSyntaxHighlighter

FILE_FILTER = "配置文件 (*.json *.yaml *.yml *.toml);;所有文件 (*)"
PLUGIN_RUNNING_STATUS = "正在运行插件…"
MAX_OPEN_FILE_BYTES = 5 * 1024 * 1024


class _PluginInvokeThread(QThread):
    """Run a single plugin invocation off the GUI thread so slow workers never freeze the window."""

    succeeded = Signal(object)
    failed = Signal(object)

    def __init__(
        self,
        service: PluginService,
        plugin_id: str,
        feature_id: str,
        arguments: dict[str, object],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._plugin_id = plugin_id
        self._feature_id = feature_id
        self._arguments = arguments

    def run(self) -> None:
        try:
            result = self._service.invoke(self._plugin_id, self._feature_id, self._arguments)
        except Exception as exc:  # every failure must surface on the GUI thread as a dialog
            self.failed.emit(exc)
        else:
            self.succeeded.emit(result)


class MainWindow(QMainWindow):
    """Local configuration editor with parse-before-save and version history."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ConfigLens")
        self.resize(1180, 760)
        self.current_path: Path | None = None
        self._last_saved_text = ""
        self._plugin_thread: _PluginInvokeThread | None = None
        self._plugin_success_callback: Callable[[object], None] | None = None
        self._last_dir: Path = Path.home()
        self._file_newline: str = DEFAULT_NEWLINE
        self._file_encoding: str = "utf-8"
        self._disk_signature: tuple[int, int] | None = None
        self._external_change_noticed = False
        self._file_watcher = QFileSystemWatcher(self)
        self._file_watcher.fileChanged.connect(self._on_watched_path_changed)
        self._file_watcher.directoryChanged.connect(self._on_watched_path_changed)
        self.history: HistoryStore | None = None
        self.history_error: str | None = None
        try:
            self.history = HistoryStore()
        except (HistoryUnavailableError, OSError, sqlite3.Error) as exc:
            self.history_error = str(exc)
        if getattr(sys, "frozen", False):
            bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
            self.project_root = Path(sys.executable).resolve().parent
            data_dir = self._app_data_dir()
            self.plugins = PluginManager(
                data_dir / "plugins",
                state_path=data_dir / "plugin_state.json",
                official_dir=bundle_root / "official_plugins",
            )
            plugin_log_dir = data_dir / "plugin_logs"
        else:
            self.project_root = Path(__file__).resolve().parents[3]
            self.plugins = PluginManager(self.project_root / "plugins")
            plugin_log_dir = self.project_root / "data" / "plugin_logs"
        self.plugin_service = PluginService(self.plugins, log_dir=plugin_log_dir)
        self._build_ui()
        self._build_menus()
        self._apply_style()
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.setInterval(180)
        self._status_timer.timeout.connect(self._update_syntax_status)
        self.editor.textChanged.connect(self._schedule_status_check)
        self._update_syntax_status()

    def _build_ui(self) -> None:
        root = QWidget(self)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 14, 16, 10)
        outer.setSpacing(10)

        heading = QHBoxLayout()
        brand = QLabel("ConfigLens")
        brand.setObjectName("brand")
        subtitle = QLabel("本地配置编辑与检查")
        subtitle.setObjectName("subtitle")
        heading.addWidget(brand)
        heading.addWidget(subtitle)
        heading.addStretch(1)
        self.open_button = QPushButton("打开文件")
        self.open_button.clicked.connect(self.open_file)
        heading.addWidget(self.open_button)
        outer.addLayout(heading)

        splitter = QSplitter(Qt.Orientation.Horizontal, root)
        sidebar = QWidget(splitter)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(8, 8, 8, 8)
        side_title = QLabel("文件导航")
        side_title.setObjectName("sectionTitle")
        side_layout.addWidget(side_title)
        self.folder_label = QLabel(str(self.project_root))
        self.folder_label.setObjectName("folderLabel")
        self.folder_label.setWordWrap(True)
        side_layout.addWidget(self.folder_label)
        self.file_model = QFileSystemModel(self)
        self.file_model.setFilter(QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.NoDotAndDotDot)
        self.file_model.setNameFilters(["*.json", "*.yaml", "*.yml", "*.toml"])
        self.file_model.setNameFilterDisables(False)
        root_index = self.file_model.setRootPath(str(self.project_root))
        self.file_tree = QTreeView(sidebar)
        self.file_tree.setModel(self.file_model)
        self.file_tree.setRootIndex(root_index)
        self.file_tree.setHeaderHidden(True)
        for column in (1, 2, 3):
            self.file_tree.hideColumn(column)
        self.file_tree.doubleClicked.connect(self._activate_file_tree_item)
        side_layout.addWidget(self.file_tree, 1)
        choose_folder = QPushButton("选择文件夹…")
        choose_folder.clicked.connect(self.choose_folder)
        side_layout.addWidget(choose_folder)

        editor_panel = QWidget(splitter)
        editor_layout = QVBoxLayout(editor_panel)
        editor_layout.setContentsMargins(0, 8, 0, 0)
        self.document_label = QLabel("尚未打开文件")
        self.document_label.setObjectName("documentLabel")
        editor_layout.addWidget(self.document_label)
        self.editor = CodeEditor(editor_panel)
        self.editor.setPlaceholderText("使用左侧文件导航或“打开文件”载入 JSON、YAML 或 TOML 配置。")
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.setTabStopDistance(32)
        self.editor.document().setDocumentMargin(8)
        self._highlighter = ConfigSyntaxHighlighter(self.editor.document())
        editor_layout.addWidget(self.editor, 1)
        splitter.addWidget(sidebar)
        splitter.addWidget(editor_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([270, 870])
        outer.addWidget(splitter, 1)
        self.setCentralWidget(root)
        self._show_startup_status()

    @staticmethod
    def _safe_data_dir() -> Path:
        try:
            return resolve_data_dir()
        except HistoryUnavailableError:
            return Path(tempfile.gettempdir()) / "ConfigLens"

    def _app_data_dir(self) -> Path:
        """Keep plugin data beside the history database that was actually opened."""
        if self.history is not None:
            return self.history.database_path.parent
        return self._safe_data_dir()

    def _show_transient_status(self, message: str, timeout: int = 0) -> None:
        """Show an action result without the pending syntax timer overwriting it immediately."""
        self._status_timer.stop()
        self.statusBar().showMessage(message, timeout)

    def _show_startup_status(self) -> None:
        if self.history is None:
            self.statusBar().showMessage(f"就绪 · 本地历史记录不可用：{self.history_error or '数据目录无法写入'}")
            return
        if self.history.corrupt_backup_path is not None:
            self.statusBar().showMessage(
                f"就绪 · 本地历史库曾损坏，已备份为 {self.history.corrupt_backup_path.name} 并自动重建"
            )
            return
        data_dir = self.history.database_path.parent
        if data_dir != default_data_dir().resolve():
            self.statusBar().showMessage(f"就绪 · 数据保存在备用目录：{data_dir}")
            return
        self.statusBar().showMessage("就绪 · 数据保存在本机")

    def _action(self, menu: object, label: str, callback: object, shortcut: str | None = None) -> QAction:
        action = QAction(label, self)
        if shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(callback)  # type: ignore[arg-type]
        menu.addAction(action)  # type: ignore[attr-defined]
        return action

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("文件")
        self._action(file_menu, "打开…", self.open_file, "Ctrl+O")
        self._action(file_menu, "保存", self.save_file, "Ctrl+S")
        self._action(file_menu, "另存为…", self.save_as, "Ctrl+Shift+S")
        file_menu.addSeparator()
        self._action(file_menu, "退出", self.close, "Alt+F4")

        edit_menu = self.menuBar().addMenu("编辑")
        self._action(edit_menu, "撤销", self.editor.undo, "Ctrl+Z")
        self._action(edit_menu, "重做", self.editor.redo, "Ctrl+Y")
        edit_menu.addSeparator()
        self._action(edit_menu, "剪切", self.editor.cut, "Ctrl+X")
        self._action(edit_menu, "复制", self.editor.copy, "Ctrl+C")
        self._action(edit_menu, "粘贴", self.editor.paste, "Ctrl+V")
        self._action(edit_menu, "全选", self.editor.selectAll, "Ctrl+A")

        tools_menu = self.menuBar().addMenu("工具")
        self._action(tools_menu, "检查语法", self.validate_current, "Ctrl+Shift+V")
        self._action(tools_menu, "格式化 JSON", self.format_current_json, "Ctrl+Alt+F")
        tools_menu.addSeparator()
        self._action(tools_menu, "比较两份配置…", self.compare_files)
        self._action(tools_menu, "查看本地版本历史…", self.show_history)

        plugin_menu = self.menuBar().addMenu("插件")
        json_menu = plugin_menu.addMenu("JSON Tools")
        self._action(json_menu, "格式化 JSON", lambda checked=False: self._run_json_tool("format"))
        self._action(json_menu, "压缩 JSON", lambda checked=False: self._run_json_tool("compact"))
        self._action(json_menu, "验证 JSON", lambda checked=False: self._run_json_tool("validate"))
        self._action(plugin_menu, "扫描当前配置中的疑似密钥…", self._scan_secrets)
        self._action(plugin_menu, "转换当前配置格式…", self._convert_config)
        plugin_menu.addSeparator()
        self._action(plugin_menu, "插件管理…", self.show_plugins)

        help_menu = self.menuBar().addMenu("帮助")
        self._action(help_menu, "关于 ConfigLens", self.show_about)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            "QMainWindow { background: #f4f6fa; }"
            "QWidget { font-family: 'Segoe UI'; font-size: 10pt; color: #1d2939; }"
            "#brand { font-size: 20pt; font-weight: 650; color: #183153; }"
            "#subtitle, #folderLabel { color: #64748b; }"
            "#sectionTitle { font-size: 11pt; font-weight: 600; }"
            "#documentLabel { font-size: 11pt; font-weight: 600; padding: 6px 4px; }"
            "QTreeView, QPlainTextEdit { background: #ffffff; border: 1px solid #d7dee9; border-radius: 8px; }"
            "QPlainTextEdit { font-family: Consolas, 'Cascadia Mono', monospace; font-size: 10.5pt; }"
            "QPushButton { background: #ffffff; border: 1px solid #ccd5e0; border-radius: 6px; padding: 7px 12px; }"
            "QPushButton:hover { background: #edf3fb; border-color: #94a9c5; }"
            "QMenuBar { background: #f4f6fa; }"
            "QStatusBar { background: #e9eef5; color: #455468; }"
        )

    def _set_current_path(self, path: Path) -> None:
        self.current_path = path.resolve()
        self.document_label.setText(str(self.current_path))
        self._last_saved_text = self.editor.toPlainText()
        self.editor.document().setModified(False)
        self._last_dir = self.current_path.parent
        self._refresh_file_watch()
        self._schedule_status_check()

    @staticmethod
    def _file_signature(path: Path) -> tuple[int, int] | None:
        try:
            result = path.stat()
        except OSError:
            return None
        return (result.st_mtime_ns, result.st_size)

    def _refresh_file_watch(self) -> None:
        """Re-baseline the disk snapshot and watch the current file plus its folder."""
        watched = self._file_watcher.files() + self._file_watcher.directories()
        if watched:
            self._file_watcher.removePaths(watched)
        self._external_change_noticed = False
        self._disk_signature = None
        if self.current_path is None:
            return
        self._disk_signature = self._file_signature(self.current_path)
        self._file_watcher.addPath(str(self.current_path))
        if self.current_path.parent.is_dir():
            self._file_watcher.addPath(str(self.current_path.parent))

    def _on_watched_path_changed(self, _path: str = "") -> None:
        if self.current_path is None:
            return
        current = self._file_signature(self.current_path)
        if current == self._disk_signature:
            return
        if not self._external_change_noticed:
            self._external_change_noticed = True
            if current is None:
                self._show_transient_status("当前文件已在外部被删除或移动；保存时会先确认。", 8000)
            else:
                self._show_transient_status("检测到当前文件被其他程序修改；保存前会先确认。", 8000)
        # Editors that replace files atomically drop the watch; re-add it while the file exists.
        path_text = str(self.current_path)
        if current is not None and path_text not in self._file_watcher.files():
            self._file_watcher.addPath(path_text)

    def _has_external_change(self) -> bool:
        return self.current_path is not None and self._file_signature(self.current_path) != self._disk_signature

    def _activate_file_tree_item(self, index: object) -> None:
        path = Path(self.file_model.filePath(index))  # type: ignore[arg-type]
        if path.is_dir():
            self.file_tree.setRootIndex(self.file_model.index(str(path)))
            self.folder_label.setText(str(path))
            return
        if path.suffix.lower() in {".json", ".yaml", ".yml", ".toml"}:
            self._open_path(path)

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择配置文件夹", str(self._last_dir))
        if folder:
            self._last_dir = Path(folder)
            self.folder_label.setText(folder)
            self.file_tree.setRootIndex(self.file_model.index(folder))

    def open_file(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(self, "打开配置文件", str(self._last_dir), FILE_FILTER)
        if filename:
            self._open_path(Path(filename))

    @staticmethod
    def _decode_config_bytes(raw: bytes) -> tuple[str, str, str]:
        """Return editor text (LF), the encoding to write back with, and the original line-ending style."""
        if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            raise UnicodeDecodeError("utf-8", raw, 0, 2, "UTF-16 is not supported")
        if raw.startswith(codecs.BOM_UTF8):
            text = raw[len(codecs.BOM_UTF8):].decode("utf-8")
            encoding = "utf-8-sig"
        else:
            text = raw.decode("utf-8")
            encoding = "utf-8"
        newline = detect_newline_style(text)
        return text.replace("\r\n", "\n").replace("\r", "\n"), encoding, newline

    def _open_path(self, path: Path) -> None:
        if not self._confirm_discard_changes():
            return
        try:
            format_for_path(path)
            size = path.stat().st_size
        except ValueError as exc:
            QMessageBox.critical(self, "无法打开文件", str(exc))
            return
        except OSError as exc:
            QMessageBox.critical(self, "无法打开文件", str(exc))
            return
        if size > MAX_OPEN_FILE_BYTES:
            answer = QMessageBox.question(
                self,
                "文件较大",
                f"该文件约 {size / (1024 * 1024):.1f} MB，超过建议的 {MAX_OPEN_FILE_BYTES // (1024 * 1024)} MB 上限，"
                "打开和编辑可能较慢。仍要打开吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            raw = path.read_bytes()
        except OSError as exc:
            QMessageBox.critical(self, "无法打开文件", str(exc))
            return
        try:
            text, encoding, newline = self._decode_config_bytes(raw)
        except UnicodeDecodeError:
            QMessageBox.critical(
                self,
                "无法打开文件",
                "该文件不是 UTF-8 编码（可能是 GBK/ANSI 或 UTF-16）。请先将其转换为 UTF-8 再打开。",
            )
            return
        self._file_encoding = encoding
        self._file_newline = newline
        self.editor.setPlainText(text)
        self._set_current_path(path)
        self._show_transient_status(f"已打开本地文件：{path.name}", 5000)

    def save_as(self) -> None:
        suggested = str(self.current_path) if self.current_path else str(self._last_dir / "config.json")
        filename, _ = QFileDialog.getSaveFileName(self, "另存为", suggested, FILE_FILTER)
        if filename:
            self._save_to_path(Path(filename))

    def save_file(self) -> bool:
        if self.current_path is None:
            suggested = str(self._last_dir / "config.json")
            filename, _ = QFileDialog.getSaveFileName(self, "保存配置文件", suggested, FILE_FILTER)
            if not filename:
                return False
            return self._save_to_path(Path(filename))
        return self._save_to_path(self.current_path)

    def _target_write_format(self, target: Path) -> tuple[str, str]:
        """Return (encoding, newline) for writing target: keep the open file's style or match an existing target."""
        if self.current_path is not None and target == self.current_path:
            return self._file_encoding, self._file_newline
        if target.exists():
            try:
                raw = target.read_bytes()
            except OSError:
                pass
            else:
                newline = detect_newline_style(raw.decode("utf-8-sig", errors="replace"))
                encoding = "utf-8-sig" if raw.startswith(codecs.BOM_UTF8) else "utf-8"
                return encoding, newline
        return self._file_encoding, self._file_newline

    def _save_to_path(self, path: Path) -> bool:
        try:
            format_name = format_for_path(path)
        except ValueError:
            QMessageBox.critical(self, "不支持的格式", "文件尚未保存。仅支持 .json、.yaml、.yml 或 .toml 配置文件。")
            self._show_transient_status("保存失败 · 不支持的文件格式")
            return False
        try:
            text = self.editor.toPlainText()
            validate_config(text, format_name)
        except Exception as exc:
            QMessageBox.critical(self, "语法检查失败", f"文件尚未保存。请先修正配置语法。\n\n{describe_syntax_error(exc, format_name)}")
            self._show_transient_status("语法错误 · 文件未保存")
            return False
        target_resolved = path.resolve()
        if self.current_path is not None and target_resolved == self.current_path and self._has_external_change():
            answer = QMessageBox.question(
                self,
                "文件已被外部修改",
                "当前文件在你打开或上次保存后已被其他程序修改、删除或移动。\n继续保存会覆盖这些外部更改。仍要保存吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self._show_transient_status("已取消保存 · 文件在外部有更改", 7000)
                return False
        encoding, newline = self._target_write_format(target_resolved)
        try:
            atomic_write_text(path, text, encoding=encoding, newline=newline)
        except OSError as exc:
            QMessageBox.critical(self, "保存失败", f"文件未能保存：\n{exc}")
            return False
        self._file_encoding = encoding
        self._file_newline = newline
        # Only switch the active document after validation and the atomic write both succeed.
        self._set_current_path(path)
        if self.history is None:
            message = f"已保存：{path.name}（本地历史记录不可用：{self.history_error or '数据目录无法写入'}）"
            QMessageBox.warning(self, "历史记录不可用", message)
        else:
            try:
                self.history.record(path, text)
                message = f"已保存并记录本地版本：{path.name}"
            except (OSError, sqlite3.Error) as exc:
                message = f"文件已保存，但本地历史写入失败：{exc}"
                QMessageBox.warning(self, "历史记录不可用", message)
        self._show_transient_status(message, 7000)
        return True

    def validate_current(self) -> bool:
        if self.current_path is None:
            QMessageBox.information(self, "尚未打开文件", "请先打开一个 JSON、YAML 或 TOML 文件。")
            return False
        format_name = format_for_path(self.current_path)
        try:
            validate_config(self.editor.toPlainText(), format_name)
        except Exception as exc:
            QMessageBox.critical(self, "语法无效", describe_syntax_error(exc, format_name))
            self.statusBar().showMessage("语法无效")
            return False
        QMessageBox.information(self, "语法有效", "配置语法检查通过。")
        self.statusBar().showMessage("语法有效")
        return True

    def format_current_json(self) -> None:
        if self.current_path is None or format_for_path(self.current_path) != "json":
            QMessageBox.information(self, "仅支持 JSON", "请先打开一个 JSON 文件。")
            return
        try:
            self.editor.setPlainText(format_json(self.editor.toPlainText()))
            self.editor.document().setModified(True)
            self._show_transient_status("JSON 已格式化；保存前仍会检查语法。")
        except Exception as exc:
            QMessageBox.critical(self, "JSON 格式化失败", describe_syntax_error(exc, "json"))

    def compare_files(self) -> None:
        first_default = str(self.current_path.parent) if self.current_path else str(self._last_dir)
        first, _ = QFileDialog.getOpenFileName(self, "选择第一份配置", first_default, FILE_FILTER)
        if not first:
            return
        self._last_dir = Path(first).parent
        second, _ = QFileDialog.getOpenFileName(self, "选择第二份配置", str(self._last_dir), FILE_FILTER)
        if not second:
            return
        try:
            dialog = CompareDialog(Path(first), Path(second), self)
            dialog.exec()
        except (OSError, UnicodeError) as exc:
            QMessageBox.critical(self, "比较失败", str(exc))

    def show_history(self) -> None:
        if self.history is None:
            QMessageBox.warning(
                self,
                "本地历史不可用",
                self.history_error or "本地数据目录无法写入，版本历史暂不可用。文件仍可正常打开和保存。",
            )
            return
        if self.current_path is None:
            QMessageBox.information(self, "尚未打开文件", "请先打开要查看历史的配置文件。")
            return
        try:
            dialog = HistoryDialog(self.history, self.current_path, self)
        except (OSError, sqlite3.Error) as exc:
            QMessageBox.critical(self, "无法读取版本历史", f"本地历史记录暂时无法读取：\n{exc}")
            return
        if dialog.exec() != HistoryDialog.DialogCode.Accepted or dialog.selected_version_id is None:
            return
        answer = QMessageBox.question(
            self,
            "确认恢复历史版本",
            "恢复前会将当前文件另存为同目录备份。继续恢复所选版本吗？",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            backup = self.history.restore(dialog.selected_version_id)
            text, encoding, newline = self._decode_config_bytes(self.current_path.read_bytes())
            self._file_encoding = encoding
            self._file_newline = newline
            self.editor.setPlainText(text)
            self._last_saved_text = self.editor.toPlainText()
            self.editor.document().setModified(False)
            self._refresh_file_watch()
            if backup is not None:
                message = f"已恢复历史版本；当前文件备份：{backup}"
            else:
                message = "已恢复历史版本；原文件此前不存在，未创建备份。"
            self._show_transient_status(message, 9000)
        except (KeyError, OSError, UnicodeError, sqlite3.Error) as exc:
            QMessageBox.critical(self, "恢复失败", str(exc))

    def show_plugins(self) -> None:
        PluginManagerDialog(self.plugins, self).exec()

    def _invoke_current(
        self,
        plugin_id: str,
        feature_id: str,
        arguments: dict[str, object],
        on_success: Callable[[object], None],
    ) -> bool:
        """Start a plugin call in the background; ``on_success`` runs on the GUI thread afterwards."""
        if self.current_path is None:
            QMessageBox.information(self, "尚未打开文件", "请先打开配置文件，再运行插件功能。")
            return False
        if self._plugin_thread is not None and self._plugin_thread.isRunning():
            self._show_transient_status("插件正在运行，请稍候再试。", 4000)
            return False
        thread = _PluginInvokeThread(self.plugin_service, plugin_id, feature_id, arguments, self)
        thread.succeeded.connect(self._on_plugin_succeeded)
        thread.failed.connect(self._on_plugin_failed)
        thread.finished.connect(self._on_plugin_finished)
        self._plugin_thread = thread
        self._plugin_success_callback = on_success
        # Keep the document stable while the worker reads its snapshot.
        self.editor.setReadOnly(True)
        self._show_transient_status(PLUGIN_RUNNING_STATUS, 0)
        thread.start()
        return True

    def _on_plugin_succeeded(self, result: object) -> None:
        callback = self._plugin_success_callback
        self._plugin_success_callback = None
        if callback is not None:
            callback(result)

    def _on_plugin_failed(self, error: object) -> None:
        self._plugin_success_callback = None
        if isinstance(error, (PluginRPCError, OSError)):
            detail = self._plugin_error_text(error)
        else:
            detail = "插件执行失败，请重试；如果问题持续，请查看插件日志。"
        QMessageBox.warning(self, "插件操作失败", detail)
        self._show_transient_status("插件操作失败", 7000)

    def _on_plugin_finished(self) -> None:
        thread = self._plugin_thread
        self._plugin_thread = None
        self._plugin_success_callback = None
        self.editor.setReadOnly(False)
        if thread is not None:
            thread.deleteLater()
        current_status = self.statusBar().currentMessage()
        if current_status == PLUGIN_RUNNING_STATUS or current_status.startswith(PLUGIN_RUNNING_STATUS):
            if self.current_path is None:
                self._show_startup_status()
            else:
                self._update_syntax_status()

    @staticmethod
    def _plugin_error_text(exc: BaseException) -> str:
        if isinstance(exc, PluginRPCError):
            messages = {
                "plugin_missing": "插件未安装，请在“插件管理”中检查。",
                "plugin_disabled": "该插件当前已停用，请先在“插件管理”中启用。",
                "permission_denied": "该功能所需的插件权限未授权，请在“插件管理”中重新启用并授予权限。",
                "worker_missing": "缺少插件工作进程程序 ConfigLensPluginWorker.exe，请重新安装或解压完整的程序包。",
                "invalid_entry": "插件入口文件无效或缺失。",
                "timeout": "插件运行超时，已终止本次操作。",
                "plugin_crashed": "插件进程异常退出，本次操作未完成。",
                "start_failed": "插件进程无法启动。",
                "invalid_response": "插件返回了无效响应。",
                "request_too_large": "内容过大，超出插件单次请求限制。",
                "response_too_large": "插件返回结果过大。",
            }
            return messages.get(exc.code, "插件执行失败，请重试；如果问题持续，请查看插件日志。")
        return f"插件文件或日志读写失败：{exc}"

    def _run_json_tool(self, feature_id: str) -> None:
        text = self.editor.toPlainText()
        if feature_id in {"format", "compact"}:
            try:
                validate_config(text, "json")
            except Exception as exc:
                QMessageBox.warning(self, "JSON 无效", f"当前内容不是有效的 JSON，请先修正语法。\n\n{describe_syntax_error(exc, 'json')}")
                return
        self._invoke_current(
            "json-tools",
            feature_id,
            {"text": text},
            lambda result: self._apply_json_tool_result(feature_id, text, result),
        )

    def _apply_json_tool_result(self, feature_id: str, original_text: str, result: object) -> None:
        if not isinstance(result, dict):
            return
        error = result.get("error")
        if isinstance(error, str):
            QMessageBox.warning(self, "JSON 无效", "当前内容不是有效的 JSON，请先修正语法。")
            return
        if feature_id == "validate":
            valid = bool(result.get("valid"))
            if valid:
                QMessageBox.information(self, "JSON 有效", "JSON 语法检查通过。")
            else:
                try:
                    validate_config(original_text, "json")
                except Exception as exc:
                    detail = describe_syntax_error(exc, "json")
                else:
                    detail = "JSON 语法错误。"
                QMessageBox.warning(self, "JSON 无效", detail)
            return
        formatted = result.get("text")
        if not isinstance(formatted, str):
            QMessageBox.warning(self, "插件响应错误", "JSON Tools 返回了无效结果。")
            return
        self.editor.setPlainText(formatted)
        self.editor.document().setModified(True)
        self._show_transient_status("JSON Tools 已更新编辑区；请确认后保存。", 6000)

    def _scan_secrets(self) -> None:
        self._invoke_current(
            "secret-scanner",
            "scan",
            {"text": self.editor.toPlainText()},
            self._apply_secret_scan_result,
        )

    def _apply_secret_scan_result(self, result: object) -> None:
        if not isinstance(result, dict):
            return
        findings = result.get("findings", [])
        if not isinstance(findings, list):
            QMessageBox.warning(self, "扫描响应错误", "Secret Scanner 返回了无效结果。")
            return
        if not findings:
            QMessageBox.information(self, "本地扫描完成", "没有发现疑似密钥或凭据。扫描结果未保存。")
            return
        lines: list[str] = []
        for item in findings:
            if isinstance(item, dict):
                line = item.get("line")
                rule = item.get("rule")
                if isinstance(line, int) and isinstance(rule, str):
                    lines.append(f"第 {line} 行 · {rule} · <redacted>")
        QMessageBox.warning(
            self,
            "发现疑似凭据",
            "扫描只在本机执行，真实匹配值不会显示或保存。\n\n" + "\n".join(lines),
        )

    def _convert_config(self) -> None:
        if self.current_path is None:
            QMessageBox.information(self, "尚未打开文件", "请先打开要转换的 JSON、YAML 或 TOML 文件。")
            return
        source_path = self.current_path
        text = self.editor.toPlainText()
        source_format = format_for_path(source_path)
        try:
            validate_config(text, source_format)
        except Exception as exc:
            QMessageBox.warning(self, "无法转换", f"当前配置存在语法错误，请先修正后再转换。\n\n{describe_syntax_error(exc, source_format)}")
            return
        target_format, accepted = QInputDialog.getItem(
            self,
            "选择目标格式",
            "转换为：",
            ["json", "yaml", "toml"],
            0,
            False,
        )
        if not accepted:
            return
        self._invoke_current(
            "config-converter",
            "convert",
            {
                "text": text,
                "source_format": source_format,
                "target_format": target_format,
            },
            lambda result: self._apply_conversion_result(source_path, source_format, target_format, result),
        )

    def _apply_conversion_result(
        self, source_path: Path, source_format: str, target_format: str, result: object
    ) -> None:
        if not isinstance(result, dict):
            return
        error = result.get("error")
        converted_text = result.get("text")
        warnings = result.get("warnings", [])
        if isinstance(error, str):
            QMessageBox.warning(self, "无法无损转换", error)
            return
        if not isinstance(converted_text, str) or not isinstance(warnings, list):
            QMessageBox.warning(self, "插件响应错误", "Config Converter 返回了无效结果。")
            return
        safe_warnings = [item for item in warnings if isinstance(item, str)]
        preview = ConversionPreviewDialog(converted_text, safe_warnings, self)
        if preview.exec() != ConversionPreviewDialog.DialogCode.Accepted:
            return
        extension = {"json": ".json", "yaml": ".yaml", "toml": ".toml"}[target_format]
        suggested = str(source_path.with_suffix(extension))
        file_filter = {"json": "JSON (*.json)", "yaml": "YAML (*.yaml *.yml)", "toml": "TOML (*.toml)"}[target_format]
        filename, _ = QFileDialog.getSaveFileName(self, "保存转换结果", suggested, file_filter)
        if not filename:
            return
        target_path = Path(filename)
        try:
            if format_for_path(target_path) != target_format:
                QMessageBox.warning(self, "扩展名不匹配", f"目标格式 {target_format.upper()} 需要对应的文件扩展名。")
                return
            validate_config(converted_text, target_format)
            encoding, newline = self._target_write_format(target_path.resolve())
            atomic_write_text(target_path, converted_text, encoding=encoding, newline=newline)
        except Exception as exc:
            QMessageBox.critical(self, "保存转换结果失败", str(exc))
            return
        self._file_encoding = encoding
        self._file_newline = newline
        self.editor.setPlainText(converted_text)
        self._set_current_path(target_path)
        if self.history is None:
            QMessageBox.warning(self, "本地历史不可用", f"转换文件已保存，但历史记录不可用：{self.history_error or '数据目录无法写入'}")
        else:
            try:
                self.history.record(target_path, converted_text, source=f"plugin:config-converter:{source_format}")
            except Exception as exc:
                QMessageBox.warning(self, "本地历史不可用", f"转换文件已保存，但历史记录失败：{exc}")
        self._show_transient_status(f"已将 {source_format.upper()} 转换并保存为 {target_format.upper()}。", 7000)

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            "关于 ConfigLens",
            f"<h3>ConfigLens {__version__}</h3>"
            "<p>离线优先的本地配置编辑与检查工具。</p>"
            "<p>插件通过独立进程和 JSON-RPC 风格 stdio 通信运行。</p>"
            "<p>普通子进程不是安全沙箱；未签名插件仍与应用共享当前用户的系统权限。</p>",
        )

    def _schedule_status_check(self) -> None:
        self._status_timer.start()

    def _update_syntax_status(self) -> None:
        if self.current_path is None:
            self._show_startup_status()
            return
        format_name = format_for_path(self.current_path)
        try:
            validate_config(self.editor.toPlainText(), format_name)
        except Exception as exc:
            self.statusBar().showMessage(f"语法无效 · {describe_syntax_error(exc, format_name)}")
        else:
            self.statusBar().showMessage("语法有效")

    def _confirm_discard_changes(self) -> bool:
        if not self.editor.document().isModified() and self.editor.toPlainText() == self._last_saved_text:
            return True
        answer = QMessageBox.question(
            self,
            "未保存的更改",
            "当前文档有未保存的更改。是否先保存？",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Save:
            return self.save_file()
        return answer == QMessageBox.StandardButton.Discard

    def closeEvent(self, event: object) -> None:
        thread = self._plugin_thread
        if thread is not None and thread.isRunning():
            # Plugin calls are bounded by the RPC timeout; let the worker finish before tearing down.
            if not thread.wait(7000):
                self._show_transient_status("插件仍在运行，请稍候再关闭窗口。", 5000)
                event.ignore()  # type: ignore[attr-defined]
                return
        if self._confirm_discard_changes():
            event.accept()  # type: ignore[attr-defined]
        else:
            event.ignore()  # type: ignore[attr-defined]
