"""Disposable lab source activation, not included in the candidate."""

from homeassistant.config_entries import ConfigFlow

from . import DOMAIN


class LabFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="Candidate Acceptance Lab Source", data={})
