"""Choose which native discovery confirmations the administrator delegates."""

from time import monotonic
from typing import Any

import probatio
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import Context, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import llm
from homeassistant.helpers.http import current_request
from homeassistant.helpers.selector import (
    BooleanSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from . import (
    BATCH_LIMIT,
    DOMAIN,
    RULES,
    Candidate,
    DiscoveryAPI,
    session_id,
    unsupported,
)


class _Switch(BooleanSelector):
    """On only for a real true. Core's own switch would read the word "false" as on."""

    def __call__(self, data: Any) -> bool:
        if not isinstance(data, bool):
            raise probatio.Invalid("expected true or false")
        return data


def _schema(
    current: list[str], choices: list[SelectOptionDict] | None = None, external: bool = False
) -> probatio.Schema:
    fields: dict[Any, Any] = {
        probatio.Optional("domains", default=[], description={"suggested_value": current}):
            SelectSelector(SelectSelectorConfig(
                options=list(RULES), multiple=True, mode=SelectSelectorMode.LIST,
                translation_key="families",
            ))
    }
    if choices is not None:
        # Preview. Leaving the key out keeps the saved choice.
        fields[probatio.Optional("external", default=external)] = _Switch()
        fields[probatio.Optional("refresh", default=False)] = _Switch()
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


def _requester() -> llm.LLMContext | None:
    """Identify the administrator whose request Core is serving right now."""
    request = current_request.get()
    user = request.get(KEY_HASS_USER) if request is not None else None
    if user is None:
        return None
    return llm.LLMContext(DOMAIN, Context(user_id=user.id), None, DOMAIN, None)


class DiscoveryOptions(OptionsFlow):
    _targets: dict[str, tuple[Candidate, str]] | None = None
    _owner: tuple[str | None, str | None] | None = None
    _expires = 0.0
    _api: DiscoveryAPI | None = None
    _policy: object = None
    _closed = False

    @callback
    def async_remove(self) -> None:
        # Closing the dialog stops devices that were not submitted yet.
        self._closed = True

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self.config_entry
        if entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="unavailable")
        api: DiscoveryAPI = entry.runtime_data
        saved = entry.options.get("domains", [])
        external = bool(entry.options.get("external"))
        # Core admits only administrators here. Keep that identity so a
        # refresh or a batch is checked again when it runs.
        requester = _requester()
        owner = (requester.context.user_id if requester and requester.context else None, session_id())
        if self._owner is not None and self._owner != owner:
            return self.async_abort(reason="stale")
        if self._api is not None and self._api is not api:
            return self.async_abort(reason="unavailable")
        # Core replaces this immutable mapping on each saved policy change.
        if self._api is not None and self._policy is not entry.options:
            return self.async_abort(reason="stale")
        errors = {}
        if user_input and user_input.get("refresh"):
            if (
                user_input.get("devices") or set(user_input["domains"]) != set(saved)
                or user_input.get("external", external) != external
            ):
                return self.async_abort(reason="separate_refresh")
            if requester is None:
                return self.async_abort(reason="unavailable")
            try:
                status = await api.refresh(requester)
            except Unauthorized:
                return self.async_abort(reason="unavailable")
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
            eligible = inventory.distinguishable()
            if self._targets is None:
                self._targets = {c.flow_id: (c, c.label(info)) for c, info in eligible.items()}
                self._owner = owner
                self._expires = monotonic() + 90
            choices: list[SelectOptionDict] = []
            for target, info in eligible.items():
                if self._targets.get(target.flow_id) != (target, target.label(info)):
                    continue
                choices.append({"label": target.label(info), "value": target.flow_id})
            counts = api.counts(inventory) | api.verification()
            # The frontend shows the warning in the viewer's language. A
            # refresh error takes its place until the form is shown again.
            if gate := unsupported():
                errors.setdefault("base", "unsupported_core")
            return self.async_show_form(
                step_id="init", data_schema=_schema(saved, choices, external), errors=errors,
                description_placeholders={
                    **{key: str(value) for key, value in counts.items()},
                    "unapproved": inventory.unapproved_label or "—", **gate,
                },
            )
        selected = user_input.get("devices", [])
        allowed = user_input.get("external", external) is True
        if not selected:
            return self.async_create_entry(
                title="", data={"domains": user_input["domains"], "external": allowed}
            )
        if (
            not self._targets or not set(selected).issubset(self._targets)
            or len(selected) != len(set(selected)) or monotonic() >= self._expires
            or len(selected) > BATCH_LIMIT or set(user_input["domains"]) != set(saved)
            or allowed != external
        ):
            return self.async_abort(reason="review")
        if requester is None:
            return self.async_abort(reason="unavailable")
        targets = tuple(self._targets[key][0] for key in selected)
        labels = tuple(self._targets[key][1] for key in selected)
        self._targets = {}
        result = await api.enroll(requester, targets, lambda: self._closed or monotonic() >= self._expires,
                                  labels=labels)
        if result.error:
            return self.async_abort(reason="busy")
        loaded = result.data["loaded"]
        assert isinstance(loaded, int)
        return self.async_abort(
            reason="batch", description_placeholders={
                "loaded": str(loaded), "review": str(len(targets) - loaded),
            }
        )
