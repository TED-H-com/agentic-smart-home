"""Disposable Core fixture, not a production custom integration."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
import re

from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_DEVICE_CLASS, ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

DOMAIN = "agentic_read_fixture"
PLATFORM = "agentic_fixture_source"
ENTITY_IDS = (
    "sensor.fixture_temperature",
    "sensor.fixture_replacement",
    "sensor.fixture_canary",
    "sensor.ci_native_hallway_temperature",
    "sensor.ci_native_office_temperature",
    "sensor.ci_unregistered_temperature",
)
# Test-only identities. This branch does not generalize source admission.
_TEST_TEMPLATE = "sensor.ci_native_hallway_temperature"
_TEST_SIBLING = "sensor.ci_native_office_temperature"
# Keep this fixture limited to bounded plain decimals. Do not expand or round values.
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


_BOOT = uuid4().hex


def _metric(event):
    print("AGENTIC_FIXTURE_METRIC", _BOOT, event, flush=True)


_metric("boot")


def fixture_entry(hass: HomeAssistant, identifier: str) -> er.RegistryEntry | None:
    """Resolve one exact registry key. Never search or read all states."""
    entry = er.async_get(hass).async_get(identifier)
    if (
        entry is None
        or entry.platform != ("template" if entry.entity_id in (_TEST_TEMPLATE, _TEST_SIBLING) else PLATFORM)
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

    def read(self) -> Temperature | ReadFailure:
        if self.selected is None:
            return ReadFailure.NEW_CONFIRMATION
        entry = fixture_entry(self.hass, self.selected)
        if entry is None:
            return ReadFailure.NEW_CONFIRMATION
        # Synchronous on the Core event loop: no await between check and lookup.
        _metric({
            "sensor.fixture_temperature": "selected",
            "sensor.fixture_replacement": "replacement",
            "sensor.fixture_canary": "canary",
            _TEST_TEMPLATE: "native",
            _TEST_SIBLING: "replacement",
            "sensor.ci_unregistered_temperature": "canary",
        }[entry.entity_id])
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


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[Probe]) -> bool:
    entry.runtime_data = Probe(hass, entry.data["registry_id"])
    _metric("loaded")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[Probe]) -> bool:
    entry.runtime_data.revoke()
    return True
