"""What the window shows for the light, and its save file. No Qt here."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

CONFIG_DIR = Path.home() / ".config" / "godox-control"
SETTING_FILE = CONFIG_DIR / "light.yaml"

CCT_MIN = 2800
CCT_MAX = 6500
EFFECT_COUNT = 11
FAN_MODES = (0, 1, 2, 3, 4)


@dataclass
class LightState:
    brightness: float = 100.0
    cct: int = 5600
    effect: int = 0
    fan: int = 0

    def __post_init__(self) -> None:
        if not 0.0 <= self.brightness <= 100.0:
            raise ValueError(f"brightness must be 0-100, got {self.brightness!r}")
        if not CCT_MIN <= self.cct <= CCT_MAX:
            raise ValueError(f"cct must be {CCT_MIN}-{CCT_MAX} K, got {self.cct!r}")
        if not 0 <= self.effect <= EFFECT_COUNT:
            raise ValueError(f"effect must be 0-{EFFECT_COUNT}, got {self.effect!r}")
        if self.fan not in FAN_MODES:
            raise ValueError(f"fan mode must be one of {FAN_MODES}, got {self.fan!r}")


def dump(state: LightState) -> str:
    return yaml.safe_dump(
        {
            "light": {
                "brightness": round(state.brightness, 1),
                "cct": state.cct,
                "effect": state.effect,
                "fan": state.fan,
            }
        },
        sort_keys=True,
    )


def load(text: str) -> LightState:
    data = yaml.safe_load(text) or {}
    light = (data.get("light")) or {}
    return LightState(
        brightness=float(light.get("brightness", 100.0)),
        cct=int(light.get("cct", 5600)),
        effect=int(light.get("effect", 0)),
        fan=int(light.get("fan", 0)),
    )


def save(state: LightState, path: Path = SETTING_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump(state))


def load_file(path: Path = SETTING_FILE) -> LightState:
    try:
        return load(path.read_text())
    except (OSError, ValueError, yaml.YAMLError):
        return LightState()
