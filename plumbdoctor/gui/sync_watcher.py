"""Live file-watcher for PlumbCenter providers.json and settings.json."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from plumbdoctor.providers import (
    default_settings_path,
    format_provider_status,
    load_theme_preference,
    sync_providers,
)


class PlumbnoteSyncWatcher(QObject):
    """Watch ~/.plumbnote and reload when PlumbCenter replaces the files."""

    providersUpdated = Signal(dict)
    themeUpdated = Signal(str)

    def __init__(
        self,
        providers_path: str | Path | None = None,
        settings_path: str | Path | None = None,
        *,
        debounce_ms: int = 100,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        if providers_path is None:
            settings_default = default_settings_path()
            self.providers_path = settings_default.parent / "providers.json"
        else:
            self.providers_path = Path(providers_path)
        self.settings_path = (
            Path(settings_path) if settings_path is not None else default_settings_path()
        )
        self._last_status: str | None = None
        self._last_theme: str | None = None

        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._schedule_reload)
        self._watcher.directoryChanged.connect(self._schedule_reload)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(max(10, int(debounce_ms)))
        self._debounce.timeout.connect(self.refresh_now)
        self._register_paths()

    def _register_paths(self) -> None:
        # Watch the parent directory only. Watching the file itself holds a
        # Windows handle that blocks PlumbCenter's atomic os.replace. When the
        # folder does not exist yet, watch its nearest existing ancestor so its
        # creation is noticed; the next reload then watches the folder itself.
        watched_dirs = set(self._watcher.directories())
        for target in (self.providers_path, self.settings_path):
            parent_dir = target.parent
            while not parent_dir.is_dir() and parent_dir != parent_dir.parent:
                parent_dir = parent_dir.parent
            if parent_dir.is_dir():
                parent_str = str(parent_dir)
                if parent_str not in watched_dirs:
                    self._watcher.addPath(parent_str)
                    watched_dirs.add(parent_str)

    def _schedule_reload(self, _changed_path: str = "") -> None:
        self._register_paths()
        self._debounce.start()

    def refresh_now(self) -> None:
        """Reload both files. Emits only when the visible status or theme changes."""
        self._register_paths()
        try:
            summary = sync_providers(home=str(self.providers_path.parent))
        except Exception:
            summary = {
                "configured": False,
                "provider": None,
                "enabled": [],
                "error": "not configured",
            }
        status = format_provider_status(summary)
        if status != self._last_status:
            self._last_status = status
            self.providersUpdated.emit(summary)

        try:
            theme = load_theme_preference(self.settings_path)
        except Exception:
            theme = "dark"
        if theme is not None and theme != self._last_theme:
            self._last_theme = theme
            self.themeUpdated.emit(theme)

    def stop(self) -> None:
        self._debounce.stop()
        files = self._watcher.files()
        if files:
            self._watcher.removePaths(files)
        dirs = self._watcher.directories()
        if dirs:
            self._watcher.removePaths(dirs)
