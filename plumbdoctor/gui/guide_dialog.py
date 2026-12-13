"""The in-app guide: press ? (or F1) for step-by-step tours of the Trace, Evidence and Repair screens."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from plumbdoctor.guide import TOURS

# Scoped to the object name so the outline does not cascade into the target's child widgets.
_HIGHLIGHT = "#{name} {{ border: 2px solid #79ccf3; border-radius: 4px; }}"


class GuideDialog(QDialog):
    """A small non-modal window that walks through one tour: it switches the main window to the
    step's screen and outlines the control the step talks about."""

    def __init__(self, window, parent: QWidget | None = None) -> None:
        super().__init__(parent or window)
        self.setObjectName("guide-dialog")
        self.setWindowTitle("PlumbDoctor guide")
        self.setModal(False)
        self.resize(440, 260)
        self._window = window
        self._step = 0
        self._target: QWidget | None = None
        self._target_style = ""

        self.tour_picker = QComboBox()
        self.tour_picker.setObjectName("guide-tour")
        for tour_id, (title, _summary, _steps) in TOURS.items():
            self.tour_picker.addItem(title, tour_id)
        self.tour_picker.currentIndexChanged.connect(lambda _i: self.start(self.tour_id()))

        self.counter = QLabel()
        self.counter.setObjectName("guide-counter")
        self.title = QLabel()
        self.title.setObjectName("guide-title")
        self.title.setStyleSheet("font-weight: 600; font-size: 15px;")
        self.text = QLabel()
        self.text.setObjectName("guide-text")
        self.text.setWordWrap(True)
        self.command = QLabel()
        self.command.setObjectName("guide-command")
        self.command.setWordWrap(True)

        self.back_button = QPushButton("Back")
        self.back_button.clicked.connect(lambda: self.go(self._step - 1))
        self.next_button = QPushButton("Next")
        self.next_button.setObjectName("guide-next")
        self.next_button.setDefault(True)
        self.next_button.clicked.connect(self._next)

        buttons = QHBoxLayout()
        buttons.addWidget(self.counter)
        buttons.addStretch()
        buttons.addWidget(self.back_button)
        buttons.addWidget(self.next_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.tour_picker)
        layout.addWidget(self.title)
        layout.addWidget(self.text, 1)
        layout.addWidget(self.command)
        layout.addLayout(buttons)
        self.start(self.tour_id())

    def tour_id(self) -> str:
        return self.tour_picker.currentData()

    def steps(self) -> list:
        return TOURS[self.tour_id()][2]

    def start(self, tour_id: str) -> None:
        index = self.tour_picker.findData(tour_id)
        if index != self.tour_picker.currentIndex():
            self.tour_picker.setCurrentIndex(index)  # calls start again through the signal
            return
        self.go(0)

    def go(self, step: int) -> None:
        steps = self.steps()
        self._step = max(0, min(step, len(steps) - 1))
        page, target, title, text, command = steps[self._step]
        self.counter.setText(f"Step {self._step + 1} of {len(steps)}")
        self.title.setText(title)
        self.text.setText(text)
        self.command.setText(f"CLI: {command}" if command else "")
        self.back_button.setEnabled(self._step > 0)
        self.next_button.setText("Done" if self._step == len(steps) - 1 else "Next")
        self._window.show_page(page)
        self._highlight(self._window.findChild(QWidget, target) if target else None)

    def _next(self) -> None:
        if self._step == len(self.steps()) - 1:
            self.close()
        else:
            self.go(self._step + 1)

    def highlighted(self) -> QWidget | None:
        return self._target

    def _highlight(self, widget: QWidget | None) -> None:
        if self._target is not None:
            self._target.setStyleSheet(self._target_style)
        self._target = widget
        if widget is not None:
            self._target_style = widget.styleSheet()
            widget.setStyleSheet(self._target_style + _HIGHLIGHT.format(name=widget.objectName()))

    def done(self, result: int) -> None:
        self._highlight(None)
        super().done(result)
