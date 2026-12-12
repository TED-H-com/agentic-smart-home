"""The fixture uses Core's native entity selector, not a new picker."""

import probatio

from homeassistant.config_entries import ConfigFlow
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from . import DOMAIN, ENTITY_IDS, fixture_entry


class FixtureFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            selected = fixture_entry(self.hass, user_input["entity"])
            if selected is not None:
                return self.async_create_entry(
                    title="Agentic fixture selection", data={"registry_id": selected.id}
                )
            errors["entity"] = "not_available"
        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema({
                probatio.Required("entity"): EntitySelector(
                    EntitySelectorConfig(include_entities=list(ENTITY_IDS))
                )
            }),
            errors=errors,
        )
