"""Choose which native discovery confirmations the administrator delegates."""

from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from . import DOMAIN, RULES, DiscoveryAPI


def _schema(current: list[str]) -> probatio.Schema:
    return probatio.Schema({
        probatio.Optional("domains", default=[], description={"suggested_value": current}):
            SelectSelector(SelectSelectorConfig(
                options=list(RULES), multiple=True, mode=SelectSelectorMode.LIST,
                translation_key="families",
            ))
    })


class DiscoveryFlow(ConfigFlow, domain=DOMAIN):
    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return DiscoveryOptions()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=_schema([]))
        return self.async_create_entry(title="Agentic Home Discovery", data={}, options=user_input)


class DiscoveryOptions(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self.config_entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="unavailable")
        if user_input is None:
            api: DiscoveryAPI = self.config_entry.runtime_data
            counts = api.report().data
            return self.async_show_form(
                step_id="init", data_schema=_schema(self.config_entry.options.get("domains", [])),
                description_placeholders={
                    key: str(counts[key]) for key in ("registered", "discovered", "ready", "manual")
                },
            )
        return self.async_create_entry(title="", data=user_input)
