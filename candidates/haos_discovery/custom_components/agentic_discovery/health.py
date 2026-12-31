"""Read-only checks on loaded, locally generated lighting automations."""
import re
from datetime import date, datetime

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .recipes import SENSOR, decode_rule, overlaps, utc_instant

MESSAGES = {
    "ok": ("Checks passed", "檢查通過"),
    "paused": ("Paused", "已暫停"),
    "unavailable": ("Rule unavailable. Check Automations", "規則無法使用，請核對自動化"),
    "external": ("Configuration differs. Review in the HA editor", "設定已不同，請用 HA 編輯器核對"),
    "light": ("Check light availability", "請檢查燈具是否在線"),
    "changed": ("Light identity changed or unverified. Review the device", "無法確認原燈具身分，請核對裝置"),
    "sensor": ("Check the sensor, its type and room", "請核對感測器、類型與房間"),
    "expired": ("One-time schedule has passed. Review or remove", "指定時間已過，請核對或移除"),
    "clock": ("Local time is missing or repeated. Pick another time", "當地時間跳過或重複，請另選時段"),
    "overlap": ("Same trigger and light on shared days. Compare schedules", "相同燈具和觸發條件有重疊日期，請比較排程"),
}


def area(hass: HomeAssistant, entity_id: str) -> str | None:
    """Entity area overrides its device's area."""
    registered = er.async_get(hass).async_get(entity_id)
    if not registered:
        return None
    if registered.area_id:
        return registered.area_id
    if registered.device_id and (device := dr.async_get(hass).async_get(registered.device_id)):
        return device.area_id
    return None


def target_status(hass: HomeAssistant, plan: dict[str, str]) -> str:
    """Apply the same target checks during review and editing."""
    light, when = plan["light"], plan["when"]
    registered = er.async_get(hass).async_get(light)
    if not registered or not (state := hass.states.get(light)) or state.state not in {"off", "on"}:
        return "light"
    if not registered.device_id or registered.device_id != plan["device"]:
        return "changed"
    if SENSOR.fullmatch(when):
        room = area(hass, light)
        sensor = hass.states.get(when)
        if (not room or room != area(hass, when) or not sensor or sensor.state not in {"off", "on"}
                or sensor.attributes.get("device_class") not in {"motion", "occupancy"}):
            return "sensor"
    return "ok"


def date_status(plan: dict[str, str], now: datetime) -> str:
    """Only flag a missed one-time slot, never infer if the light turned on."""
    if not plan["on_date"]:
        return "ok"
    instant = utc_instant(date.fromisoformat(plan["on_date"]), plan["when"], dt_util.DEFAULT_TIME_ZONE)
    if not instant:
        return "clock"
    return "expired" if instant <= now else "ok"


def review_rules(hass: HomeAssistant, zh: bool) -> list[dict[str, str]]:
    """Return one actionable finding per managed rule, never trace data or configuration."""
    from homeassistant.components.automation.const import DATA_COMPONENT

    component = hass.data.get(DATA_COMPONENT)
    active: dict[str, dict[str, str]] = {}
    rows: list[dict[str, str]] = []
    now = dt_util.utcnow()
    for state in hass.states.async_all("automation"):
        key = state.attributes.get("id")
        if not isinstance(key, str) or not re.fullmatch(r"agentic_[0-9a-f]{32}", key):
            continue
        entity = state.entity_id
        raw = getattr(component.get_entity(entity), "raw_config", None) if component else None
        if state.state not in {"off", "on"} or not isinstance(raw, dict):
            status = "unavailable"
        elif raw.get("id") != key or not (decoded := decode_rule(raw)):
            status = "external"
        elif state.state == "off":
            status = "paused"
        else:
            plan = decoded[0]
            status = target_status(hass, plan)
            if status == "ok":
                status = date_status(plan, now)
            if status == "ok":
                active[entity] = plan
        rows.append({"entity": entity, "id": key, "status": status})
    shared = overlaps(active)
    for row in rows:
        if row["entity"] in shared:
            row["status"] = "overlap"
        row["detail"] = MESSAGES[row["status"]][int(zh)]
    return rows


def summary(hass: HomeAssistant, zh: bool) -> str:
    rows = review_rules(hass, zh)
    paused = sum(row["status"] == "paused" for row in rows)
    issues = [row for row in rows if row["status"] not in {"paused", "ok"}]
    heading = (f"已檢查 {len(rows)} 條管家燈光規則，暫停 {paused} 條，需核對 {len(issues)} 條。" if zh else
               f"Checked {len(rows)} Agentic Home light rules. Paused {paused}. Review {len(issues)}.")
    details = [row["entity"] + " · " + row["detail"] for row in issues[:3]]
    if issues:
        details.append("請到側邊欄檢查燈光規則。" if zh else "Open Check light rules in the sidebar.")
    return " ".join([heading, *details])
