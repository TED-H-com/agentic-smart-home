"""Exercise actual Home Assistant Core using only a throwaway configuration."""

import asyncio
import shutil
import tempfile
from html import unescape
from pathlib import Path
from unittest.mock import patch

from homeassistant.bootstrap import async_setup_hass
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    SOURCE_USER,
    ConfigEntryState,
)
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
    __version__,
)
from homeassistant.data_entry_flow import FlowResultType, InvalidData, UnknownFlow
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import translation
from homeassistant.runner import RuntimeConfig, create_event_loop
from zeroconf import IPVersion

DOMAIN = "agentic_read_fixture"
PLATFORM = "agentic_fixture_source"


async def verify(config_dir):
    hass = await async_setup_hass(RuntimeConfig(config_dir, skip_pip=True))
    assert hass is not None and not hass.config.recovery_mode
    try:
        await hass.async_start()
        async with asyncio.timeout(15):
            for domain in ("analytics", "marketplace"):
                for item in hass.config_entries.async_entries(domain):
                    while item.state in (ConfigEntryState.NOT_LOADED, ConfigEntryState.SETUP_IN_PROGRESS):
                        await asyncio.sleep(0.05)
                    assert item.state is ConfigEntryState.LOADED, (domain, item.state)
        registry = er.async_get(hass)
        selected = registry.async_get_or_create(
            "sensor", PLATFORM, "fixture_temp", suggested_object_id="fixture_temperature",
            original_name="Hallway [north] *test* thermometer"
        )
        canary = registry.async_get_or_create(
            "sensor", PLATFORM, "fixture_canary", suggested_object_id="fixture_canary"
        )
        def report(entity_id, value, unit=UnitOfTemperature.CELSIUS, device_class="temperature"):
            attributes = {}
            if device_class is not None:
                attributes[ATTR_DEVICE_CLASS] = device_class
            if unit is not None:
                attributes[ATTR_UNIT_OF_MEASUREMENT] = unit
            hass.states.async_set(entity_id, value, attributes)

        report(selected.entity_id, "23")
        report(canary.entity_id, "99")

        flow = hass.config_entries.flow
        # A changed setup candidate must not be accepted after refreshing an
        # existing form, even when Home Assistant reuses its entity ID.
        original_canary = canary
        pending_setup = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        registry.async_remove(original_canary.entity_id)
        hass.states.async_remove(original_canary.entity_id)
        canary = registry.async_get_or_create(
            "sensor", PLATFORM, "new_canary", suggested_object_id="fixture_canary"
        )
        assert canary.entity_id == original_canary.entity_id and canary.id != original_canary.id
        report(canary.entity_id, "99")
        with patch.object(type(hass.states), "get", autospec=True,
                          side_effect=type(hass.states).get) as lookup:
            form = await flow.async_configure(pending_setup["flow_id"])
            assert form["type"] is FlowResultType.FORM
            rejected = await flow.async_configure(form["flow_id"], {"entity": canary.entity_id})
            assert rejected["reason"] == "candidate_changed"
            assert not hass.config_entries.async_entries(DOMAIN)
            lookup.assert_not_called()

        # An intentionally reopened form can bind the new record. Keep the
        # subsequent full Core entry load/remove outside the stale-flow spy;
        # unrelated Core integrations may themselves read fixture state.
        form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        chosen = await flow.async_configure(form["flow_id"], {"entity": canary.entity_id})
        assert chosen["result"].data == {"registry_id": canary.id}
        await hass.config_entries.async_remove(chosen["result"].entry_id)

        # Before selection Core presents the stock selector, not a configured entry.
        form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        assert form["type"] is FlowResultType.FORM
        assert not hass.config_entries.async_entries(DOMAIN)
        pending = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        assert pending["type"] is FlowResultType.FORM
        for locale, title, error in (
            ("en", "Choose a test sensor", "That sensor is no longer available; choose another."),
            ("zh-Hant", "選擇測試感測器", "這個感測器已無法使用，請重新選擇。"),
        ):
            labels = await translation.async_get_translations(hass, locale, "config", {DOMAIN})
            prefix = f"component.{DOMAIN}.config"
            assert labels[f"{prefix}.step.user.title"] == title
            assert labels[f"{prefix}.error.not_available"] == error
            options_labels = await translation.async_get_translations(hass, locale, "options", {DOMAIN})
            key = f"component.{DOMAIN}.options.abort"
            assert options_labels[f"{key}.read_unsupported"] != options_labels[f"{key}.read_unavailable"]
        result = await flow.async_configure(form["flow_id"], {"entity": selected.entity_id})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        entry = result["result"]
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert entry.data == {"registry_id": selected.id}
        try:
            await flow.async_configure(pending["flow_id"], {"entity": canary.entity_id})
        except UnknownFlow:
            pass  # Finishing the first form aborts the pending one.
        else:
            raise AssertionError("Another pending form survived the first grant")
        assert hass.config_entries.async_entries(DOMAIN) == [entry]
        assert (await flow.async_init(DOMAIN, context={"source": SOURCE_USER}))["type"] is FlowResultType.ABORT
        options = hass.config_entries.options
        def start_prompt():
            return options.async_init(entry.entry_id)

        # The actual flow manager treats no input as a refresh, not as a submit.
        with patch.object(type(hass.states), "get", autospec=True,
                          side_effect=type(hass.states).get) as lookup:
            cancelled = await start_prompt()
            assert cancelled["type"] is FlowResultType.FORM
            assert cancelled["description_placeholders"] is not None
            assert unescape(cancelled["description_placeholders"]["sensor"]) == selected.original_name
            assert cancelled["description_placeholders"]["sensor"] != selected.original_name
            for _ in range(2):
                refreshed = await options.async_configure(cancelled["flow_id"])
                assert refreshed["type"] is FlowResultType.FORM
            options.async_abort(cancelled["flow_id"])
            try:
                await options.async_configure(cancelled["flow_id"], {})
            except UnknownFlow:
                pass
            else:
                raise AssertionError("Cancelled prompt remained active")
            stale = await start_prompt()
            assert await hass.config_entries.async_reload(entry.entry_id)
            result = await options.async_configure(stale["flow_id"], {})
            assert result["reason"] == "new_confirmation"
            lookup.assert_not_called()

        with patch.object(type(hass.states), "get", autospec=True,
                          side_effect=type(hass.states).get) as lookup:
            prompt = await start_prompt()
            flow_id = prompt["flow_id"]
            try:
                await options.async_configure(flow_id, {"entity": canary.entity_id})
            except InvalidData:
                pass
            else:
                raise AssertionError("Tainted confirmation was accepted")
            lookup.assert_not_called()
            result = await options.async_configure(flow_id, {})
            assert result["reason"] == "read_complete"
            assert result["description_placeholders"] is not None
            assert unescape(result["description_placeholders"]["sample"]) == "23 °C"
            try:
                await options.async_configure(flow_id, {})
            except UnknownFlow:
                pass
            else:
                raise AssertionError("Completed confirmation could replay")
            lookup.assert_called_once_with(hass.states, selected.entity_id)
            assert not entry.options
            assert entry.data == {"registry_id": selected.id}

        for value, unit, device_class, expected in (
            (None, None, None, "read_unavailable"),
            (STATE_UNKNOWN, UnitOfTemperature.CELSIUS, "temperature", "read_unavailable"),
            (STATE_UNAVAILABLE, UnitOfTemperature.CELSIUS, "temperature", "read_unavailable"),
            (STATE_UNAVAILABLE, None, None, "read_unavailable"),
            ("23", None, "temperature", "read_unsupported"),
            ("23", "C", "temperature", "read_unsupported"),
            ("23", UnitOfTemperature.CELSIUS, "temperature_delta", "read_unsupported"),
            ("23", None, None, "read_unsupported"),
            ("NaN", UnitOfTemperature.CELSIUS, "temperature", "read_unsupported"),
            ("Infinity", UnitOfTemperature.CELSIUS, "temperature", "read_unsupported"),
            ("100000000000", UnitOfTemperature.CELSIUS, "temperature", "read_unsupported"),
        ):
            if value is None:
                hass.states.async_remove(selected.entity_id)
            else:
                report(selected.entity_id, value, unit, device_class)
            with patch.object(type(hass.states), "get", autospec=True,
                              side_effect=type(hass.states).get) as lookup:
                prompt = await start_prompt()
                lookup.assert_not_called()
                result = await options.async_configure(prompt["flow_id"], {})
                assert result["reason"] == expected
                assert not result.get("description_placeholders")
                lookup.assert_called_once_with(hass.states, selected.entity_id)
                assert entry.data == {"registry_id": selected.id}
                assert not entry.options

        # Recovery needs a new deliberate action. Use the same entity with a
        # different reported value/unit; don't infer, convert or round either.
        for value, unit, expected in (
            ("74.125", UnitOfTemperature.FAHRENHEIT, "74.125 °F"),
            ("297.150", UnitOfTemperature.KELVIN, "297.150 K"),
            ("24", UnitOfTemperature.CELSIUS, "24 °C"),
        ):
            report(selected.entity_id, value, unit)
            with patch.object(type(hass.states), "get", autospec=True,
                              side_effect=type(hass.states).get) as lookup:
                prompt = await start_prompt()
                lookup.assert_not_called()
                result = await options.async_configure(prompt["flow_id"], {})
                assert result["description_placeholders"] is not None
                assert unescape(result["description_placeholders"]["sample"]) == expected
                lookup.assert_called_once_with(hass.states, selected.entity_id)

        probe = entry.runtime_data
        disappeared = await start_prompt()

        with patch.object(type(hass.states), "get", autospec=True,
                          side_effect=type(hass.states).get) as lookup:
            assert probe.read().display() == "24 °C"
            lookup.assert_called_once_with(hass.states, selected.entity_id)

        # A different registry identity can reuse the old entity name.
        registry.async_remove(selected.entity_id)
        hass.states.async_remove(selected.entity_id)
        replacement = registry.async_get_or_create(
            "sensor", PLATFORM, "replacement", suggested_object_id="fixture_temperature"
        )
        assert replacement.entity_id == selected.entity_id and replacement.id != selected.id
        report(replacement.entity_id, "42")
        with patch.object(type(hass.states), "get", autospec=True) as lookup:
            assert probe.read() == "new_confirmation"
            stale = await options.async_configure(disappeared["flow_id"], {})
            assert stale["reason"] == "new_confirmation"
            lookup.assert_not_called()

        # Revoke a currently working selection via Core's remove-entry operation.
        await hass.config_entries.async_remove(entry.entry_id)
        form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        result = await flow.async_configure(form["flow_id"], {"entity": canary.entity_id})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        entry = result["result"]
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        probe = entry.runtime_data
        assert probe.read().display() == "99 °C"
        pending_remove = await options.async_init(entry.entry_id)
        await hass.config_entries.async_remove(entry.entry_id)
        assert not hass.config_entries.async_entries(DOMAIN)
        with patch.object(type(hass.states), "get", autospec=True) as lookup:
            assert probe.read() == "new_confirmation"
            try:
                result = await options.async_configure(pending_remove["flow_id"], {})
            except UnknownFlow:
                pass  # This Core version may discard an orphaned options flow.
            else:
                assert result["reason"] == "new_confirmation"
            lookup.assert_not_called()

        # Use three distinct identities. A is present but has an unsupported
        # unit, B is the deliberate replacement, and the canary is not chosen
        # by any successful replacement.
        source_b = registry.async_get_or_create(
            "sensor", PLATFORM, "replacement_b", suggested_object_id="fixture_replacement",
            original_name="Office test thermometer",
        )
        report(replacement.entity_id, "23", "C")
        report(source_b.entity_id, "67.25", UnitOfTemperature.FAHRENHEIT)
        form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        result = await flow.async_configure(form["flow_id"], {"entity": replacement.entity_id})
        entry = result["result"]
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert entry.data == {"registry_id": replacement.id}

        async def replace_prompt():
            return await flow.async_init(DOMAIN, context={
                "source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id,
            })

        with patch.object(type(hass.states), "get", autospec=True,
                          side_effect=type(hass.states).get) as lookup:
            open_a_before_reload = await options.async_init(entry.entry_id)
            open_a_after_reload = await options.async_init(entry.entry_id)
            cancelled = await replace_prompt()
            assert cancelled["step_id"] == "reconfigure"
            flow.async_abort(cancelled["flow_id"])
            try:
                await flow.async_configure(cancelled["flow_id"], {"entity": canary.entity_id})
            except UnknownFlow:
                pass
            else:
                raise AssertionError("Cancelled replacement accepted")
            candidate_form = await replace_prompt()
            lookup.assert_not_called()
            superseded_b = source_b
            registry.async_remove(superseded_b.entity_id)
            hass.states.async_remove(superseded_b.entity_id)
            source_b = registry.async_get_or_create(
                "sensor", PLATFORM, "new_replacement_b", suggested_object_id="fixture_replacement",
                original_name="Office test thermometer",
            )
            assert source_b.entity_id == superseded_b.entity_id and source_b.id != superseded_b.id
            report(source_b.entity_id, "67.25", UnitOfTemperature.FAHRENHEIT)
            # Registry maintenance above may read Core state. Start a fresh
            # observation before invoking refresh or submit on the fixture.
            lookup.reset_mock()
            refreshed = await flow.async_configure(candidate_form["flow_id"])
            assert refreshed["type"] is FlowResultType.FORM
            with patch.object(type(hass.config_entries), "async_schedule_reload",
                              autospec=True) as no_reload:
                rejected = await flow.async_configure(refreshed["flow_id"], {"entity": source_b.entity_id})
                assert rejected["reason"] == "candidate_changed"
                assert entry.data == {"registry_id": replacement.id}
                no_reload.assert_not_called()
            lookup.assert_not_called()
            first = await replace_prompt()
            stale = await replace_prompt()
            old_probe = entry.runtime_data
            # Hold Core's scheduled reload to test the mismatch window deterministically.
            with patch.object(type(hass.config_entries), "async_schedule_reload",
                              autospec=True) as schedules:
                saved = await flow.async_configure(first["flow_id"], {"entity": source_b.entity_id})
                assert saved["reason"] == "reconfigure_successful"
                assert entry.data == {"registry_id": source_b.id}
                assert entry.runtime_data is old_probe
                schedules.assert_called_once()
                old = await options.async_configure(open_a_before_reload["flow_id"], {})
                assert old["reason"] == "new_confirmation"
            assert await hass.config_entries.async_reload(entry.entry_id)
            assert entry.state is ConfigEntryState.LOADED
            assert entry.runtime_data is not old_probe
            assert entry.runtime_data.selected == source_b.id
            old = await options.async_configure(open_a_after_reload["flow_id"], {})
            assert old["reason"] == "new_confirmation"
            later = await flow.async_configure(stale["flow_id"], {"entity": canary.entity_id})
            assert later["reason"] == "new_confirmation"
            assert entry.data == {"registry_id": source_b.id}
            lookup.assert_not_called()

            new_prompt = await options.async_init(entry.entry_id)
            assert new_prompt["description_placeholders"] is not None
            assert unescape(new_prompt["description_placeholders"]["sensor"]) == "Office test thermometer"
            lookup.assert_not_called()
            new = await options.async_configure(new_prompt["flow_id"], {})
            assert new["reason"] == "read_complete"
            assert new["description_placeholders"] is not None
            assert unescape(new["description_placeholders"]["sample"]) == "67.25 °F"
            lookup.assert_called_once_with(hass.states, source_b.entity_id)
        await hass.config_entries.async_remove(entry.entry_id)
        assert not hass.config_entries.async_entries(DOMAIN)

        print(f"Core {__version__}: localized config flow, single grant, explicit non-replayable read, typed reported units, native replacement and stale candidate/flow rejection, no-value outcomes, identity loss, and removal passed")
    finally:
        await hass.async_stop(force=True)


def main():
    assert __version__ == "2026.12.2", __version__
    with tempfile.TemporaryDirectory(prefix="agentic-core-fixture-") as directory:
        config = Path(directory)
        (config / "configuration.yaml").write_text("homeassistant: {}\n")
        (config / ".HA_VERSION").write_text(__version__)
        shutil.copytree(Path(__file__).parent / "custom_components", config / "custom_components")
        # Docker --network none exposes only loopback. Keep the real shared
        # Zeroconf sockets and lifecycle without joining the host network.
        with (
            patch("homeassistant.components.zeroconf._async_get_zc_args",
                  return_value={"interfaces": ["127.0.0.1"], "ip_version": IPVersion.V4Only}),
            asyncio.Runner(loop_factory=create_event_loop) as runner,
        ):
            runner.run(verify(directory))


if __name__ == "__main__":
    main()
