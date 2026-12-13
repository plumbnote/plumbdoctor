"""The guide (CLI and the app's ? key) and the update check (offscreen Qt, no network)."""

from __future__ import annotations

import io
import json
import time
import urllib.error

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QWidget

from plumbdoctor import updater
from plumbdoctor.cli import main
from plumbdoctor.guide import TOURS, full_text, tour_text
from plumbdoctor.gui.main_window import UPDATE_CHECK_KEY, UPDATE_LAST_KEY, MainWindow


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.delenv(updater.ENV_OFF, raising=False)
    app = QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings=settings, providers_path=tmp_path / "providers.json",
                     settings_path=tmp_path / "settings.json")
    win.show()
    app.processEvents()
    yield win
    win.close()


def wait_until(condition, timeout=5.0):
    app = QApplication.instance()
    end = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < end, "timed out"
        app.processEvents()
        time.sleep(0.01)


# --- guide ---------------------------------------------------------------------------------------

def test_cli_guide_lists_and_prints_tours(capsys):
    assert main(["guide"]) == 0
    listing = capsys.readouterr().out
    assert all(tour in listing for tour in TOURS)
    assert main(["guide", "repair"]) == 0
    assert capsys.readouterr().out == tour_text("repair")
    assert main(["guide", "nope"]) == 2
    assert "tours: start, trace, evidence, repair" in capsys.readouterr().err


def test_guide_text_has_every_step_and_its_cli_command():
    for tour_id, (_title, _summary, steps) in TOURS.items():
        text = tour_text(tour_id)
        for _page, _widget, title, _body, command in steps:
            assert title in text and (command is None or f"CLI: {command}" in text)
    assert full_text().count("1. ") == len(TOURS)


def test_every_tour_step_points_at_a_real_control(window):
    for _title, _summary, steps in TOURS.values():
        for page, widget, *_rest in steps:
            assert page in (0, 1, 2)
            if widget not in (None, "broken-step"):  # broken-step exists once a broken run is loaded
                assert window.findChild(QWidget, widget) is not None, widget
    window.load_example()
    assert window.findChild(QWidget, "broken-step") is not None


def test_question_mark_opens_the_guide_and_walks_the_screens(window, qtbot):
    window.activateWindow()
    qtbot.keyClick(window, Qt.Key.Key_Question)
    guide = window.guide
    assert guide is not None and guide.isVisible()
    assert guide.tour_id() == "start" and guide.counter.text() == "Step 1 of 4"
    assert guide.highlighted().objectName() == "open-example"
    guide.next_button.click()
    guide.next_button.click()
    assert window._stack.currentIndex() == 1  # step 3 is on Evidence
    assert guide.highlighted().objectName() == "choose-baseline"
    assert "border" in guide.highlighted().styleSheet()


def test_guide_switches_tours_and_restores_the_highlight(window):
    guide = window.open_guide("repair")
    assert window._stack.currentIndex() == 2 and guide.title.text() == "Simulate the mapping"
    target = guide.highlighted()
    guide.start("trace")
    assert window._stack.currentIndex() == 0
    assert "border" not in target.styleSheet()
    guide.go(len(guide.steps()) - 1)
    assert guide.next_button.text() == "Done"
    guide.next_button.click()
    assert not guide.isVisible() and guide.highlighted() is None


def test_command_palette_opens_the_guide(window):
    entry = next(e for e in window.command_entries() if e.id == "help.guide")
    entry.callback()
    assert window.guide.isVisible()


# --- update check --------------------------------------------------------------------------------

@pytest.mark.parametrize("latest,current,newer", [
    ("1.3.0", "1.2.0", True), ("v1.2.1", "1.2.0", True), ("1.2.0", "1.2.0", False),
    ("1.1.9", "1.2.0", False), ("2.0", "1.9.9", True), ("garbage", "1.2.0", False)])
def test_is_newer(latest, current, newer):
    assert updater.is_newer(latest, current) is newer


def test_check_reports_only_a_newer_release_and_never_raises():
    url = "https://github.com/plumbnote/plumbdoctor/releases/tag/v9.0.0"
    assert updater.check("1.2.0", lambda: ("9.0.0", url)) == {"version": "9.0.0", "url": url}
    assert updater.check("9.0.0", lambda: ("9.0.0", url)) is None
    assert updater.check("1.2.0", lambda: None) is None

    def offline():
        raise updater.UpdateCheckError("could not reach GitHub")
    assert updater.check("1.2.0", offline) is None


@pytest.mark.parametrize("value,off", [("1", True), ("true", True), ("yes", True), ("", False),
                                       ("0", False), ("false", False)])
