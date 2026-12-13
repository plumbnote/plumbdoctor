"""Keyboard-driven command palette (Ctrl+K) for PlumbDoctor."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)


@dataclass(frozen=True)
class CommandEntry:
    """One command shown in the palette."""

    id: str
    title: str
    category: str
    shortcut: str
    callback: Callable[[], None]

    def display_text(self) -> str:
        prefix = f"[{self.category}] " if self.category else ""
        suffix = f"   ({self.shortcut})" if self.shortcut else ""
        return f"{prefix}{self.title}{suffix}"

    def search_blob(self) -> str:
        return f"{self.id} {self.category} {self.title} {self.shortcut}".lower()


class CommandPaletteDialog(QDialog):
    """Filterable command list. Enter runs the highlighted command."""

    def __init__(
        self,
        commands: Sequence[CommandEntry],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._commands = list(commands)
        self._filtered: list[CommandEntry] = []
        self._executed_id: str | None = None

        self.setWindowTitle("Command palette")
        self.setObjectName("command-palette")
        self.setModal(True)
        self.resize(520, 360)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        hint = QLabel("Type to filter commands. Enter runs one. Esc closes.", self)
        hint.setProperty("role", "muted")
        layout.addWidget(hint)

        self.search_edit = QLineEdit(self)
        self.search_edit.setObjectName("command-search")
        self.search_edit.setPlaceholderText("Search commands (trace, evidence, export, theme)")
        layout.addWidget(self.search_edit)

        self.list_widget = QListWidget(self)
        self.list_widget.setObjectName("command-list")
        layout.addWidget(self.list_widget, 1)

        self.search_edit.textChanged.connect(self.apply_filter)
        self.search_edit.returnPressed.connect(self.run_selected)
        self.list_widget.itemActivated.connect(lambda _item: self.run_selected())

        self.apply_filter("")
        self.search_edit.setFocus()

    @property
    def executed_command_id(self) -> str | None:
        return self._executed_id

    def apply_filter(self, query: str) -> int:
        """Keep commands whose search text contains every whitespace-separated token."""
        tokens = [token for token in (query or "").strip().lower().split() if token]
        self._filtered = [
            cmd
            for cmd in self._commands
            if all(token in cmd.search_blob() for token in tokens)
        ]
        self.list_widget.clear()
        for cmd in self._filtered:
            item = QListWidgetItem(cmd.display_text())
            item.setData(Qt.ItemDataRole.UserRole, cmd.id)
            self.list_widget.addItem(item)
        if self._filtered:
            self.list_widget.setCurrentRow(0)
        return len(self._filtered)

    def run_selected(self) -> bool:
        """Run the highlighted command and close the dialog."""
        row = self.list_widget.currentRow()
        if row < 0 or row >= len(self._filtered):
            return False
        cmd = self._filtered[row]
        self._executed_id = cmd.id
        self.accept()
        cmd.callback()
        return True

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        count = self.list_widget.count()
        if key == Qt.Key.Key_Down and count > 0:
            self.list_widget.setCurrentRow((self.list_widget.currentRow() + 1) % count)
            event.accept()
            return
        if key == Qt.Key.Key_Up and count > 0:
            self.list_widget.setCurrentRow((self.list_widget.currentRow() - 1) % count)
            event.accept()
            return
        super().keyPressEvent(event)
