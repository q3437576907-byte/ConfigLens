from __future__ import annotations

import json
import zipfile

import pytest

from configlens.plugins.manager import PluginError, PluginManager, validate_manifest


def make_plugin(folder, plugin_id: str = "sample-plugin", api_version: str = "1"):
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(
        json.dumps(
            {
                "id": plugin_id,
                "name": "Sample Plugin",
                "version": "1.0.0",
                "author": "Test",
                "api_version": api_version,
                "entry": "plugin.py",
                "description": "Test fixture",
                "permissions": ["config.read"],
            }
        ),
        encoding="utf-8",
    )
    (folder / "plugin.py").write_text("raise RuntimeError('must not execute')\n", encoding="utf-8")


def test_manifest_validation(tmp_path) -> None:
    plugin_dir = tmp_path / "valid"
    make_plugin(plugin_dir)
    assert validate_manifest(plugin_dir)["id"] == "sample-plugin"

    bad_dir = tmp_path / "bad"
    make_plugin(bad_dir, plugin_id="../outside")
    with pytest.raises(PluginError, match="Plugin id"):
        validate_manifest(bad_dir)

    api_dir = tmp_path / "wrong-api"
    make_plugin(api_dir, plugin_id="wrong-api", api_version="2")
    with pytest.raises(PluginError, match="Unsupported plugin API"):
        validate_manifest(api_dir)


def test_zip_path_traversal_is_rejected(tmp_path) -> None:
    plugins = tmp_path / "plugins"
    manager = PluginManager(plugins)
    malicious = tmp_path / "malicious.zip"
    with zipfile.ZipFile(malicious, "w") as archive:
        archive.writestr("../outside.txt", "not allowed")
        archive.writestr("manifest.json", "{}")
    with pytest.raises(PluginError, match="Unsafe ZIP path"):
        manager.install_zip(malicious)
    assert not (tmp_path / "outside.txt").exists()


def test_directory_install_disable_enable_and_uninstall(tmp_path) -> None:
    source = tmp_path / "source"
    make_plugin(source)
    manager = PluginManager(tmp_path / "plugins", tmp_path / "data" / "plugin_state.json")

    installed = manager.install_directory(source)
    assert installed.id == "sample-plugin"
    assert installed.enabled is False
    manager.set_enabled(installed.id, True)
    assert manager.list_plugins()[0].enabled is True
    manager.set_enabled(installed.id, False)
    assert manager.list_plugins()[0].enabled is False
    manager.uninstall(installed.id)
    assert manager.list_plugins() == []


def test_zip_install_is_disabled_by_default(tmp_path) -> None:
    package = tmp_path / "package"
    make_plugin(package, "zip-plugin")
    archive_path = tmp_path / "plugin.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.write(package / "manifest.json", "zip-plugin/manifest.json")
        archive.write(package / "plugin.py", "zip-plugin/plugin.py")
    manager = PluginManager(tmp_path / "plugins")
    installed = manager.install_zip(archive_path)
    assert installed.id == "zip-plugin"
    assert not installed.enabled


def test_plugin_manager_does_not_execute_entry(tmp_path) -> None:
    source = tmp_path / "source"
    make_plugin(source, "not-run")
    manager = PluginManager(tmp_path / "plugins")
    manager.install_directory(source)
    assert (tmp_path / "plugins" / "not-run" / "plugin.py").is_file()
