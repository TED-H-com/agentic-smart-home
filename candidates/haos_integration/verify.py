"""Qualify the unmodified candidate in isolated Home Assistant Core."""

import asyncio
import hashlib
import json
import shutil
import tempfile
from html import unescape
from pathlib import Path
from unittest.mock import patch

import probatio
from homeassistant.bootstrap import async_setup_hass
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    SOURCE_USER,
    ConfigEntryState,
)
from homeassistant.const import __version__
from homeassistant.data_entry_flow import FlowResultType, UnknownFlow
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import translation
from homeassistant.runner import RuntimeConfig, create_event_loop
from zeroconf import IPVersion

DOMAIN = "agentic_smart_home"
PAYLOAD_FILES = {
    "__init__.py", "config_flow.py", "manifest.json",
    "translations/en.json", "translations/zh-Hant.json",
}


def file_sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_exact(config):
    source = Path(__file__).parent / "custom_components" / DOMAIN
    target = config / "custom_components" / DOMAIN
    items = list(source.rglob("*"))
    assert not any(path.is_symlink() for path in items)
    assert {str(path.relative_to(source)) for path in items if path.is_file()} == PAYLOAD_FILES
    hashes = {name: file_sha256(source / name) for name in sorted(PAYLOAD_FILES)}
    shutil.copytree(source, target)
    assert {name: file_sha256(target / name) for name in hashes} == hashes
    manifest = json.loads((target / "manifest.json").read_bytes())
    assert manifest["domain"] == DOMAIN
    print(json.dumps({"domain": DOMAIN, "version": manifest["version"], "core": __version__, "sha256": hashes}), flush=True)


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
        areas = ar.async_get(hass)
        hallway = areas.async_create("Hallway")
        office = areas.async_create("Office")

        def fixture(key, cls="temperature", name="Temperature", **overrides):
            return registry.async_get_or_create(
                "sensor", "synthetic_candidate_test", key,
                suggested_object_id=key, original_name=name, original_device_class=cls,
                **overrides,
            )

        chosen = fixture("candidate_chosen")
        sibling = fixture("candidate_sibling")
        wrong_class = fixture("candidate_overridden")
        registry.async_update_entity(wrong_class.entity_id, device_class="temperature_delta")
        original_delta = fixture("candidate_delta", cls="temperature_delta")
        no_class = fixture("candidate_no_class", cls=None)
        no_name = fixture("candidate_no_name", name=None)
        disabled = fixture("candidate_disabled", disabled_by=er.RegistryEntryDisabler.USER)
        hidden = fixture("candidate_hidden", hidden_by=er.RegistryEntryHider.USER)
        unregistered = "sensor.candidate_unregistered"

        def report(entity_id, state, cls="temperature", unit="°C"):
            attributes = {}
            if cls is not None:
                attributes["device_class"] = cls
            if unit is not None:
                attributes["unit_of_measurement"] = unit
            hass.states.async_set(entity_id, state, attributes)

        report(chosen.entity_id, "23.5")
        report(sibling.entity_id, "19.5")
        # Even a plausible State cannot make disallowed registry metadata eligible.
        for excluded in (wrong_class, original_delta, no_class, no_name, disabled, hidden):
            report(excluded.entity_id, "99")
        report(unregistered, "99")
        await hass.async_block_till_done()

        for locale, title in (("en", "Choose a temperature sensor"), ("zh-Hant", "選擇溫度感測器")):
            labels = await translation.async_get_translations(hass, locale, "config", {DOMAIN})
            assert labels[f"component.{DOMAIN}.config.step.user.title"] == title

        flow = hass.config_entries.flow
        options = hass.config_entries.options
        # Registry and state reserve entity names independently.
        stale_picker = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        previous = sibling
        registry.async_remove(previous.entity_id)
        hass.states.async_remove(previous.entity_id)
        sibling = registry.async_get_or_create(
            "sensor", "synthetic_candidate_test", "replacement",
            suggested_object_id="candidate_sibling", original_name="Temperature",
            original_device_class="temperature",
        )
        assert sibling.entity_id == previous.entity_id and sibling.id != previous.id
        report(sibling.entity_id, "19.5")
        await hass.async_block_till_done()

        with patch.object(type(hass.states), "get", autospec=True,
                          side_effect=type(hass.states).get) as lookup:
            rejected = await flow.async_configure(stale_picker["flow_id"], {"entity": sibling.entity_id})
            assert rejected["reason"] == "candidate_changed"
            assert not hass.config_entries.async_entries(DOMAIN)
            lookup.assert_not_called()
            form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
            assert form["type"] is FlowResultType.FORM
            fields = probatio.to_field_list(form["data_schema"], custom_serializer=cv.custom_serializer)
            assert isinstance(fields, list)
            field = next(f for f in fields if f["name"] == "entity")
            control = field["selector"]
            assert isinstance(control, dict)
            selector = control["entity"]
            assert set(selector["include_entities"]) == {chosen.entity_id, sibling.entity_id}
            setup = await flow.async_configure(form["flow_id"], {"entity": chosen.entity_id})
            assert setup["type"] is FlowResultType.CREATE_ENTRY
            entry = setup["result"]
            assert entry.state is ConfigEntryState.LOADED
            assert entry.data == {"registry_id": chosen.id}

            devices = dr.async_get(hass)
            first = devices.async_get_or_create(
                config_entry_id=entry.entry_id,
                identifiers={("synthetic_candidate_test", "wall_probe")},
                name="Factory probe",
            )
            second = devices.async_get_or_create(
                config_entry_id=entry.entry_id,
                identifiers={("synthetic_candidate_test", "portable_probe")},
                name="Portable probe",
            )
            devices.async_update_device(first.id, area_id=hallway.id, name_by_user="Wall probe")
            devices.async_update_device(second.id, area_id=office.id)
            registry.async_update_entity(chosen.entity_id, device_id=first.id)
            registry.async_update_entity(
                sibling.entity_id, device_id=second.id, original_name=None, has_entity_name=True,
            )
            pending = await options.async_init(entry.entry_id)
            assert pending["type"] is FlowResultType.FORM
            assert pending["description_placeholders"] is not None
            assert unescape(pending["description_placeholders"]["sensor"]) == "Hallway / Wall probe / Temperature"
            assert (await options.async_configure(pending["flow_id"]))["type"] is FlowResultType.FORM
            options.async_abort(pending["flow_id"])
            try:
                await options.async_configure(pending["flow_id"], {})
            except UnknownFlow:
                pass
            else:
                raise AssertionError("Cancelled confirmation remained active")
            lookup.assert_not_called()

            registry.async_update_entity(chosen.entity_id, area_id=office.id)
            override = await options.async_init(entry.entry_id)
            assert override["description_placeholders"] is not None
            assert unescape(override["description_placeholders"]["sensor"]) == "Office / Wall probe / Temperature"
            options.async_abort(override["flow_id"])
            registry.async_update_entity(chosen.entity_id, area_id=None)
            stale = await options.async_init(entry.entry_id)
            assert stale["description_placeholders"] is not None
            assert unescape(stale["description_placeholders"]["sensor"]) == "Hallway / Wall probe / Temperature"
            areas.async_update(hallway.id, name="Corridor")
            assert (await options.async_configure(stale["flow_id"], {}))["reason"] == "new_confirmation"
            lookup.assert_not_called()
            prompt = await options.async_init(entry.entry_id)
            assert prompt["description_placeholders"] is not None
            assert unescape(prompt["description_placeholders"]["sensor"]) == "Corridor / Wall probe / Temperature"
            result = await options.async_configure(prompt["flow_id"], {})
            assert result["reason"] == "read_complete"
            assert result["description_placeholders"] is not None
            assert unescape(result["description_placeholders"]["sample"]) == "23.5 °C"
            lookup.assert_called_once_with(hass.states, chosen.entity_id)
            assert not entry.options

        for state, cls, unit, expected in (
            ("unavailable", None, None, "read_unavailable"),
            ("unknown", None, None, "read_unavailable"),
            ("23", "temperature_delta", "°C", "read_unsupported"),
            ("23", None, "°C", "read_unsupported"),
            ("NaN", "temperature", "°C", "read_unsupported"),
            ("Infinity", "temperature", "°C", "read_unsupported"),
            ("23", "temperature", None, "read_unsupported"),
            ("23", "temperature", "bogus", "read_unsupported"),
        ):
            report(chosen.entity_id, state, cls, unit)
            await hass.async_block_till_done()
            with patch.object(type(hass.states), "get", autospec=True,
                              side_effect=type(hass.states).get) as lookup:
                prompt = await options.async_init(entry.entry_id)
                lookup.assert_not_called()
                result = await options.async_configure(prompt["flow_id"], {})
                assert result["reason"] == expected
                assert not result.get("description_placeholders")
                lookup.assert_called_once_with(hass.states, chosen.entity_id)
                assert entry.data == {"registry_id": chosen.id}
                assert not entry.options

        with patch.object(type(hass.states), "get", autospec=True,
                          side_effect=type(hass.states).get) as lookup:
            pending = await options.async_init(entry.entry_id)
            old_after_reconfigure = await options.async_init(entry.entry_id)
            registry.async_update_entity(chosen.entity_id, device_class="temperature_delta")
            result = await options.async_configure(pending["flow_id"], {})
            assert result["reason"] == "selection_unavailable"
            form = await flow.async_init(
                DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
            )
            assert form["type"] is FlowResultType.FORM
            result = await flow.async_configure(form["flow_id"], {"entity": sibling.entity_id})
            assert result["reason"] == "reconfigure_successful"
            await hass.async_block_till_done()
            assert hass.config_entries.async_entries(DOMAIN) == [entry]
            assert entry.state is ConfigEntryState.LOADED and entry.data == {"registry_id": sibling.id}
            try:
                stale = await options.async_configure(old_after_reconfigure["flow_id"], {})
            except UnknownFlow:
                pass
            else:
                assert stale["reason"] == "new_confirmation"
            lookup.assert_not_called()
            fresh = await options.async_init(entry.entry_id)
            assert fresh["description_placeholders"] is not None
            assert unescape(fresh["description_placeholders"]["sensor"]) == "Office / Portable probe"
            lookup.assert_not_called()
            sample = await options.async_configure(fresh["flow_id"], {})
            assert sample["reason"] == "read_complete"
            assert sample["description_placeholders"] is not None
            assert unescape(sample["description_placeholders"]["sample"]) == "19.5 °C"
            lookup.assert_called_once_with(hass.states, sibling.entity_id)
            print("PASS: exact candidate reconfigure kept the entry, made no early lookup, rejected the stale prompt and sampled only the replacement.")
        with patch.object(type(hass.states), "get", autospec=True,
                          side_effect=type(hass.states).get) as lookup:
            removed_prompt = await options.async_init(entry.entry_id)
            assert removed_prompt["type"] is FlowResultType.FORM
            await hass.config_entries.async_remove(entry.entry_id)
            assert not hass.config_entries.async_entries(DOMAIN)
            result = await options.async_configure(removed_prompt["flow_id"], {})
            assert result["reason"] == "selection_removed"
            assert not result.get("description_placeholders")
            lookup.assert_not_called()
        print("PASS: deleted selection receives its own no-read result.")
        print("PASS: unmodified candidate; metadata-only eligibility/setup/open/cancel, one explicit selected lookup, no other source lookups, no-value and invalid-value handling, and revocation.")
    finally:
        await hass.async_stop(force=True)


def main():
    assert __version__ == "2026.12.2", __version__
    with tempfile.TemporaryDirectory(prefix="agentic-integration-candidate-") as directory:
        config = Path(directory)
        (config / "configuration.yaml").write_text("homeassistant: {}\n")
        (config / ".HA_VERSION").write_text(__version__)
        stage_exact(config)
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
