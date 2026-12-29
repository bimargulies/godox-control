"""The light controller: focus save/restore, standby, tracked state, error handling."""

import unittest
from unittest.mock import AsyncMock, MagicMock

from godox_control.light import GodoxLight


def _light():
    light = GodoxLight("AA:BB")
    controller = MagicMock()
    controller.set_params = AsyncMock()
    controller.set_effect = AsyncMock()
    controller.set_fan_mode = AsyncMock()
    controller.power_on = AsyncMock()
    controller.power_off = AsyncMock()
    controller.request_status = AsyncMock()
    controller.disconnect = AsyncMock()
    light._controller = controller
    return light, controller


class LightTests(unittest.IsolatedAsyncioTestCase):
    async def test_focus_on_sets_100_and_saves_brightness(self):
        light, controller = _light()
        light._brightness = 30.0
        light._cct = 4500
        await light.focus_on()
        controller.set_params.assert_awaited_once_with(
            brightness=100.0, cct=4500, min_kelvin=2800, max_kelvin=6500
        )
        self.assertEqual(light._brightness, 100.0)
        self.assertEqual(light._focus_saved, 30.0)
        self.assertTrue(light.focus)

    async def test_focus_off_restores_saved_brightness(self):
        light, controller = _light()
        light._brightness = 30.0
        light._cct = 4500
        await light.focus_on()
        await light.focus_off()
        self.assertEqual(controller.set_params.await_count, 2)
        controller.set_params.assert_awaited_with(
            brightness=30.0, cct=4500, min_kelvin=2800, max_kelvin=6500
        )
        self.assertEqual(light._brightness, 30.0)
        self.assertFalse(light.focus)

    async def test_focus_off_without_focus_on_is_a_no_op(self):
        light, controller = _light()
        await light.focus_off()
        controller.set_params.assert_not_awaited()
        self.assertFalse(light.focus)

    async def test_standby_saves_and_zeroes_then_restores(self):
        light, controller = _light()
        light._brightness = 30.0
        light._cct = 4500
        await light.standby_on()
        controller.set_params.assert_awaited_once_with(
            brightness=0.0, cct=4500, min_kelvin=2800, max_kelvin=6500
        )
        self.assertEqual(light._brightness, 0.0)
        self.assertEqual(light._standby_saved, 30.0)
        self.assertTrue(light.standby)
        await light.standby_off()
        self.assertEqual(controller.set_params.await_count, 2)
        controller.set_params.assert_awaited_with(
            brightness=30.0, cct=4500, min_kelvin=2800, max_kelvin=6500
        )
        self.assertEqual(light._brightness, 30.0)
        self.assertFalse(light.standby)

    async def test_standby_off_without_standby_on_is_a_no_op(self):
        light, controller = _light()
        await light.standby_off()
        controller.set_params.assert_not_awaited()
        self.assertFalse(light.standby)

    async def test_focus_on_restores_standby_first(self):
        light, controller = _light()
        light._brightness = 30.0
        light._cct = 4500
        await light.standby_on()
        await light.focus_on()
        # The light came up to 100 %: one restore of 30 %, then the 100 % set.
        self.assertEqual(controller.set_params.await_count, 3)
        controller.set_params.assert_awaited_with(
            brightness=100.0, cct=4500, min_kelvin=2800, max_kelvin=6500
        )
        self.assertTrue(light.focus)
        self.assertFalse(light.standby)

    async def test_set_brightness_validates(self):
        light, _controller = _light()
        with self.assertRaises(ValueError):
            await light.set_brightness(101)
        with self.assertRaises(ValueError):
            await light.set_brightness(-1)

    async def test_set_cct_validates(self):
        light, _controller = _light()
        with self.assertRaises(ValueError):
            await light.set_cct(2000)
        with self.assertRaises(ValueError):
            await light.set_cct(7000)

    async def test_set_effect_0_is_colour_temperature_mode(self):
        light, controller = _light()
        light._brightness = 40.0
        light._cct = 5000
        await light.set_effect(0)
        controller.set_params.assert_awaited_once_with(
            brightness=40.0, cct=5000, min_kelvin=2800, max_kelvin=6500
        )
        controller.set_effect.assert_not_awaited()

    async def test_set_effect_uses_newer_frame(self):
        light, controller = _light()
        light._brightness = 40.0
        await light.set_effect(6, speed=50)
        controller.set_effect.assert_awaited_once_with(
            6, brightness=40.0, speed=50, effect_version=1
        )

    async def test_set_effect_validates(self):
        light, _controller = _light()
        with self.assertRaises(ValueError):
            await light.set_effect(3)

    async def test_set_fan_validates(self):
        light, _controller = _light()
        with self.assertRaises(ValueError):
            await light.set_fan(2)
        with self.assertRaises(ValueError):
            await light.set_fan(5)

    async def test_state_reports_tracked_values(self):
        light, _controller = _light()
        light._brightness = 42.0
        light._cct = 4000
        state = light.state()
        self.assertEqual(state["brightness"], 42.0)
        self.assertEqual(state["cct"], 4000)
        self.assertFalse(state["focus"])
        self.assertFalse(state["standby"])


if __name__ == "__main__":
    unittest.main()