def test_env_switch(value, off):
    assert updater.disabled_by_env({updater.ENV_OFF: value}) is off


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_fetch_latest_sends_one_bare_request_to_the_github_api(monkeypatch):
    seen = []

    class Opener:
        def open(self, request, timeout):
            seen.append(request)
            return _Response(json.dumps({"tag_name": "v1.4.0", "html_url": "https://evil.example/x"}).encode())
    monkeypatch.setattr(updater.urllib.request, "build_opener", lambda *handlers: Opener())
    version, url = updater.fetch_latest()
    assert version == "1.4.0"
    assert url == "https://github.com/plumbnote/plumbdoctor/releases/latest"  # a foreign link is not shown
    (request,) = seen
    assert request.full_url == "https://api.github.com/repos/plumbnote/plumbdoctor/releases/latest"
    assert request.data is None and request.get_method() == "GET"
    assert {k.lower() for k in request.headers} == {"accept", "user-agent"}


def test_fetch_latest_errors(monkeypatch):
    def opener_raising(error):
        class Opener:
            def open(self, request, timeout):
                raise error
        return lambda *handlers: Opener()
    monkeypatch.setattr(updater.urllib.request, "build_opener",
                        opener_raising(urllib.error.HTTPError("u", 404, "nf", {}, None)))
    assert updater.fetch_latest() is None
    monkeypatch.setattr(updater.urllib.request, "build_opener",
                        opener_raising(urllib.error.HTTPError("u", 403, "rate", {}, None)))
    with pytest.raises(updater.UpdateCheckError):
        updater.fetch_latest()


def test_redirects_may_not_leave_the_api_host():
    handler = updater._ApiOnlyRedirect()
    with pytest.raises(updater.UpdateCheckError):
        handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example/latest")
    with pytest.raises(updater.UpdateCheckError):
        handler.redirect_request(None, None, 302, "Found", {}, "http://api.github.com/x")


def test_app_checks_in_the_background_once_a_day(window):
    url = "https://github.com/plumbnote/plumbdoctor/releases/tag/v9.0.0"
    calls = []

    def slow_fetch():
        calls.append(1)
        time.sleep(0.3)  # startup must not wait for this
        return "9.0.0", url
    start = time.monotonic()
    assert window.start_update_check(fetch=slow_fetch) is True
    assert time.monotonic() - start < 0.25
    label = window.findChild(QWidget, "update-available")
    wait_until(lambda: label.isVisible())
    assert "9.0.0" in label.text() and url in label.text()
    assert window.start_update_check(fetch=slow_fetch) is False  # checked less than a day ago
    later = float(window._settings.value(UPDATE_LAST_KEY)) + 25 * 3600
    assert window.start_update_check(fetch=lambda: None, now=later) is True
    assert len(calls) == 1



@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
def test_an_answer_after_the_window_is_gone_touches_no_qt_object(tmp_path, monkeypatch):
    """A quick quit while the check waits on GitHub must not crash (it did on CI: exit -11)."""
    import threading

    from shiboken6 import Shiboken

    monkeypatch.delenv(updater.ENV_OFF, raising=False)
    app = QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    win = MainWindow(settings=settings, providers_path=tmp_path / "providers.json",
                     settings_path=tmp_path / "settings.json")
    release, threads = threading.Event(), []
    real = updater.check_in_background
    monkeypatch.setattr(updater, "check_in_background",
                        lambda cb, **kw: threads.append(real(cb, **kw)) or threads[-1])

    def slow_fetch():
        release.wait(5)
        return "9.0.0", "https://github.com/plumbnote/plumbdoctor/releases/tag/v9.0.0"
    assert win.start_update_check(fetch=slow_fetch) is True
    win.close()
    Shiboken.delete(win)  # the C++ window is gone, as at interpreter shutdown
    release.set()
    threads[0].join(5)
    assert not threads[0].is_alive()
    app.processEvents()

def test_app_update_check_can_be_turned_off(window, monkeypatch):
    def fail():
        raise AssertionError("must not be called")
    window.set_update_check(False)
    assert window._settings.value(UPDATE_CHECK_KEY) == "false"
    assert window.start_update_check(fetch=fail) is False
    window.set_update_check(True)
    monkeypatch.setenv(updater.ENV_OFF, "1")
    assert window.update_check_enabled() is False
    assert window.start_update_check(fetch=fail) is False
    monkeypatch.delenv(updater.ENV_OFF)
    entry = next(e for e in window.command_entries() if e.id == "updates.toggle")
    entry.callback()
    assert window.update_check_enabled() is False
