"""Home Assistant diagnostics for commissioning, without household identifiers."""

from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant

from . import RULES, DiscoveryAPI


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, config_entry: ConfigEntry[DiscoveryAPI]
) -> dict[str, Any]:
    """Expose only aggregate evidence, even if the settings contain extra keys."""
    state = config_entry.state
    if state is not ConfigEntryState.LOADED:
        return {"entry_state": state.value}
    api = config_entry.runtime_data
    return {
        "entry_state": state.value,
        "approved_families": sorted(RULES.keys() & config_entry.options.get("domains", [])),
        "external_tools": api.external(),
        "mdns_available": "zeroconf" in hass.config.components,
        "setup_in_progress": api.busy or (api.inflight is not None and not api.inflight.done()),
        "discovery": api.report().data,
        "verification": api.verification(),
    }
