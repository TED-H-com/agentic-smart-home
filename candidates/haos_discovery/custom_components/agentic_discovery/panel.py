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


def preview(hass: HomeAssistant, msg: dict[str, Any]) -> dict[str, Any]:
    """No write capability. Validate concrete targets rather than accepting YAML."""
    from homeassistant.components import automation
    from homeassistant.components.automation.const import DATA_COMPONENT
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    from .recipes import SENSOR, compile_rule, decode_rule, recipe

    def area(entity_id: str) -> str | None:
        registered = er.async_get(hass).async_get(entity_id)
        if not registered:
            return None
        if registered.area_id:
            return registered.area_id
        if registered.device_id and (device := dr.async_get(hass).async_get(registered.device_id)):
            return device.area_id
        return None

    try:
        light = msg["light"]
        when = msg["when"]
        entity = er.async_get(hass).async_get(light)
        if not entity or not entity.device_id or entity.entity_id != light:
            return {"status": "missing"}
        plan = recipe(light, when, msg.get("on_date", ""), entity.device_id)
        if not supported() or "automation" not in hass.config.components:
            return {"status": "unsupported"}
        if not (state := hass.states.get(light)) or state.state not in {"off", "on"}:
            return {"status": "missing"}
        if SENSOR.fullmatch(when) and (
            not area(light) or area(light) != area(when)
            or not (sensor := hass.states.get(when)) or sensor.state not in {"off", "on"}
            or sensor.attributes.get("device_class") not in {"motion", "occupancy"}
        ):
            return {"status": "missing"}
        previous = None
        if "before" in msg:
            decoded = decode_rule(msg["before"])
            if not decoded:
                return {"status": "changed"}
            previous = decoded[0]
        config = compile_rule(plan, previous)
    except (TypeError, KeyError, ValueError):
        return {"status": "invalid"}
    references = sorted(automation.automations_with_entity(hass, light))
    activity: dict[str, str] = {}
    for entity_id in references:
        if state := hass.states.get(entity_id):
            activity[entity_id] = state.state
        entity_rule = hass.data[DATA_COMPONENT].get_entity(entity_id)
        raw = getattr(entity_rule, "raw_config", None)
        if isinstance(raw, dict) and (existing := decode_rule(raw)) and existing[0] == plan:
            return {"status": "duplicate", "entity": entity_id}
    return {"config": config, "references": references, "activity": activity}


async def suggest(hass: HomeAssistant, light: str) -> dict[str, Any]:
    """Read only the selected light, on demand. Aggregate off the event loop."""
    from datetime import timedelta

    from homeassistant.components.recorder import get_instance, history
    from homeassistant.util import dt as dt_util

    from .recipes import ENTITY, pattern

    if ("recorder" not in hass.config.components or not ENTITY.fullmatch(light)
            or not hass.states.get(light)):
        return {"status": "empty"}

    def read() -> dict[str, Any]:
        end = dt_util.utcnow()
        data = history.get_significant_states(hass, end - timedelta(days=7), end, [light], no_attributes=True)
        return pattern((dt_util.as_local(s.last_changed), s.state)
                       for s in data.get(light, ()) if not isinstance(s, dict))

    return await get_instance(hass).async_add_executor_job(read)


async def backtest(hass: HomeAssistant, light: str, when: str, on_date: str) -> dict[str, Any]:
    """Opt-in. Read only the selected light and optional sensor for one day."""
    from datetime import datetime, timedelta
    from functools import partial

    from homeassistant.components.recorder import get_instance, history
    from homeassistant.helpers.sun import get_astral_event_date
    from homeassistant.util import dt as dt_util

    from .recipes import SENSOR, replay

    end = dt_util.utcnow()
    start = end - timedelta(hours=24)
    ids = [light, when] if SENSOR.fullmatch(when) else [light]
    fetch = partial(history.get_significant_states, hass, start, end, ids, no_attributes=True)
    data = await get_instance(hass).async_add_executor_job(fetch)
    rows = [(s.last_changed.timestamp(), s.state) for s in data.get(light, ()) if not isinstance(s, dict)]
    if not rows:
        return {"status": "empty"}
    times = []
    if len(ids) == 2:
        last = None
        for state in data.get(when, ()):
            if isinstance(state, dict):
                continue
            if last == "off" and state.state == "on" and state.last_changed >= start:
                times.append(state.last_changed.timestamp())
            last = state.state
        if last is None:
            return {"status": "empty"}
    else:
        day = dt_util.as_local(start).date()
        while day <= dt_util.as_local(end).date():
            if when == "sunset":
                instant = get_astral_event_date(hass, "sunset", day)
            else:
                local = datetime.combine(day, datetime.min.time(), tzinfo=dt_util.as_local(end).tzinfo)
                hour, minute = map(int, when.split(":"))
                wall = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
                instant = dt_util.as_utc(wall)
                if dt_util.as_local(instant).hour != hour or wall.utcoffset() != wall.replace(fold=1).utcoffset():
                    return {"status": "ambiguous"}
            if instant and start <= instant < end and (not on_date or on_date == day.isoformat()):
                times.append(instant.timestamp())
            day += timedelta(days=1)
    return {"status": "estimate", **replay(rows, times)}


