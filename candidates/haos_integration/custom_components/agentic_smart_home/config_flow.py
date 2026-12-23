"""Home Assistant native setup, reconfigure, and explicit read confirmation."""

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    OptionsFlow,
    UnknownEntry,
)
from homeassistant.core import callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from . import (
    DOMAIN,
    ReadFailure,
    Selection,
    candidate_ids,
    decode_temperature,
    selected_entry,
    source_entry,
)


def _loaded_selection(entry: ConfigEntry[Selection]) -> tuple[Selection, str] | None:
    """Bind both dialogs to the same loaded lifetime and saved registry ID."""
    if entry.state is not ConfigEntryState.LOADED:
        return None
    selection = entry.runtime_data
    selected = selection.selected
    if selected is None or selected != entry.data.get("registry_id"):
        return None
    return selection, selected


class AgenticSmartHomeFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    _replace_from: tuple[Selection, str] | None = None
    _candidate_ids: dict[str, str] | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ReadOnceFlow(config_entry.entry_id)

    def _picker_form(self, step_id: str):
        if self._candidate_ids is None:
            # Snapshot only metadata for the eligible sources. A GET
            # of this flow must never silently bind the form to new records.
            self._candidate_ids = candidate_ids(self.hass)
        if not self._candidate_ids:
            return self.async_abort(reason="no_eligible_sensors")
        return self.async_show_form(
            step_id=step_id,
            data_schema=probatio.Schema({
                probatio.Required("entity"): EntitySelector(
                    EntitySelectorConfig(include_entities=list(self._candidate_ids))
                )
            }),
            last_step=True,
        )

    def _confirmed_candidate(self, entity_id: str):
        if self._candidate_ids is None:
            return None
        candidate = source_entry(self.hass, entity_id)
        if candidate is None or candidate.id != self._candidate_ids.get(entity_id):
            return None
        return candidate

    async def async_step_user(self, user_input=None):
        if user_input is None:
            return self._picker_form("user")
        selected = self._confirmed_candidate(user_input["entity"])
        if selected is None:
            return self.async_abort(reason="candidate_changed")
        return self.async_create_entry(
            title="Agentic Smart Home", data={"registry_id": selected.id}
        )

    async def async_step_reconfigure(self, user_input=None):
        """Swap one synthetic identity through the native entry menu."""
        try:
            entry = self._get_reconfigure_entry()
        except UnknownEntry:
            return self.async_abort(reason="new_confirmation")
        current = _loaded_selection(entry)
        if current is None:
            return self.async_abort(reason="new_confirmation")
        if self._replace_from is not None and self._replace_from != current:
            return self.async_abort(reason="new_confirmation")

        if user_input is None:
            self._replace_from = current
            return self._picker_form("reconfigure")
        if self._replace_from is None:
            return self.async_abort(reason="new_confirmation")
        replacement = self._confirmed_candidate(user_input["entity"])
        if replacement is None:
            return self.async_abort(reason="candidate_changed")
        # Saving data and readiness are separate. Existing read flows also
        # compare the saved ID with the loaded selection before use.
        return self.async_update_reload_and_abort(
            entry, data_updates={"registry_id": replacement.id},
            reload_even_if_entry_is_unchanged=False,
        )


def _dialog_text(text: str) -> str:
    """Render dynamic text literally in the native Markdown dialog."""
    return "".join(
        char if char.isalnum() or char == " " else f"&#{ord(char)};"
        for char in text
    )


def _confirmation_label(hass, source) -> str:
    """Use selected registry metadata, never a source read, for the label."""
    name = source.name or source.original_name or ""
    device = dr.async_get(hass).async_get(source.device_id) if source.device_id else None
    device_name = (device.name_by_user or device.name) if device else None
    area_id = source.area_id or (device.area_id if device else None)
    area = ar.async_get(hass).async_get_area(area_id) if area_id else None
    # Keep the chosen entity binding separate from the names shown to the user.
    parts = (area.name if area else None, device_name, name)
    return " / ".join(dict.fromkeys(part for part in parts if part))


class ReadOnceFlow(OptionsFlow):
    """Opening and refreshing confirmation do not sample."""

    def __init__(self, entry_id: str) -> None:
        self._entry_id = entry_id
        self._confirmed_against: tuple[Selection, str, str] | None = None
        self._submitted = False

    async def async_step_init(self, user_input=None):
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        if entry is None:
            return self.async_abort(reason="selection_removed")
        binding = _loaded_selection(entry)
        if binding is None:
            return self.async_abort(reason="new_confirmation")
        selection, selected = binding
        source = selected_entry(self.hass, selected)
        if source is None:
            return self.async_abort(reason="selection_unavailable")

        label = _confirmation_label(self.hass, source)
        current = (selection, selected, label)
        if self._confirmed_against is not None and self._confirmed_against != current:
            return self.async_abort(reason="new_confirmation")
        if user_input is None:
            # Config flow initialization and HTTP GET both arrive without input.
            self._confirmed_against = current
            return self.async_show_form(
                step_id="init",
                data_schema=probatio.Schema({}),
                description_placeholders={"sensor": _dialog_text(label)},
                last_step=True,
            )

        if user_input != {} or self._confirmed_against is None or self._submitted:
            return self.async_abort(reason="new_confirmation")
        # No await between the final binding check and this one local lookup.
        self._submitted = True
        value = decode_temperature(self.hass.states.get(source.entity_id))
        if isinstance(value, ReadFailure):
            return self.async_abort(reason=value.value)
        # Use a terminal, transient result for this read. Core never writes
        # ABORT results into options, and the completed flow cannot replay it.
        return self.async_abort(reason="read_complete", description_placeholders={"sample": _dialog_text(value.display())})
