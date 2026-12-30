"""Authenticated native sidebar. Static assets contain no household data."""
from dataclasses import dataclass
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic
from typing import Any

import probatio
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm

from . import DOMAIN, Candidate, DiscoveryAPI, supported

PATH = "agentic-home"
ASSET = "/agentic-discovery/guide.js"


@dataclass(frozen=True, slots=True)
class Review:
    ticket: str
    user: str | None
    session: str | None
    expires: float
    policy: object
    target: Candidate
    label: str


async def register(api: DiscoveryAPI) -> None:
    hass = api.hass
    if DOMAIN not in hass.data:
        await hass.http.async_register_static_paths([
            StaticPathConfig(ASSET, str(Path(__file__).with_name("guide.js")), False)
        ])
        websocket_api.async_register_command(hass, guide)
        hass.data[DOMAIN] = True
    await panel_custom.async_register_panel(
        hass, PATH, "agentic-home-guide", sidebar_title="Agentic Home", sidebar_icon="mdi:home-heart",
        module_url=ASSET, require_admin=True,
    )
    api.entry.async_on_unload(lambda: frontend.async_remove_panel(hass, PATH))


@websocket_api.websocket_command({
    probatio.Required("type"): "agentic_discovery/guide",
    probatio.Required("action"): str,
    probatio.Optional("ticket"): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def guide(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    entries = hass.config_entries.async_entries(DOMAIN)
    api: DiscoveryAPI | None = getattr(entries[0], "runtime_data", None) if len(entries) == 1 else None
    if api is None or not api.current():
        connection.send_error(msg["id"], "unavailable", "Reload Agentic Home")
        return
    origin = connection.context(msg)
    context = llm.LLMContext(DOMAIN, origin, None, DOMAIN, None)
    await api.check_access(context)
    action = msg["action"]
    result: dict[str, Any]
    if action == "list":
        linked: set[str] = set()
        result = {
            "devices": [{"id": item.flow_id, "label": item.label(info)}
                        for item, info in api.snapshot(once=True).ready.items()],
            "supported": supported(), "counts": api.verification(linked),
            "linked": sorted(linked), "protocols": api.protocols(),
        }
    elif action == "refresh":
        result = {"status": await api.refresh(context)}
    elif action == "review":
        target = next(((item, info) for item, info in api.snapshot(once=True).ready.items()
                       if item.flow_id == msg.get("ticket")), None)
        if target is None:
            result = {"status": "stale"}
        else:
            candidate, info = target
            label = candidate.label(info)
            ticket = token_urlsafe(24)
            api.reviews[id(connection)] = Review(ticket, origin.user_id, connection.refresh_token_id, monotonic() + 90, api.entry.options, candidate, label)
            if len(api.reviews) > 32:
                old = next(iter(api.reviews))
                del api.reviews[old]
            result = {"ticket": ticket, "label": label}
    elif action in {"confirm", "cancel"}:
        review = api.reviews.pop(id(connection), None)
        if action == "cancel":
            result = {"status": "cancelled"}
        elif (not isinstance(review, Review) or review.user != origin.user_id
              or review.session != connection.refresh_token_id or review.ticket != msg.get("ticket") or review.expires <= monotonic()
              or review.policy is not api.entry.options
              or not (current := api.snapshot(once=True).ready.get(review.target))
              or review.target.label(current) != review.label):
            result = {"status": "stale"}
        else:
            answer = await api.enroll(context, (review.target,), once=True,
                                      stop=lambda: review.expires <= monotonic() or api.entry.options is not review.policy)
            result = {"status": "busy" if answer.error else "submitted", "result": answer.data}
    else:
        connection.send_error(msg["id"], "invalid", "Unknown command")
        return
    connection.send_result(msg["id"], result)