@websocket_api.websocket_command({
    probatio.Required("type"): "agentic_discovery/guide",
    probatio.Required("action"): str,
    probatio.Optional("rule"): str,
    probatio.Optional("language"): str,
    probatio.Optional("ticket"): str,
    probatio.Optional("light"): str,
    probatio.Optional("when"): str,
    probatio.Optional("on_date"): str,
    probatio.Optional("before"): dict,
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
                        for item, info in api.snapshot(once=True).distinguishable().items()],
            "supported": supported(), "counts": api.verification(linked),
            "linked": sorted(linked), "protocols": api.protocols(),
        }
        if offer := api.offer(origin.user_id):
            result["offer"] = {"labels": offer.labels, "ticket": offer.ticket}
    elif action in {"approve", "reject"}:
        if action == "approve":
            approved = await api.approve(context, msg.get("ticket", ""))
            result = {"status": "stale" if approved.error else "submitted", "result": approved.data}
        elif origin.user_id and (offer := api.offer(origin.user_id)) and offer.ticket == msg.get("ticket"):
            del api.offers[origin.user_id]
            result = {"status": "cancelled"}
        else:
            result = {"status": "stale"}
    elif action == "explain":
        result = await api.explain(msg.get("rule", ""), msg.get("language", "").startswith("zh"))
        await api.check_access(context)
    elif action == "decode":
        from .recipes import decode_rule

        decoded = decode_rule(msg.get("before", {}))
        result = {"plan": decoded[0], "previous": decoded[1]} if decoded else {"status": "changed"}
    elif action == "suggest":
        result = await suggest(hass, msg.get("light", ""))
        await api.check_access(context)
    elif action == "replay":
        if "recorder" not in hass.config.components or "config" not in preview(hass, msg):
            result = {"status": "empty"}
        else:
            result = await backtest(hass, msg["light"], msg["when"], msg.get("on_date", ""))
            await api.check_access(context)
    elif action in {"preview", "reserve"}:
        result = preview(hass, msg)
        if action == "reserve" and "config" in result:
            # Serialise sidebar saves per light across tabs. If a browser
            # vanishes during POST, allow time for HA to reload its config.
            now = monotonic()
            api.saves = {k: v for k, v in api.saves.items() if v[0] > now}
            if msg["light"] in api.saves or len(api.saves) >= 32:
                result = {"status": "busy"}
            else:
                result["ticket"] = ticket = token_urlsafe(24)
                api.saves[msg["light"]] = (now + 90, ticket)
    elif action == "release":
        key = msg.get("light", "")
        if (lease := api.saves.get(key)) and lease[1] == msg.get("ticket"):
            del api.saves[key]
        result = {"status": "done"}
    elif action == "refresh":
        result = {"status": await api.refresh(context)}
    elif action == "review":
        target = next(((item, info) for item, info in api.snapshot(once=True).distinguishable().items()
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
              or not (current := api.snapshot(once=True).distinguishable().get(review.target))
              or review.target.label(current) != review.label):
            result = {"status": "stale"}
        else:
            answer = await api.enroll(context, (review.target,), once=True, labels=(review.label,),
                                      stop=lambda: review.expires <= monotonic() or api.entry.options is not review.policy)
            result = {"status": "busy" if answer.error else "submitted", "result": answer.data}
    else:
        connection.send_error(msg["id"], "invalid", "Unknown command")
        return
    connection.send_result(msg["id"], result)
