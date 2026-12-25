"""Coordinator tests for speaker-initiated changes; require Home Assistant."""

import importlib
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch


def _coordinator(test):
    try:
        module = importlib.import_module("custom_components.edifier_ble.coordinator")
    except ModuleNotFoundError as exc:
        if exc.name == "homeassistant":
            test.skipTest("Home Assistant is not installed")
        raise
    created = []
    task = Mock()
    task.done.return_value = False

    def async_create_background_task(hass, coro, name, *, eager_start):
        coro.close()
        created.append(coro)
        return task

    hass = MagicMock()
    device = MagicMock()
    entry = MagicMock()
    entry.async_create_background_task = async_create_background_task
    entry.pref_disable_polling = False
    return module, device, created, task, module.EdifierCoordinator(hass, entry, device)


class DeviceEventTests(unittest.IsolatedAsyncioTestCase):
    async def test_speaker_initiated_change_schedules_one_reread(self):
        _module, device, created, task, coordinator = _coordinator(self)
        coordinator.config_entry.pref_disable_polling = True  # notifications are not polls
        coordinator.async_refresh = AsyncMock()
        device.event_callback()
        self.assertEqual(len(created), 1)
        device.event_callback()  # A read is already pending: no second one.
        self.assertEqual(len(created), 1)
        task.done.return_value = True
        device.event_callback()
        self.assertEqual(len(created), 2)

    async def test_bluetooth_advertisement_only_refreshes_the_device_object(self):
        """Advertising must not trigger a connect attempt per advertisement."""
        _module, device, created, _task, coordinator = _coordinator(self)
        coordinator.data = None
        coordinator.last_update_success = False
        service_info = SimpleNamespace(device="fresh-device")
        coordinator._async_bluetooth_callback(service_info, None)
        device.set_ble_device.assert_called_once_with("fresh-device")
        self.assertEqual(created, [], "an advertisement must not schedule a state read")

    async def test_unavailable_callback_marks_offline_only_when_online(self):
        _module, device, _created, _task, coordinator = _coordinator(self)
        coordinator.async_set_update_error = Mock()
        device.is_connected = False
        coordinator.last_update_success = False
        coordinator._async_unavailable(None)
        coordinator.async_set_update_error.assert_not_called()
        coordinator.last_update_success = True
        device.is_connected = True
        coordinator._async_unavailable(None)  # connected devices stop advertising
        coordinator.async_set_update_error.assert_not_called()
        device.is_connected = False
        coordinator._async_unavailable(None)
        coordinator.async_set_update_error.assert_called_once()

    async def test_returning_speaker_is_read_once_on_its_first_advertisement(self):
        _module, device, created, _task, coordinator = _coordinator(self)
        coordinator.async_set_update_error = Mock()
        device.is_connected = False
        coordinator.last_update_success = True
        coordinator._async_unavailable(None)
        device.set_ble_device.assert_called_once_with(None)  # never connect with a stale object
        service_info = SimpleNamespace(device="fresh-device")
        coordinator._async_bluetooth_callback(service_info, None)
        self.assertEqual(len(created), 1)
        coordinator._async_bluetooth_callback(service_info, None)
        self.assertEqual(len(created), 1, "only the first advertisement after an absence reads")

    async def test_returning_speaker_is_not_read_with_polling_disabled(self):
        _module, device, created, _task, coordinator = _coordinator(self)
        coordinator.config_entry.pref_disable_polling = True
        device.is_connected = False
        coordinator.last_update_success = False
        coordinator._async_unavailable(None)
        coordinator._async_bluetooth_callback(SimpleNamespace(device="fresh-device"), None)
        self.assertEqual(created, [])

    async def test_event_reread_swallows_failures(self):
        _module, _device, _created, _task, coordinator = _coordinator(self)
        coordinator.async_refresh = AsyncMock(side_effect=RuntimeError("speaker offline"))
        await coordinator._async_refresh_from_event()  # Must not raise into the BLE callback.


