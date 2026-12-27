"""Atomic, UTF-8 configuration file writes."""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

DEFAULT_NEWLINE = "\n"
_REPLACE_RETRY_DELAYS = (0.02, 0.05, 0.1, 0.2, 0.3)


def _replace_with_retry(source: Path, destination: Path) -> None:
    """Replace atomically, retrying briefly on transient Windows sharing violations."""
    for attempt in range(len(_REPLACE_RETRY_DELAYS) + 1):
        try:
            os.replace(source, destination)
            return
        except PermissionError:
            if attempt == len(_REPLACE_RETRY_DELAYS):
                raise
            time.sleep(_REPLACE_RETRY_DELAYS[attempt])


def detect_newline_style(text: str) -> str:
    """Return the dominant line ending used by text ("\\r\\n" or "\\n"); defaults to LF."""
    crlf_count = text.count("\r\n")
    lf_only_count = text.count("\n") - crlf_count
    return "\r\n" if crlf_count > lf_only_count else DEFAULT_NEWLINE


def atomic_write_text(path: str | Path, text: str, encoding: str = "utf-8", newline: str = DEFAULT_NEWLINE) -> None:
    """Write to a sibling temporary file and replace the destination atomically.

    ``newline`` preserves the original file's line-ending style; the input text is normalized to LF first
    so already-converted text never ends up with doubled carriage returns.
    """
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    original_mode: int | None = None
    if destination.exists():
        original_mode = destination.stat().st_mode

    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding=encoding,
            newline=newline,
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as temp_file:
            temp_path = Path(temp_file.name)
            temp_file.write(normalized)
            temp_file.flush()
            os.fsync(temp_file.fileno())
        if original_mode is not None:
            os.chmod(temp_path, original_mode)
        _replace_with_retry(temp_path, destination)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()
