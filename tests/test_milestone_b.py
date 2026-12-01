"""Milestone B: live provider/theme sync, Ctrl+K, layout, HTML export, release docs."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication

from plumbdoctor.gui.main_window import MainWindow
from plumbdoctor.gui.theme import THEME_KEY, build_stylesheet
from plumbdoctor.providers import format_provider_status, load_theme_preference

REPO_ROOT = Path(__file__).resolve().parents[1]


def _window(
    tmp_path: Path,
    providers: Path,
    settings_file: Path,
    ini: Path,
    *,
    reset: bool = True,
) -> MainWindow:
    store = QSettings(str(ini), QSettings.Format.IniFormat)
    if reset:
        store.clear()
        store.setValue(THEME_KEY, "dark")
    return MainWindow(
        settings=store,
        providers_path=providers,
        settings_path=settings_file,
    )


def test_load_theme_preference_handles_valid_and_invalid_inputs(tmp_path: Path):
    missing = tmp_path / "missing.json"
    assert load_theme_preference(missing) is None

    sfile = tmp_path / "settings.json"
    sfile.write_text('{"theme": "light"}', encoding="utf-8")
    assert load_theme_preference(sfile) == "light"

    sfile.write_text('{"theme": "SYSTEM"}', encoding="utf-8")
    assert load_theme_preference(sfile) == "system"

    sfile.write_text('{"theme": "neon-purple"}', encoding="utf-8")
    assert load_theme_preference(sfile) == "dark"

    sfile.write_text("{corrupt", encoding="utf-8")
    assert load_theme_preference(sfile) == "dark"


def test_status_line_hides_pasted_secrets():
    leaked = {
        "configured": True,
        "provider": "sk-LEAK",
        "enabled": ["sk-LEAK"],
        "error": None,
    }
    assert format_provider_status(leaked) == "Not configured"
    assert "sk-LEAK" not in format_provider_status(leaked)


def test_live_watcher_reloads_providers_and_theme_on_atomic_update(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(build_stylesheet("dark"))
    home = tmp_path / "plumbnote"
    home.mkdir()
    providers = home / "providers.json"
    settings_file = home / "settings.json"
    providers.write_text(
        json.dumps(
            {
                "version": 1,
                "providers": {
                    "openai": {
                        "enabled": True,
                        "base_url": "https://api.openai.com/v1",
                        "default_model": "gpt-4o-mini",
                        "secret": "keyring",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    settings_file.write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
    window = _window(tmp_path, providers, settings_file, tmp_path / "ui.ini")
    window.show()
    app.processEvents()
    try:
        assert window._provider_label.text() == "Provider: openai"
        assert window.current_theme() == "dark"
        assert "sk-" not in window._provider_label.text()

        replacement = home / "providers.tmp.json"
        replacement.write_text(
            json.dumps(
                {
                    "version": 1,
                    "defaults": {"plumbdoctor": "groq"},
                    "providers": {
                        "groq": {
                            "enabled": True,
                            "base_url": "https://api.groq.com/openai/v1",
                            "default_model": "llama-3.3-70b-versatile",
                            "secret": "keyring",
                            "api_key": "sk-LEAK",
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        os.replace(replacement, providers)
        theme_tmp = home / "settings.tmp.json"
        theme_tmp.write_text(json.dumps({"theme": "light"}), encoding="utf-8")
        os.replace(theme_tmp, settings_file)

        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            app.processEvents()
            if (
                window._provider_label.text() == "Provider: groq"
                and window.current_theme() == "light"
            ):
                break
            time.sleep(0.05)
        if window._provider_label.text() != "Provider: groq" or window.current_theme() != "light":
            window._watcher.refresh_now()
            app.processEvents()

        assert window._provider_label.text() == "Provider: groq"
        assert window.current_theme() == "light"
        assert window.theme_preference() == "light"
        assert "sk-LEAK" not in window._provider_label.text()
        assert "api.groq.com" not in window._provider_label.text()
    finally:
        window.close()
        app.processEvents()


def test_command_palette_filters_and_runs(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    window = _window(
        tmp_path,
        tmp_path / "providers.json",
        tmp_path / "settings.json",
        tmp_path / "palette.ini",
    )
    window.show()
    app.processEvents()
    try:
        assert window._palette_action.shortcut() == QKeySequence("Ctrl+K")
        palette = window.create_command_palette()
        assert palette.list_widget.count() >= 8
        assert palette.apply_filter("go to evidence") == 1
        assert palette.run_selected() is True
        assert palette.executed_command_id == "nav.evidence"
        assert window._stack.currentIndex() == 1

        theme_palette = window.create_command_palette()
        assert theme_palette.apply_filter("toggle dark light") == 1
        previous = window.current_theme()
        assert theme_palette.run_selected() is True
        assert window.current_theme() != previous

        secrets = window.create_command_palette()
        assert secrets.apply_filter("show secrets") == 1
        assert secrets.run_selected() is True
        assert window.trace_page._show_secrets.isChecked() is True
    finally:
        window.close()
        app.processEvents()


def test_window_and_splitter_geometry_persist(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    ini = tmp_path / "layout.ini"
    window = _window(tmp_path, tmp_path / "providers.json", tmp_path / "settings.json", ini)
    window.show()
    app.processEvents()
    window.resize(1020, 740)
    window.main_splitter.setSizes([220, 800])
    window.trace_page.trace_splitter.setSizes([180, 420])
    app.processEvents()
    expected_height = window.height()
    expected_width = window.width()
    expected_main = list(window.main_splitter.sizes())
    expected_trace = list(window.trace_page.trace_splitter.sizes())
    window.close()
    app.processEvents()

    saved = QSettings(str(ini), QSettings.Format.IniFormat)
    assert saved.value("ui/windowGeometry") is not None
    assert saved.value("ui/mainSplitter") is not None
    assert saved.value("ui/traceSplitter") is not None

    restored = _window(
        tmp_path,
        tmp_path / "providers.json",
        tmp_path / "settings.json",
        ini,
        reset=False,
    )
    restored.show()
    app.processEvents()
    try:
        assert restored.height() == expected_height
        assert restored.width() == expected_width
        assert list(restored.main_splitter.sizes()) == expected_main
        assert list(restored.trace_page.trace_splitter.sizes()) == expected_trace
    finally:
        restored.close()
        app.processEvents()


def test_html_export_from_repair_page_escapes_markup(tmp_path: Path):
    app = QApplication.instance() or QApplication([])
    window = _window(
        tmp_path,
        tmp_path / "providers.json",
        tmp_path / "settings.json",
        tmp_path / "export.ini",
    )
    window.show()
    app.processEvents()
    try:
        window.repair_page._diagnosis = {
            "ok": False,
            "step_name": "<script>alert(1)</script>",
            "missing_field": "email",
            "observed_keys": [],
            "candidates": [],
        }
        html_path = tmp_path / "report.html"
        window.repair_page.export_report(str(html_path))
        text = html_path.read_text(encoding="utf-8")
        assert text.startswith("<!DOCTYPE html>")
        assert "<script>alert(1)</script>" not in text
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
        assert "sk-" not in text
    finally:
        window.close()
        app.processEvents()


def test_release_workflow_contributing_and_security_docs_present():
    release_yml = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "windows-latest" in release_yml
    assert "packaging/build.ps1" in release_yml
    assert "softprops/action-gh-release" in release_yml
    assert '"v*"' in release_yml
    assert "SkipSelftest" in release_yml
    # One-folder build: the exes need _internal/, so the whole folder ships zipped.
    assert "Compress-Archive -Path dist/plumbdoctor " in release_yml
    assert "plumbdoctor-windows-x64.zip" in release_yml
    assert "SHA256SUMS.txt" in release_yml

    contributing = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "QT_QPA_PLATFORM=offscreen" in contributing
    assert "Never push directly to `main`" in contributing

    security = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "keyring" in security
    assert "providers.json" in security
    assert "PySide6-Essentials" in security
