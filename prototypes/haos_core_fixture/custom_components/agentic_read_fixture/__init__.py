"""Disposable Core fixture, not a production custom integration."""

from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

DOMAIN = "agentic_read_fixture"
PLATFORM = "agentic_fixture_source"
ENTITY_IDS = ("sensor.fixture_temperature", "sensor.fixture_canary")
_BOOT = uuid4().hex


def _metric(event):
    print("AGENTIC_FIXTURE_METRIC", _BOOT, event, flush=True)


_metric("boot")


def fixture_entry(hass: HomeAssistant, identifier: str) -> er.RegistryEntry | None:
    """Resolve one exact registry key. Never search or read all states."""
    entry = er.async_get(hass).async_get(identifier)
    if (
        entry is None
        or entry.platform != PLATFORM
        or entry.entity_id not in ENTITY_IDS
        or entry.disabled
    ):
        return None
    return entry


class Probe:
    """Keep the selected registry identity, not a reusable entity name."""

    def __init__(self, hass: HomeAssistant, selected: str) -> None:
        self.hass = hass
        self.selected: str | None = selected

    def revoke(self) -> None:
        self.selected = None

    def read(self) -> str | None:
        if self.selected is None:
            return None
        entry = fixture_entry(self.hass, self.selected)
        if entry is None:
            return None
        # Synchronous on the Core event loop: no await between check and lookup.
        _metric("selected" if entry.entity_id == ENTITY_IDS[0] else "canary")
        state = self.hass.states.get(entry.entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        return state.state


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[Probe]) -> bool:
    entry.runtime_data = Probe(hass, entry.data["registry_id"])
    _metric("loaded")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[Probe]) -> bool:
    entry.runtime_data.revoke()
    return True
