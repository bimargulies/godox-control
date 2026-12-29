"""The Godox LE300Bi light, over Bluetooth Mesh.

One controller owns the mesh connection and the light's tracked state. Every
method is serialized by the controller's lock, so the async calls can be made
from any thread that has a loop running.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Self

from godox_mesh_bt import GodoxController, StatusResponse, StatusTimeout

CONFIG_DIR = Path.home() / ".config" / "godox-control"
MESH_STATE = CONFIG_DIR / "mesh_state.json"

# The LE300Bi (model 00AD, LK8720 radio, C1 MCU): 2800-6500 K, 11 effects (newer
# frame), fan modes 0-4.
CCT_MIN = 2800
CCT_MAX = 6500
EFFECT_COUNT = 11
EFFECT_VERSION = 1
FAN_MODES = (0, 1, 2, 3, 4)
DEFAULT_CCT = 5600


class LightError(Exception):
    """The light could not be reached or answered."""


class GodoxLight:
    """One Godox light, driven through ``godox_mesh_bt``."""

    def __init__(self, address: str, state_path: Path | str = MESH_STATE) -> None:
        self.address = address
        self.state_path = Path(state_path)
        self._controller: GodoxController | None = None
        self._lock = asyncio.Lock()
        self._focus = False
        self._saved_brightness: float | None = None
        self._brightness = 100.0
        self._cct = DEFAULT_CCT

    # -- connection ------------------------------------------------------

    async def connect(self) -> None:
        if self._controller is not None:
            return
        if not self.state_path.exists():
            raise LightError(f"no mesh state at {self.state_path} — run 'godox-control provision' first")
        controller = GodoxController(self.address, self.state_path)
        try:
            await controller.connect()
        except Exception as exc:
            raise LightError(f"could not connect to {self.address}: {exc}") from exc
        self._controller = controller

    async def disconnect(self) -> None:
        if self._controller is None:
            return
        try:
            await self._controller.disconnect()
        finally:
            self._controller = None

    async def __aenter__(self) -> Self:
        await self.connect()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.disconnect()

    def _require(self) -> GodoxController:
        if self._controller is None:
            raise LightError("not connected")
        return self._controller

    # -- state -----------------------------------------------------------

    @property
    def focus(self) -> bool:
        return self._focus

    @property
    def brightness(self) -> float:
        return self._brightness

    @property
    def cct(self) -> int:
        return self._cct

    async def refresh(self) -> StatusResponse | None:
        """Read the light's current brightness and CCT from its status record."""
        async with self._lock:
            controller = self._require()
            try:
                resp = await controller.request_status()
            except StatusTimeout:
                return None
            self._brightness = float(resp.brightness)
            if resp.cct is not None:
                self._cct = resp.cct
            return resp

    def state(self) -> dict:
        """What the app shows: the tracked state plus the Focus flag."""
        return {
            "focus": self._focus,
            "brightness": round(self._brightness, 1),
            "cct": self._cct,
            "saved_brightness": self._saved_brightness,
        }

    # -- commands ----------------------------------------------------------

    async def power_on(self) -> None:
        async with self._lock:
            await self._require().power_on()

    async def power_off(self) -> None:
        async with self._lock:
            await self._require().power_off()

    async def set_brightness(self, percent: float) -> None:
        percent = float(percent)
        if not 0.0 <= percent <= 100.0:
            raise ValueError(f"brightness must be 0-100, got {percent!r}")
        async with self._lock:
            self._brightness = percent
            await self._require().set_params(
                brightness=percent,
                cct=self._cct,
                min_kelvin=CCT_MIN,
                max_kelvin=CCT_MAX,
            )

    async def set_cct(self, kelvin: int) -> None:
        kelvin = int(kelvin)
        if not CCT_MIN <= kelvin <= CCT_MAX:
            raise ValueError(f"cct must be {CCT_MIN}-{CCT_MAX} K, got {kelvin!r}")
        async with self._lock:
            self._cct = kelvin
            await self._require().set_params(
                brightness=self._brightness,
                cct=kelvin,
                min_kelvin=CCT_MIN,
                max_kelvin=CCT_MAX,
            )

    async def set_effect(self, symbol: int, speed: int | None = None) -> None:
        """Run an effect; ``symbol`` 0 puts the light back in colour-temperature mode."""
        symbol = int(symbol)
        if not 0 <= symbol <= EFFECT_COUNT:
            raise ValueError(f"effect must be 0-{EFFECT_COUNT}, got {symbol!r}")
        async with self._lock:
            if symbol == 0:
                # Colour-temperature mode: the F0 frame clears any running effect.
                await self._require().set_params(
                    brightness=self._brightness,
                    cct=self._cct,
                    min_kelvin=CCT_MIN,
                    max_kelvin=CCT_MAX,
                )
                return
            await self._require().set_effect(
                symbol,
                brightness=self._brightness,
                speed=speed,
                effect_version=EFFECT_VERSION,
            )

    async def set_fan(self, mode: int) -> None:
        mode = int(mode)
        if mode not in FAN_MODES:
            raise ValueError(f"fan mode must be one of {FAN_MODES}, got {mode!r}")
        async with self._lock:
            await self._require().set_fan_mode(mode)

    # -- Focus -------------------------------------------------------------

    async def focus_on(self) -> None:
        """Boost the light to 100 % for focusing, saving the level before."""
        async with self._lock:
            self._focus = True
            self._saved_brightness = self._brightness
            self._brightness = 100.0
            await self._require().set_params(
                brightness=100.0, cct=self._cct, min_kelvin=CCT_MIN, max_kelvin=CCT_MAX
            )

    async def focus_off(self) -> None:
        """Restore the level before Focus. No-op if Focus was never on."""
        async with self._lock:
            self._focus = False
            if self._saved_brightness is None:
                return
            brightness = self._saved_brightness
            self._saved_brightness = None
            self._brightness = brightness
            await self._require().set_params(
                brightness=brightness,
                cct=self._cct,
                min_kelvin=CCT_MIN,
                max_kelvin=CCT_MAX,
            )
