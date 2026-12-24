"""Application entry point."""

from __future__ import annotations

import sys
import tempfile
import traceback
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QApplication, QMessageBox

from configlens.ui.main_window import MainWindow


def _install_chinese_translations(app: QApplication) -> None:
    """Load Qt's built-in Simplified Chinese strings so standard buttons (OK/Yes/No) are not English."""
    translator = QTranslator(app)
    candidates = [QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)]
    if not getattr(sys, "frozen", False):
        import PySide6

        candidates.append(str(Path(PySide6.__file__).resolve().parent / "translations"))
    for folder in candidates:
        if folder and translator.load(QLocale("zh_CN"), "qtbase", "_", folder):
            app.installTranslator(translator)
            app._qt_translator = translator  # keep a Python reference alive for the app lifetime
            return


def _report_startup_failure(exc: BaseException) -> None:
    """Write the traceback to a log file and show a readable message instead of crashing silently."""
    details = traceback.format_exc()
    log_path = Path(tempfile.gettempdir()) / "ConfigLens-startup-error.log"
    try:
        log_path.write_text(details, encoding="utf-8")
    except OSError:
        log_path = None
    message = (
        "ConfigLens 启动时遇到问题，无法完成初始化。\n\n"
        f"{type(exc).__name__}: {exc}\n\n"
        "常见原因是当前用户对数据目录没有写入权限，或程序文件被安全软件拦截。\n"
        "可以尝试：把程序复制到有写入权限的目录后重新运行，或以普通用户身份运行。"
    )
    if log_path is not None:
        message += f"\n\n详细信息已保存到：\n{log_path}"
    try:
        QMessageBox.critical(None, "ConfigLens 启动失败", message)
    except Exception:
        print(message, file=sys.stderr)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("ConfigLens")
    app.setOrganizationName("ConfigLens")
    app.setStyle("Fusion")
    _install_chinese_translations(app)
    try:
        window = MainWindow()
    except Exception as exc:  # keep a readable error on screen instead of an unhandled exception
        _report_startup_failure(exc)
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())