class CoordinatorCommandTests(unittest.IsolatedAsyncioTestCase):
    """Every coordinator command path, including how failures are reported."""

    def prepare(self):
        module, device, _created, _task, coordinator = _coordinator(self)
        for name in ("read_state", "connect_now", "disconnect_now", "power_off", "disconnect_audio", "playback_command", "change"):
            setattr(device, name, AsyncMock())
        coordinator.async_refresh = AsyncMock()
        coordinator.async_request_refresh = AsyncMock()
        coordinator.async_set_updated_data = Mock()
        coordinator.data = module.SpeakerState(volume=5, source="Bluetooth", eq="Music", prompt_tone=True)
        coordinator.last_update_success = True
        return module, device, coordinator

    async def test_a_failed_read_becomes_update_failed(self):
        module, device, coordinator = self.prepare()
        device.read_state.return_value = "snapshot"
        self.assertEqual(await coordinator._async_update_data(), "snapshot")
        device.read_state.side_effect = OSError("asleep")
        with self.assertRaises(module.UpdateFailed):
            await coordinator._async_update_data()

    async def test_a_speaker_that_is_not_advertising_is_not_connected_to(self):
        module, device, coordinator = self.prepare()
        device.is_connected = False
        with patch.object(module.bluetooth, "async_address_present", return_value=False), \
                patch.object(module.ir, "async_create_issue"):
            with self.assertRaises(module.UpdateFailed):
                await coordinator._async_update_data()
        device.read_state.assert_not_awaited()
        self.assertEqual(coordinator.update_interval, module.POLL_INTERVAL)
        coordinator.async_schedule_refresh = Mock()
        coordinator._async_bluetooth_callback(SimpleNamespace(device="fresh-device"), None)
        coordinator.async_schedule_refresh.assert_called_once()  # read as soon as it is back

    async def test_failed_connects_back_off_and_a_success_resets(self):
        module, device, coordinator = self.prepare()
        device.is_connected = False
        device.read_state.side_effect = OSError("no answer")
        with (
            patch.object(module.bluetooth, "async_address_present", return_value=True),
            patch.object(module.ir, "async_create_issue") as create,
            patch.object(module.ir, "async_delete_issue") as delete,
            patch.object(module.dt_util, "utcnow") as clock,
        ):
            start = clock.return_value = datetime(2026, 9, 28, tzinfo=UTC)
            self.assertEqual(coordinator.update_interval, timedelta(minutes=2))
            # Poll 51 is at 23h58; poll 52 is the first past the 24h threshold.
            for minutes in [4, 8, 16] + [30] * 49:
                with self.assertRaises(module.UpdateFailed):
                    await coordinator._async_update_data()
                self.assertEqual(coordinator.update_interval, timedelta(minutes=minutes))
                if clock.return_value - start < timedelta(hours=24):
                    create.assert_not_called()
                clock.return_value += coordinator.update_interval
            create.assert_called_once()
            delete.assert_not_called()
            device.read_state.side_effect = None
            device.read_state.return_value = coordinator.data
            await coordinator._async_update_data()
            delete.assert_called_once_with(*create.call_args.args)
            self.assertIsNone(coordinator._unreachable_since)
        self.assertEqual(coordinator.update_interval, timedelta(minutes=2))

    async def test_link_commands_pin_release_and_report_failures(self):
        module, device, coordinator = self.prepare()
        await coordinator.async_link_command("connect")
        device.connect_now.assert_awaited_once()
        coordinator.async_refresh.assert_awaited_once()  # pinning is useful with polling off
        await coordinator.async_link_command("disconnect")
        device.disconnect_now.assert_awaited_once()
        device.connect_now.side_effect = OSError("offline")
        with self.assertRaises(module.HomeAssistantError) as failure:
            await coordinator.async_link_command("connect")
        self.assertEqual(failure.exception.translation_key, "link_command_failed")
        self.assertEqual(failure.exception.translation_placeholders["action"], "connect")
        with self.assertRaises(module.HomeAssistantError):
            await coordinator.async_link_command("nonsense")

    async def test_disruptive_commands_report_failures(self):
        module, device, coordinator = self.prepare()
        await coordinator.async_disruptive_command("power_off")
        await coordinator.async_disruptive_command("disconnect_audio")
        device.power_off.assert_awaited_once()
        device.disconnect_audio.assert_awaited_once()
        self.assertEqual(coordinator.async_request_refresh.await_count, 2)
        device.power_off.side_effect = OSError("offline")
        with self.assertRaises(module.HomeAssistantError) as failure:
            await coordinator.async_disruptive_command("power_off")
        self.assertEqual(failure.exception.translation_key, "disruptive_command_failed")
        with self.assertRaises(module.HomeAssistantError):
            await coordinator.async_disruptive_command("nonsense")

    async def test_playback_failures_are_reported(self):
        module, device, coordinator = self.prepare()
        await coordinator.async_playback_command("play")
        device.playback_command.assert_awaited_once_with("play")
        device.playback_command.side_effect = OSError("offline")
        with self.assertRaises(module.HomeAssistantError) as failure:
            await coordinator.async_playback_command("play")
        self.assertEqual(failure.exception.translation_key, "playback_command_failed")

    async def test_change_publishes_verified_values_and_handles_failures(self):
        module, device, coordinator = self.prepare()
        device.change.return_value = {"volume": 7}
        await coordinator.async_change("volume", 7)
        published = coordinator.async_set_updated_data.call_args.args[0]
        self.assertEqual(published.volume, 7)
        self.assertEqual(published.source, "Bluetooth")  # untouched fields survive the update
        coordinator.async_request_refresh.assert_not_awaited()

        device.change.side_effect = module.CommandNotApplied("volume: requested 9")
        with self.assertRaises(module.HomeAssistantError) as failure:
            await coordinator.async_change("volume", 9)
        self.assertEqual(failure.exception.translation_key, "change_not_applied")
        coordinator.async_request_refresh.assert_awaited_once()  # a mismatch is re-read

        coordinator.async_request_refresh.reset_mock()
        device.change.side_effect = OSError("offline")
        with self.assertRaises(module.HomeAssistantError) as failure:
            await coordinator.async_change("volume", 9)
        self.assertEqual(failure.exception.translation_key, "change_failed")
        self.assertEqual(failure.exception.translation_placeholders["field"], "volume")
        coordinator.async_request_refresh.assert_not_awaited()

    async def test_change_refreshes_instead_of_publishing_stale_data(self):
        module, device, coordinator = self.prepare()
        coordinator.last_update_success = False
        device.change.return_value = {"volume": 11}
        await coordinator.async_change("volume", 11)
        coordinator.async_request_refresh.assert_awaited_once()
        coordinator.async_set_updated_data.assert_not_called()

    async def test_a_full_day_of_silence_raises_and_withdraws_a_repair_issue(self):
        module, device, coordinator = self.prepare()
        device.read_state.side_effect = OSError("asleep")
        with (
            patch.object(module.ir, "async_create_issue") as create,
            patch.object(module.ir, "async_delete_issue") as delete,
            patch.object(module.dt_util, "utcnow") as clock,
        ):
            clock.return_value = datetime(2026, 9, 28, 12, 0, tzinfo=UTC)
            with self.assertRaises(module.UpdateFailed):
                await coordinator._async_update_data()
            create.assert_not_called()  # one failed poll is not an outage

            clock.return_value = datetime(2026, 9, 29, 11, 0, tzinfo=UTC)
            with self.assertRaises(module.UpdateFailed):
                await coordinator._async_update_data()
            create.assert_not_called()  # still inside the first day

            clock.return_value = datetime(2026, 9, 29, 13, 0, tzinfo=UTC)
            with self.assertRaises(module.UpdateFailed):
                await coordinator._async_update_data()
            create.assert_called_once()
            self.assertEqual(create.call_args.kwargs["translation_key"], "speaker_unreachable")
            self.assertFalse(create.call_args.kwargs["is_fixable"])

            device.read_state.side_effect = None
            device.read_state.return_value = coordinator.data
            await coordinator._async_update_data()
            delete.assert_called_once()  # answering again withdraws the card
            self.assertIsNone(coordinator._unreachable_since)

    async def test_a_healthy_poll_never_raises_an_issue(self):
        module, _device, coordinator = self.prepare()
        with patch.object(module.ir, "async_create_issue") as create, \
                patch.object(module.ir, "async_delete_issue"):
            await coordinator._async_update_data()
        create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
