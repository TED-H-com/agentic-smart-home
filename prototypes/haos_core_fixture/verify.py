"""Exercise actual Home Assistant Core using only a throwaway configuration."""

import asyncio
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

from homeassistant.bootstrap import async_setup_hass
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import __version__
from homeassistant.data_entry_flow import FlowResultType, UnknownFlow
from homeassistant.helpers import entity_registry as er, translation
from homeassistant.runner import RuntimeConfig, create_event_loop

DOMAIN = "agentic_read_fixture"
PLATFORM = "agentic_fixture_source"


async def verify(config_dir):
    hass = await async_setup_hass(RuntimeConfig(config_dir, skip_pip=True))
    assert hass is not None and not hass.config.recovery_mode
    try:
        await hass.async_start()
        registry = er.async_get(hass)
        selected = registry.async_get_or_create(
            "sensor", PLATFORM, "fixture_temp", suggested_object_id="fixture_temperature"
        )
        canary = registry.async_get_or_create(
            "sensor", PLATFORM, "fixture_canary", suggested_object_id="fixture_canary"
        )
        hass.states.async_set(selected.entity_id, "23")
        hass.states.async_set(canary.entity_id, "99")

        flow = hass.config_entries.flow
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
        probe = entry.runtime_data

        with patch.object(type(hass.states), "get", autospec=True,
                          side_effect=type(hass.states).get) as lookup:
            assert probe.read() == "23"
            lookup.assert_called_once_with(hass.states, selected.entity_id)

        # A different registry identity can reuse the old entity name.
        registry.async_remove(selected.entity_id)
        hass.states.async_remove(selected.entity_id)
        replacement = registry.async_get_or_create(
            "sensor", PLATFORM, "replacement", suggested_object_id="fixture_temperature"
        )
        assert replacement.entity_id == selected.entity_id and replacement.id != selected.id
        hass.states.async_set(replacement.entity_id, "42")
        with patch.object(type(hass.states), "get", autospec=True) as lookup:
            assert probe.read() is None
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
        assert probe.read() == "99"
        await hass.config_entries.async_remove(entry.entry_id)
        assert not hass.config_entries.async_entries(DOMAIN)
        with patch.object(type(hass.states), "get", autospec=True) as lookup:
            assert probe.read() is None
            lookup.assert_not_called()

        print(f"Core {__version__}: localized config flow, single grant, exact lookup, identity loss, and removal passed")
    finally:
        await hass.async_stop(force=True)


def main():
    assert __version__ == "2026.12.2", __version__
    with tempfile.TemporaryDirectory(prefix="agentic-core-fixture-") as directory:
        config = Path(directory)
        (config / "configuration.yaml").write_text("homeassistant: {}\n")
        (config / ".HA_VERSION").write_text(__version__)
        shutil.copytree(Path(__file__).parent / "custom_components", config / "custom_components")
        with asyncio.Runner(loop_factory=create_event_loop) as runner:
            runner.run(verify(directory))


if __name__ == "__main__":
    main()
