"""Local, explicit read of one selected Home Assistant temperature source."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import re

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_DEVICE_CLASS, ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

DOMAIN = "agentic_smart_home"
# Keep displayed values limited to bounded plain decimals. Do not expand or round values.
_DECIMAL = re.compile(r"[+-]?[0-9]{1,8}(?:\.[0-9]{1,8})?")


@dataclass(frozen=True)
class Temperature:
    value: Decimal
    unit: UnitOfTemperature

    def display(self) -> str:
        return f"{self.value:f} {self.unit.value}"


class ReadFailure(StrEnum):
    NEW_CONFIRMATION = "new_confirmation"
    UNAVAILABLE = "read_unavailable"
    UNSUPPORTED = "read_unsupported"


def eligible(hass: HomeAssistant, entry: er.RegistryEntry) -> bool:
    """Only inspect registry metadata, never a State, for selection."""
    reported_class = (
        entry.device_class if entry.device_class is not None
        else entry.original_device_class
    )
    if (
        not entry.entity_id.startswith("sensor.")
        or entry.disabled or entry.hidden or reported_class != "temperature"
    ):
        return False
    name = entry.name or entry.original_name
    if name and name.strip():
        return True
    # A primary device entity can deliberately have no separate entity name.
    if not entry.has_entity_name or not entry.device_id:
        return False
    device = dr.async_get(hass).async_get(entry.device_id)
    device_name = (device.name_by_user or device.name) if device else None
    return bool(device_name and device_name.strip())


def candidate_ids(hass: HomeAssistant) -> dict[str, str]:
    """Snapshot the editable IDs and corresponding stable registry IDs."""
    return {
        entry.entity_id: entry.id
        for entry in er.async_get(hass).entities.values()
        if eligible(hass, entry)
    }


def source_entry(hass: HomeAssistant, identifier: str) -> er.RegistryEntry | None:
    """Resolve one eligible registry record, not a state or a name search."""
    entry = er.async_get(hass).async_get(identifier)
    return entry if entry is not None and eligible(hass, entry) else None


def selected_entry(hass: HomeAssistant, registry_id: str) -> er.RegistryEntry | None:
    """An installed selection must resolve by immutable registry ID."""
    entry = source_entry(hass, registry_id)
    return entry if entry is not None and entry.id == registry_id else None


class Selection:
    """Keep the selected registry identity, not a reusable entity name."""

    def __init__(self, hass: HomeAssistant, selected: str) -> None:
        self.hass = hass
        self.selected: str | None = selected

    def revoke(self) -> None:
        self.selected = None

    def read(self) -> Temperature | ReadFailure:
        if self.selected is None:
            return ReadFailure.NEW_CONFIRMATION
        entry = selected_entry(self.hass, self.selected)
        if entry is None:
            return ReadFailure.NEW_CONFIRMATION
        # Synchronous on the Core event loop: no await between check and lookup.
        state = self.hass.states.get(entry.entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            # Core can restore an unavailable state before metadata is known.
            return ReadFailure.UNAVAILABLE
        if state.attributes.get(ATTR_DEVICE_CLASS) != "temperature":
            return ReadFailure.UNSUPPORTED
        if not _DECIMAL.fullmatch(state.state):
            return ReadFailure.UNSUPPORTED
        reported = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        if not isinstance(reported, str) or reported not in UnitOfTemperature:
            return ReadFailure.UNSUPPORTED
        return Temperature(Decimal(state.state), UnitOfTemperature(reported))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[Selection]) -> bool:
    entry.runtime_data = Selection(hass, entry.data["registry_id"])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[Selection]) -> bool:
    entry.runtime_data.revoke()
    return True
