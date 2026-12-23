"""Worker entry point; imported plugin code runs only in this child process."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import importlib.util
import sys
from pathlib import Path
from typing import Any


def _load_plugin(plugin_root: Path) -> tuple[Any, dict[str, Any]]:
    # Isolated Python does not trust user site-packages or environment import paths.
    source_root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(source_root))
    from configlens.plugins.manager import validate_manifest

    manifest = validate_manifest(plugin_root)
    entry = (plugin_root / manifest["entry"]).resolve()
    module_spec = importlib.util.spec_from_file_location(f"configlens_worker_{manifest['id'].replace('-', '_')}", entry)
    if module_spec is None or module_spec.loader is None:
        raise RuntimeError("Plugin entry point cannot be loaded")
    module = importlib.util.module_from_spec(module_spec)
    # Dataclasses and some other standard-library decorators inspect the module
    # registry while the entry point is being executed.
    sys.modules[module_spec.name] = module
    # The stdout stream is reserved for JSON-RPC. Route plugin import output to
    # stderr so a stray print cannot corrupt the protocol.
    with redirect_stdout(sys.stderr):
        module_spec.loader.exec_module(module)
        factory = getattr(module, "create_plugin", None)
        if not callable(factory):
            raise RuntimeError("Plugin entry point does not provide create_plugin")
        plugin = factory(manifest)
    return plugin, manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--plugin-root", required=True)
    args = parser.parse_args(argv)
    try:
        root = Path(args.plugin_root).resolve()
        plugin, manifest = _load_plugin(root)
        from configlens.plugins.rpc import PluginRPCServer

        return PluginRPCServer(plugin, manifest).run_stdio()
    except Exception as exc:
        # Exception details and plugin output never go on protocol stdout.
        sys.stderr.write(f"ConfigLens worker startup failed ({type(exc).__name__}).\n")
        sys.stderr.flush()
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
