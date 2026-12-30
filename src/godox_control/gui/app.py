"""The window: one light, a brightness slider, a CCT control, effects and fan, and a Focus button."""

import argparse
import asyncio
import sys
import time
from pathlib import Path

from godox_mesh_bt.scanner import is_mesh_node, scan
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..light import (
    CCT_MAX,
    CCT_MIN,
    EFFECT_NAMES,
    FAN_MODES,
    FAN_NAMES,
    GodoxLight,
    LightError,
)
from ..socket import FocusServer
from . import model

CONFIG_DIR = Path.home() / ".config" / "godox-control"
FOCUS_SOCKET = CONFIG_DIR / "control.sock"  # the camera capture app asks for Focus here
STYLE = "QPushButton:checked { background: #3478f6; color: white; }"


def _segment(text: str, width: int) -> QPushButton:
    button = QPushButton(text)
    button.setCheckable(True)
    button.setFixedSize(width, 24)
    button.setStyleSheet(STYLE)
    return button


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Godox LE300Bi")
        self.setMinimumWidth(460)
        self.light = GodoxLight("")  # the address is set on start
        self.state = model.load_file()
        self.focus_boosted = False  # Focus is on (the light is at 100 % for it)
        self.standby_on = False  # Standby is on (the light is at 0 % for it)
        self._closing = False
        self._refresh_timer: QTimer | None = None
        self._last_write_at = 0.0
        self.focus_server: FocusServer | None = None
        self._write_generation = 0
        self._build()
        self._refresh()

    # -- build --------------------------------------------------------------

    def _build(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        self.status_label = QLabel("not connected")
        self.status_label.setStyleSheet("color: gray;")
        layout.addWidget(self.status_label)

        # Brightness
        brightness_box = QGroupBox("Brightness")
        brightness_layout = QHBoxLayout(brightness_box)
        self.brightness_slider = QSlider(Qt.Orientation.Horizontal)
        self.brightness_slider.setRange(0, 100)
        self.brightness_slider.setValue(round(self.state.brightness))
        self.brightness_label = QLabel(f"{self.brightness_slider.value()}%")
        self.brightness_label.setFixedWidth(40)
        self.brightness_slider.valueChanged.connect(self._brightness_changed)
        brightness_layout.addWidget(self.brightness_slider, 1)
        brightness_layout.addWidget(self.brightness_label)
        layout.addWidget(brightness_box)

        # CCT
        cct_box = QGroupBox("Color temperature")
        cct_layout = QHBoxLayout(cct_box)
        self.cct_slider = QSlider(Qt.Orientation.Horizontal)
        self.cct_slider.setRange(CCT_MIN, CCT_MAX)
        self.cct_slider.setSingleStep(100)
        self.cct_slider.setValue(self.state.cct)
        self.cct_label = QLabel(f"{self.cct_slider.value()} K")
        self.cct_label.setFixedWidth(64)
        self.cct_slider.valueChanged.connect(self._cct_changed)
        cct_layout.addWidget(self.cct_slider, 1)
        cct_layout.addWidget(self.cct_label)
        layout.addWidget(cct_box)

        # Effects
        effect_box = QGroupBox("Effects")
        effect_layout = QHBoxLayout(effect_box)
        effect_layout.setContentsMargins(6, 6, 6, 6)
        self.effect_group = QButtonGroup(self)
        self.effect_buttons: dict[int, QPushButton] = {}
        for symbol in (0, *EFFECT_NAMES):
            text = "Off" if symbol == 0 else str(symbol)
            button = _segment(text, 34)
            button.setToolTip(
                "Colour temperature" if symbol == 0 else EFFECT_NAMES[symbol]
            )
            self.effect_group.addButton(button)
            button.clicked.connect(
                lambda _checked=False, s=symbol: self._effect_changed(s)
            )
            effect_layout.addWidget(button)
            self.effect_buttons[symbol] = button
        effect_layout.addStretch(1)
        layout.addWidget(effect_box)

        # Fan
        fan_box = QGroupBox("Fan")
        fan_layout = QHBoxLayout(fan_box)
        fan_layout.setContentsMargins(6, 6, 6, 6)
        self.fan_group = QButtonGroup(self)
        self.fan_buttons: dict[int, QPushButton] = {}
        for mode in FAN_MODES:
            button = _segment(str(mode), 34)
            button.setToolTip(FAN_NAMES[mode])
            self.fan_group.addButton(button)
            button.clicked.connect(lambda _checked=False, m=mode: self._fan_changed(m))
            fan_layout.addWidget(button)
            self.fan_buttons[mode] = button
        fan_layout.addStretch(1)
        layout.addWidget(fan_box)

        # Focus + standby row
        row = QHBoxLayout()
        self.focus_button = QPushButton("Focus (100 %)")
        self.focus_button.setMinimumHeight(44)
        self.focus_button.setStyleSheet(
            "background: #3478f6; color: white; font-weight: bold;"
        )
        self.focus_button.clicked.connect(self._toggle_focus)
        self.standby_button = QPushButton("Standby")
        self.standby_button.setMinimumHeight(44)
        self.standby_button.clicked.connect(self._toggle_standby)
        row.addWidget(self.focus_button, 2)
        row.addWidget(self.standby_button, 1)
        layout.addLayout(row)

        # Status line
        self.line_label = QLabel("")
        self.line_label.setStyleSheet("color: #555;")
        layout.addWidget(self.line_label)

        self._menu()

    def _menu(self) -> None:
        menu = self.menuBar().addMenu("&File")
        save = QAction("Save", self)
        save.triggered.connect(self._save)
        menu.addAction(save)
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.close)
        menu.addAction(quit_action)

    def _refresh(self) -> None:
        # The window shows what the light is actually doing.
        self.state.brightness = self.light.brightness
        self.state.cct = self.light.cct
        self.brightness_slider.blockSignals(True)
        self.brightness_slider.setValue(round(self.state.brightness))
        self.brightness_slider.blockSignals(False)
        self.brightness_label.setText(f"{self.brightness_slider.value()}%")
        self.cct_slider.blockSignals(True)
        self.cct_slider.setValue(self.state.cct)
        self.cct_slider.blockSignals(False)
        self.cct_label.setText(f"{self.cct_slider.value()} K")
        for symbol, button in self.effect_buttons.items():
            button.setChecked(symbol == self.state.effect)
        for mode, button in self.fan_buttons.items():
            button.setChecked(mode == self.state.fan)

    # -- startup -------------------------------------------------------------

    async def start(self, address: str) -> None:
        self.light.address = address
        try:
            await self.light.connect()
        except LightError as exc:
            self._set_status(f"not connected: {exc}", ok=False)
            return
        self._set_status("connected", ok=True)
        try:
            resp = await self.light.refresh()
        except LightError as exc:
            self._set_status(f"not connected: {exc}", ok=False)
            return
        if resp is not None:
            self.state.brightness = self.light.brightness
            self.state.cct = self.light.cct
        self._start_refresh_timer()
        self._refresh()
        self._say("connected" if resp is not None else "connected (state unknown)")

    def _start_refresh_timer(self) -> None:
        """Poll the light so the window shows what the light is actually doing."""
        timer = QTimer(self)
        timer.setInterval(2000)
        timer.timeout.connect(self._poll_state)
        timer.start()
        self._refresh_timer = timer

    def _poll_state(self) -> None:
        if self._closing:
            return
        asyncio.ensure_future(self._poll_state_async())

    async def _poll_state_async(self) -> None:
        tracked = self.light.brightness
        try:
            resp = await self.light.refresh()
        except LightError:
            self._set_status("not connected", ok=False)
            return
        if resp is None:
            return
        actual = round(resp.brightness, 1)
        # The light was changed by hand (not via the window): the Focus/Standby
        # flags are stale and must follow the light.
        if abs(actual - tracked) > 1.0 and time.monotonic() - self._last_write_at > 2.5:
            self.light.sync_flags(actual)
            self.focus_boosted = self.light.focus
            self.standby_on = self.light.standby
            self.focus_button.setText(
                "Back to normal" if self.focus_boosted else "Focus (100 %)"
            )
            self.standby_button.setText("Resume" if self.standby_on else "Standby")
        self.state.brightness = self.light.brightness
        self.state.cct = self.light.cct
        self._refresh()

    # -- Focus server (the camera app talks to this) --------------------------

    async def start_focus_server(self, path: Path = FOCUS_SOCKET) -> None:
        server = FocusServer(path, self._focus_handler, self._state_handler)
        if await server.start():
            self.focus_server = server
        else:
            self._say("another Godox window is already taking Focus requests")

    async def _focus_handler(self, on: bool) -> tuple[bool, str]:
        self._last_write_at = time.monotonic()
        if on:
            try:
                await self.light.focus_on()
            except LightError as exc:
                return False, str(exc)
            self.focus_boosted = True
            self.standby_on = False
            self.standby_button.setText("Standby")
            self._refresh()
            self.focus_button.setText("Back to normal")
            return True, "Focus on: the light is at 100 %"
        try:
            await self.light.focus_off()
        except LightError as exc:
            return False, str(exc)
        self.focus_boosted = False
        self._refresh()
        self.focus_button.setText("Focus (100 %)")
        return True, "Focus off"

    async def _state_handler(self) -> dict:
        try:
            await self.light.refresh()
        except LightError:
            pass
        return self.light.state()

    # -- UI actions ------------------------------------------------------------

    def _say(self, text: str) -> None:
        self.line_label.setText(text)

    def _set_status(self, text: str, ok: bool) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet("color: #1a7f37;" if ok else "color: #b02e2e;")

    def _toggle_focus(self) -> None:
        asyncio.ensure_future(self._toggle_focus_async())

    async def _toggle_focus_async(self) -> None:
        self._last_write_at = time.monotonic()
        try:
            if self.focus_boosted:
                await self.light.focus_off()
                self.focus_boosted = False
                self.focus_button.setText("Focus (100 %)")
                self._say("Focus off")
            else:
                await self.light.focus_on()
                self.focus_boosted = True
                self.standby_on = False
                self.standby_button.setText("Standby")
                self.focus_button.setText("Back to normal")
                self._say("Focus on: the light is at 100 %")
        except LightError as exc:
            self._set_status(f"focus failed: {exc}", ok=False)
            return
        self._refresh()

    def _toggle_standby(self) -> None:
        asyncio.ensure_future(self._standby())

    async def _standby(self) -> None:
        self._last_write_at = time.monotonic()
        try:
            if self.standby_on:
                await self.light.standby_off()
                self.standby_on = False
                self.standby_button.setText("Standby")
                self._say("light back on")
            else:
                await self.light.standby_on()
                self.standby_on = True
                self.standby_button.setText("Resume")
                self._say("standby: light off, fan on")
        except LightError as exc:
            self._set_status(f"standby failed: {exc}", ok=False)
            return
        self._refresh()

    def _brightness_changed(self, value: int) -> None:
        self.brightness_label.setText(f"{value}%")
        self.state.brightness = float(value)
        self._schedule_write()

    def _cct_changed(self, value: int) -> None:
        self.cct_label.setText(f"{value} K")
        self.state.cct = value
        self._schedule_write()

    def _effect_changed(self, symbol: int) -> None:
        self.state.effect = symbol
        for s, button in self.effect_buttons.items():
            button.setChecked(s == symbol)
        self._schedule_write()

    def _fan_changed(self, mode: int) -> None:
        self.state.fan = mode
        for m, button in self.fan_buttons.items():
            button.setChecked(m == mode)
        self._schedule_write()

    def _schedule_write(self) -> None:
        # Coalesce slider writes: only the latest value goes to the light.
        self._write_generation += 1
        self._last_write_at = time.monotonic()
        generation = self._write_generation
        QTimer.singleShot(150, lambda: self._write_now(generation))

    def _write_now(self, generation: int) -> None:
        if generation != self._write_generation:
            return
        asyncio.ensure_future(self._write())

    async def _write(self) -> None:
        try:
            if self.state.effect == 0:
                await self.light.set_brightness(self.state.brightness)
                await self.light.set_cct(self.state.cct)
            else:
                await self.light.set_effect(self.state.effect)
            await self.light.set_fan(self.state.fan)
        except LightError as exc:
            self._set_status(f"not connected: {exc}", ok=False)
            return
        except ValueError as exc:
            self._say(str(exc))
            return
        self._say(f"{self.state.brightness:.0f}%, {self.state.cct} K")

    # -- menus / quit -------------------------------------------------------------

    def _save(self) -> None:
        try:
            model.save(self.state)
        except OSError as exc:
            QMessageBox.warning(self, "Save failed", str(exc))
            return
        self._say("saved")

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._closing:
            event.accept()
            return
        event.ignore()
        self._closing = True
        if self._refresh_timer is not None:
            self._refresh_timer.stop()

        async def shutdown() -> None:
            # Undo Focus first, so standby leaves boost as the user had it.
            if self.focus_server is not None:
                await self.focus_server.close()
            try:
                if self.focus_boosted:
                    await self.light.focus_off()
            except LightError:
                pass
            try:
                if self.standby_on:
                    await self.light.standby_off()
            except LightError:
                pass
            try:
                await self.light.disconnect()
            finally:
                self.close()

        asyncio.ensure_future(shutdown())


def _name_mac_app(name: str) -> None:
    """Make the macOS menu bar and Dock say ``name`` instead of "Python"."""
    try:
        from Foundation import NSBundle
    except ImportError:
        return
    info = NSBundle.mainBundle().infoDictionary()
    info["CFBundleName"] = name


async def _pick_address(requested: str | None) -> str | None:
    if requested:
        return requested
    devices = await scan(timeout=5.0)
    godox = [d for d in devices if is_mesh_node(d)]
    if len(godox) == 1:
        return godox[0].address
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Control a Godox LE300Bi window.")
    parser.add_argument("--address", help="BLE address (skip the scan if provided)")
    args = parser.parse_args()

    import qasync

    _name_mac_app("Godox")
    app = QApplication(sys.argv)
    app.setApplicationName("Godox")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.png"))))
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)
    stop = asyncio.Event()
    app.aboutToQuit.connect(stop.set)
    window = MainWindow()
    window.show()
    asyncio.ensure_future(window.start_focus_server())

    async def _start() -> None:
        address = await _pick_address(args.address)
        if not address:
            window._set_status("no Godox light found in range", ok=False)
            return
        await window.start(address)

    asyncio.ensure_future(_start())
    with loop:
        loop.run_until_complete(stop.wait())
