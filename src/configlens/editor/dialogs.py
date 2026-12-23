"""Small dialogs for comparing text and managing local plugin metadata."""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from configlens.database.history import HistoryStore
from configlens.plugins.manager import PluginError, PluginInfo, PluginManager


class CompareDialog(QDialog):
    """Show a unified text diff for two local files."""

    def __init__(self, left_path: Path, right_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("配置差异比较")
        self.resize(900, 600)
        layout = QVBoxLayout(self)
        label = QLabel(f"{left_path.name}  ↔  {right_path.name}")
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(label)
        diff = difflib.unified_diff(
            left_path.read_text(encoding="utf-8").splitlines(),
            right_path.read_text(encoding="utf-8").splitlines(),
            fromfile=str(left_path),
            tofile=str(right_path),
            lineterm="",
        )
        editor = QTextEdit(self)
        editor.setReadOnly(True)
        editor.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        editor.setPlainText("\n".join(diff) or "两份文件内容相同。")
        editor.setStyleSheet("font-family: Consolas, 'Cascadia Mono', monospace;")
        layout.addWidget(editor)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class ConversionPreviewDialog(QDialog):
    """Let users inspect conversion output before choosing to save it."""

    def __init__(self, text: str, warnings: tuple[str, ...] | list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("预览转换结果")
        self.resize(860, 600)
        layout = QVBoxLayout(self)
        if warnings:
            warning_label = QLabel("转换提示：\n" + "\n".join(f"• {item}" for item in warnings))
            warning_label.setWordWrap(True)
            layout.addWidget(warning_label)
        else:
            layout.addWidget(QLabel("请检查结果；确认后会写入你选择的新文件。"))
        self.editor = QPlainTextEdit(self)
        self.editor.setReadOnly(True)
        self.editor.setPlainText(text)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.setStyleSheet("font-family: Consolas, 'Cascadia Mono', monospace;")
        layout.addWidget(self.editor, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.save_button = buttons.addButton("确认并选择保存位置…", QDialogButtonBox.ButtonRole.AcceptRole)
        self.save_button.clicked.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class HistoryDialog(QDialog):
    """List local snapshots and return the selected version id."""

    def __init__(self, store: HistoryStore, file_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("本地版本历史")
        self.resize(720, 400)
        self.selected_version_id: int | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"文件：{file_path}"))
        self.table = QTableWidget(0, 3, self)
        self.table.setHorizontalHeaderLabels(["版本", "保存时间（UTC）", "来源"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        for version in store.list_versions(file_path):
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(str(version.id)))
            self.table.setItem(row, 1, QTableWidgetItem(version.saved_at))
            self.table.setItem(row, 2, QTableWidgetItem(version.source))
        if self.table.rowCount():
            self.table.selectRow(0)
        layout.addWidget(self.table)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        restore_button = buttons.addButton("恢复所选版本…", QDialogButtonBox.ButtonRole.AcceptRole)
        restore_button.clicked.connect(self._accept_selection)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept_selection(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "请选择版本", "请先选择要恢复的历史版本。")
            return
        self.selected_version_id = int(self.table.item(row, 0).text())
        self.accept()


class PluginManagerDialog(QDialog):
    """Manage plugin metadata and make the ordinary-process risk visible."""

    def __init__(self, manager: PluginManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("插件管理")
        self.resize(740, 440)
        outer = QVBoxLayout(self)
        outer.addWidget(
            QLabel("插件功能在启用后通过独立进程运行。独立进程不是安全沙箱；社区插件默认停用。")
        )
        row = QHBoxLayout()
        self.list = QListWidget(self)
        self.list.currentRowChanged.connect(self._show_details)
        row.addWidget(self.list, 1)
        self.details = QLabel("选择插件以查看详细信息。")
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.details.setMinimumWidth(330)
        row.addWidget(self.details, 1)
        outer.addLayout(row, 1)
        controls = QHBoxLayout()
        self.enable_button = QPushButton("启用")
        self.disable_button = QPushButton("停用")
        self.uninstall_button = QPushButton("卸载")
        self.install_zip_button = QPushButton("安装 ZIP…")
        self.install_dir_button = QPushButton("安装目录…")
        self.enable_button.clicked.connect(lambda: self._set_enabled(True))
        self.disable_button.clicked.connect(lambda: self._set_enabled(False))
        self.uninstall_button.clicked.connect(self._uninstall)
        self.install_zip_button.clicked.connect(self._install_zip)
        self.install_dir_button.clicked.connect(self._install_directory)
        for button in (self.enable_button, self.disable_button, self.uninstall_button, self.install_zip_button, self.install_dir_button):
            controls.addWidget(button)
        outer.addLayout(controls)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        outer.addWidget(close)
        self._plugins: list[PluginInfo] = []
        self._refresh()

    def _refresh(self) -> None:
        try:
            self._plugins = self.manager.list_plugins()
        except PluginError as exc:
            QMessageBox.critical(self, "插件清单错误", str(exc))
            self._plugins = []
        self.list.clear()
        for plugin in self._plugins:
            state = "已启用（元数据）" if plugin.enabled else "已停用"
            self.list.addItem(f"{plugin.name}  ·  {state}")
        if self._plugins:
            self.list.setCurrentRow(0)
        else:
            self.details.setText("尚未安装插件。可以安装 ZIP 文件或本地插件目录。")
            self._show_details(-1)

    def _selected(self) -> PluginInfo | None:
        row = self.list.currentRow()
        return self._plugins[row] if 0 <= row < len(self._plugins) else None

    def _show_details(self, row: int) -> None:
        plugin = self._plugins[row] if 0 <= row < len(self._plugins) else None
        if plugin is None:
            self.enable_button.setEnabled(False)
            self.disable_button.setEnabled(False)
            self.uninstall_button.setEnabled(False)
            return
        state = "已启用（独立进程运行）" if plugin.enabled else "已停用"
        self.details.setText(
            f"{plugin.name}  {plugin.version}\nID：{plugin.id}\n作者：{plugin.author}\n"
            f"插件 API：{plugin.api_version}\n入口声明：{plugin.entry}\n状态：{state}\n\n"
            f"{plugin.description}\n\n来源与签名：{plugin.risk_text}\n"
            f"权限声明：{', '.join(plugin.permissions) or '无'}\n"
            f"已授权权限：{', '.join(plugin.granted_permissions) or '无'}\n\n路径：{plugin.path}"
        )
        self.enable_button.setEnabled(not plugin.enabled)
        self.disable_button.setEnabled(plugin.enabled)
        self.uninstall_button.setEnabled(plugin.source != "official")

    def _set_enabled(self, enabled: bool) -> None:
        plugin = self._selected()
        if plugin is None:
            return
        grants = plugin.granted_permissions
        if enabled:
            permission_dialog = PluginPermissionDialog(plugin, self)
            if permission_dialog.exec() != QDialog.DialogCode.Accepted:
                return
            grants = permission_dialog.selected_permissions
        try:
            self.manager.set_enabled(plugin.id, enabled, grants if enabled else None)
            self._refresh()
        except PluginError as exc:
            QMessageBox.critical(self, "插件状态更新失败", str(exc))

    def _uninstall(self) -> None:
        plugin = self._selected()
        if plugin is None:
            return
        answer = QMessageBox.question(self, "卸载插件", f"确定卸载“{plugin.name}”吗？")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.manager.uninstall(plugin.id)
            self._refresh()
        except (PluginError, OSError) as exc:
            QMessageBox.critical(self, "卸载失败", str(exc))

    def _install_zip(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(self, "选择插件 ZIP", "", "ZIP 文件 (*.zip)")
        if not filename:
            return
        self._install(lambda: self.manager.install_zip(filename))

    def _install_directory(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "选择插件目录")
        if not directory:
            return
        self._install(lambda: self.manager.install_directory(directory))

    def _install(self, operation: Callable[[], PluginInfo]) -> None:
        try:
            installed = operation()
            self._refresh()
            QMessageBox.information(
                self,
                "插件已安装",
                f"{installed.name} 已安装并保持停用。签名状态：未签名。安装过程没有执行插件代码。",
            )
        except (PluginError, OSError) as exc:
            QMessageBox.critical(self, "插件安装失败", str(exc))


class PluginPermissionDialog(QDialog):
    """Require an explicit permission selection before enabling a plugin."""

    def __init__(self, plugin: PluginInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.plugin = plugin
        self.selected_permissions: tuple[str, ...] = ()
        self.setWindowTitle("插件权限与风险")
        self.resize(560, 360)
        layout = QVBoxLayout(self)
        risk = QLabel(
            f"{plugin.name}\n\n{plugin.risk_text}\n\n"
            "启用后插件代码会以当前 Windows 用户身份运行。进程隔离仅用于通信管理，"
            "不能阻止插件读取用户文件、访问网络或启动子进程。"
        )
        risk.setWordWrap(True)
        layout.addWidget(risk)
        layout.addWidget(QLabel("选择此插件可使用的 ConfigLens 功能权限："))
        self.permission_boxes: dict[str, QCheckBox] = {}
        for permission in plugin.permissions:
            checkbox = QCheckBox(permission)
            checkbox.setChecked(permission in plugin.granted_permissions)
            self.permission_boxes[permission] = checkbox
            layout.addWidget(checkbox)
        if not plugin.permissions:
            layout.addWidget(QLabel("此插件未声明 ConfigLens 权限。"))
        self.understood = QCheckBox("我已了解插件未签名，且没有 OS 级安全隔离。")
        self.understood.setChecked(plugin.source == "official")
        if plugin.source == "community":
            layout.addWidget(self.understood)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.enable_button = buttons.addButton("启用插件", QDialogButtonBox.ButtonRole.AcceptRole)
        self.enable_button.setEnabled(plugin.source == "official")
        self.enable_button.clicked.connect(self._accept)
        self.understood.toggled.connect(lambda checked: self.enable_button.setEnabled(checked))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self) -> None:
        self.selected_permissions = tuple(
            permission for permission, checkbox in self.permission_boxes.items() if checkbox.isChecked()
        )
        self.accept()
