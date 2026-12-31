"""Authenticated native sidebar. Static assets contain no household data."""
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic
from typing import Any

import probatio
from homeassistant.components import conversation, frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util

from . import DOMAIN, Candidate, DiscoveryAPI, supported
from .recipes import applies, occurrences, utc_instant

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


@dataclass(frozen=True, slots=True)
class Reply:
    owner: str
    session: str | None
    ticket: str
    thread: str
    expires: float


async def chat(api: DiscoveryAPI, origin: Context, connection: websocket_api.ActiveConnection,
               msg: dict[str, Any]) -> dict[str, Any]:
    """Send only to our locally registered agent. The client never supplies a thread or agent."""
    from .conversation import HomeAgent

    agent_id = api.entry.entry_id
    owner = origin.user_id
    value = msg.get("text", "").strip()
    zh = msg.get("language", "").startswith("zh")
    agent = conversation.async_get_agent(api.hass, agent_id)
    if not owner or not isinstance(agent, HomeAgent) or agent.api is not api or not 0 < len(value) <= 512:
        return {"status": "unavailable"}
    key = id(connection)
    previous = api.chats.get(key)
    thread = None
    if "ticket" in msg:
        if (not isinstance(previous, Reply) or previous.ticket != msg["ticket"]
                or previous.owner != owner or previous.session != connection.refresh_token_id
                or previous.expires <= monotonic()):
            return {"status": "expired"}
        thread = previous.thread
    if len(api.chats) >= 32 and key not in api.chats:
        api.chats.pop(next(iter(api.chats)))
    api.chats[key] = marker = object()
    try:
        if proposal := agent.light_proposal(value, zh):
            if thread:
                agent.pending.pop((owner, thread), None)
            return {"message": proposal[0], "plans": proposal[1]}
        answer = await conversation.async_converse(
            api.hass, value, thread, origin, language="zh-Hant" if zh else "en", agent_id=agent_id
        )
        if api.chats.get(key) is not marker:
            return {"status": "superseded"}
        data: dict[str, Any] = {"message": answer.response.speech["plain"]["speech"]}
        if answer.conversation_id and (pending := agent.pending.get((owner, answer.conversation_id))):
            ticket = token_urlsafe(24)
            api.chats[key] = Reply(owner, connection.refresh_token_id, ticket, answer.conversation_id, pending.expires)
            data.update(ticket=ticket, stage=pending.stage)
            if pending.stage == "choose":
                data["choices"] = pending.labels
        return data
    finally:
        if api.chats.get(key) is marker:
            del api.chats[key]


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
    from homeassistant.helpers.sun import get_astral_event_date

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
        plan = recipe(light, when, msg.get("on_date", ""), entity.device_id, msg.get("week", ""))
        if msg.get("device", entity.device_id) != entity.device_id:
            return {"status": "changed"}
        if plan["on_date"] and msg["action"] == "reserve":
            now = dt_util.utcnow()
            instant = utc_instant(date.fromisoformat(plan["on_date"]), when, dt_util.as_local(now).tzinfo)
            if not instant or instant <= now:
                return {"status": "expired"}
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
    result: dict[str, Any] = {"config": config, "references": references, "activity": activity}
    if not SENSOR.fullmatch(when) and msg["action"] != "replay":
        now = dt_util.utcnow()
        end = now + timedelta(days=22)
        if plan["on_date"]:
            end = end.replace(year=9999, month=1, day=1)
        upcoming, uncertain = occurrences(
            now, end, dt_util.DEFAULT_TIME_ZONE, when, plan["on_date"], plan.get("week", ""),
            lambda day: get_astral_event_date(hass, "sunset", day),
        )
        result["upcoming"] = [dt_util.as_local(t).isoformat(timespec="minutes") for t in upcoming]
        result["ambiguous"] = uncertain
    return result


async def suggest(hass: HomeAssistant, light: str) -> dict[str, Any]:
    """Read only the selected light, on demand. Aggregate off the event loop."""

    from homeassistant.components.recorder import get_instance, history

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


async def backtest(hass: HomeAssistant, light: str, when: str, on_date: str, week: str) -> dict[str, Any]:
    """Opt-in. Read only the selected light and optional sensor for one day."""
    from functools import partial

    from homeassistant.components.recorder import get_instance, history
    from homeassistant.helpers.sun import get_astral_event_date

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
            if (last == "off" and state.state == "on" and start <= state.last_changed < end
                    and applies(dt_util.as_local(state.last_changed).date(), on_date, week)):
                times.append(state.last_changed.timestamp())
            last = state.state
        if last is None:
            return {"status": "empty"}
    else:
        instants, ambiguous = occurrences(
            start, end, dt_util.DEFAULT_TIME_ZONE, when, on_date, week,
            lambda day: get_astral_event_date(hass, "sunset", day),
        )
        if ambiguous:
            return {"status": "ambiguous"}
        times = [t.timestamp() for t in instants]
    return {"status": "estimate", **replay(rows, times)}


@websocket_api.websocket_command({
    probatio.Required("type"): "agentic_discovery/guide",
    probatio.Required("action"): str,
    probatio.Optional("rule"): str,
    probatio.Optional("period"): str,
    probatio.Optional("text"): str,
    probatio.Optional("language"): str,
    probatio.Optional("ticket"): str,
    probatio.Optional("light"): str,
    probatio.Optional("when"): str,
    probatio.Optional("on_date"): str,
    probatio.Optional("device"): str,
    probatio.Optional("week"): str,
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
    if action == "chat":
        result = await chat(api, origin, connection, msg)
        await api.check_access(context)
    elif action == "list":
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
        result = await api.explain(msg.get("rule", ""), msg.get("language", "").startswith("zh"),
                                   msg.get("period", "recent"))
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
            result = await backtest(hass, msg["light"], msg["when"], msg.get("on_date", ""), msg.get("week", ""))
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
