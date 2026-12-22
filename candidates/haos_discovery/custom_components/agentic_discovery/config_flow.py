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
    BooleanSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from . import BATCH_LIMIT, DOMAIN, RULES, Candidate, DiscoveryAPI


def _schema(current: list[str], choices: list[SelectOptionDict] | None = None) -> probatio.Schema:
    fields: dict[Any, Any] = {
        probatio.Optional("domains", default=[], description={"suggested_value": current}):
            SelectSelector(SelectSelectorConfig(
                options=list(RULES), multiple=True, mode=SelectSelectorMode.LIST,
                translation_key="families",
            ))
    }
    if choices is not None:
        fields[probatio.Optional("refresh", default=False)] = BooleanSelector()
    if choices:
        fields[probatio.Optional("devices")] = SelectSelector(
            SelectSelectorConfig(options=choices, multiple=True, mode=SelectSelectorMode.LIST)
        )
    return probatio.Schema(fields)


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
    _targets: dict[str, Candidate] | None = None
    _api: DiscoveryAPI | None = None
    _policy: object = None

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self.config_entry
        if entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="unavailable")
        api: DiscoveryAPI = entry.runtime_data
        saved = entry.options.get("domains", [])
        if self._api is not None and self._api is not api:
            return self.async_abort(reason="unavailable")
        # Core replaces this immutable mapping on each saved policy change.
        if self._api is not None and self._policy is not entry.options:
            return self.async_abort(reason="stale")
        errors = {}
        if user_input and user_input.get("refresh"):
            if user_input.get("devices") or set(user_input["domains"]) != set(saved):
                return self.async_abort(reason="separate_refresh")
            status = await api.refresh(None)
            if entry.state is not ConfigEntryState.LOADED:
                return self.async_abort(reason="unavailable")
            if api is not entry.runtime_data or self._policy is not entry.options:
                return self.async_abort(reason="stale")
            if status != "requested":
                errors["base"] = status
            self._targets = None
            user_input = None
        if user_input is None:
            self._api = api
            self._policy = entry.options
            inventory = api.snapshot()
            eligible = inventory.ready
            if self._targets is None:
                self._targets = {c.flow_id: c for c in eligible}
            choices: list[SelectOptionDict] = []
            for target, info in eligible.items():
                if self._targets.get(target.flow_id) != target:
                    continue
                names = info["context"].get("title_placeholders") or {}
                name = names.get("name") or names.get("model") or target.domain
                label = f"{target.domain} · {str(name)[:60]} · {target.unique_id[-6:]}"
                choices.append({"label": label, "value": target.flow_id})
            counts = api.counts(inventory) | api.verification()
            return self.async_show_form(
                step_id="init", data_schema=_schema(saved, choices), errors=errors,
                description_placeholders={
                    **{key: str(value) for key, value in counts.items()},
                    "unapproved": inventory.unapproved_label or "—",
                },
            )
        selected = user_input.get("devices", [])
        if not selected:
            return self.async_create_entry(title="", data={"domains": user_input["domains"]})
        if (
            not self._targets or not set(selected).issubset(self._targets)
            or len(selected) > BATCH_LIMIT or set(user_input["domains"]) != set(saved)
        ):
            return self.async_abort(reason="review")
        targets = tuple(self._targets[key] for key in selected)
        self._targets = {}
        result = await api.enroll(None, targets)
        if result.error:
            return self.async_abort(reason="busy")
        loaded = result.data["loaded"]
        assert isinstance(loaded, int)
        return self.async_abort(
            reason="batch", description_placeholders={
                "loaded": str(loaded), "review": str(len(targets) - loaded),
            }
        )
