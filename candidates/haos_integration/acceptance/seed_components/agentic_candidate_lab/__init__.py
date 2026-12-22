"""Synthetic lab readings and metadata; never shipped in the candidate."""

from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import service

DOMAIN = "agentic_candidate_lab"


async def async_setup_entry(hass, entry):
    areas = ar.async_get(hass)
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    for key, room, name, value in (
        ("candidate_hallway", "Candidate Hallway", "Wall probe", "23.5"),
        ("candidate_office", "Candidate Office", "Portable probe", "19.5"),
    ):
        area = areas.async_get_or_create(room)
        device = devices.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, key)}, name=name,
        )
        devices.async_update_device(device.id, area_id=area.id)
        source = entities.async_get_or_create(
            "sensor", DOMAIN, key, suggested_object_id=key,
            original_name="Temperature", original_device_class="temperature",
            config_entry=entry, device_id=device.id, has_entity_name=True,
        )
        hass.states.async_set(source.entity_id, value, {
            "friendly_name": "Temperature", "device_class": "temperature", "unit_of_measurement": "°C",
        })
    # An ordinary primary entity has no independent name; the device supplies it.
    device = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "candidate_main_probe")},
        name="Workshop thermostat",
    )
    area = areas.async_get_or_create("Candidate Workshop")
    devices.async_update_device(device.id, area_id=area.id)
    source = entities.async_get_or_create(
        "sensor", DOMAIN, "candidate_main_probe", suggested_object_id="candidate_main_probe",
        original_name=None, original_device_class="temperature",
        config_entry=entry, device_id=device.id, has_entity_name=True,
    )
    hass.states.async_set(source.entity_id, "20.5", {
        "friendly_name": "Workshop thermostat", "device_class": "temperature", "unit_of_measurement": "°C",
    })
    async def create_restart_fixture(_call):
        # Seed the same repair type as Marketplace, without downloading or restarting.
        ir.async_create_issue(
            hass,
            "marketplace",
            "restart_required_agentic_fixture_tags/fixture-b",
            is_fixable=True,
            issue_domain="agentic_smart_home",
            severity=ir.IssueSeverity.WARNING,
            translation_key="restart_required",
            translation_placeholders={"name": "Agentic Smart Home"},
        )

    service.async_register_admin_service(
        hass, DOMAIN, "create_restart_fixture", create_restart_fixture
    )
    return True
