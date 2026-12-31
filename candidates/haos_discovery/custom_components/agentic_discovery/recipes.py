"""Small, deterministic light recipes. No services, templates or YAML from users."""
import json
import re
from collections import deque
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
HEADER = "Agentic Home v1 · "
TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
ENTITY = re.compile(r"light\.[a-z0-9_]+")
SENSOR = re.compile(r"binary_sensor\.[a-z0-9_]+")


def recipe(light: str, when: str, on_date: str = "", device: str = "", week: str = "") -> dict[str, str]:
    """The only supported action turns one specific light on."""
    if not all(isinstance(x, str) and len(x) <= 255 for x in (light, when, on_date, device, week)):
        raise ValueError("fields")
    if device and not re.fullmatch(r"[a-zA-Z0-9_-]+", device):
        raise ValueError("device")
    if not ENTITY.fullmatch(light):
        raise ValueError("light")
    if on_date and (not 1900 <= date.fromisoformat(on_date).year <= 9998 or not TIME.fullmatch(when) or date.fromisoformat(on_date).isoformat() != on_date):
        raise ValueError("date")
    if not (when == "sunset" or TIME.fullmatch(when) or SENSOR.fullmatch(when)):
        raise ValueError("trigger")
    if week and (on_date or not re.fullmatch(r"[1-7]{1,6}", week) or week != "".join(sorted(set(week)))):
        raise ValueError("week")
    # Daily rules keep the precise 0.13/0.14 representation for undo and equality.
    plan = {"light": light, "when": when, "on_date": on_date, "device": device}
    if week:
        plan["week"] = week
    return plan


def applies(day: date, on_date: str = "", week: str = "") -> bool:
    """Local date as evaluated by the native HA time condition."""
    return (not week or str(day.isoweekday()) in week) and (not on_date or day.isoformat() == on_date)


def compile_rule(plan: dict[str, str], previous: dict[str, str] | None = None) -> dict[str, Any]:
    """Generate one native automation with one bounded, reversible revision."""
    plan = recipe(**plan)
    if previous is not None:
        previous = recipe(**previous)
        if previous["light"] != plan["light"] or previous["device"] != plan["device"]:
            raise ValueError("target")
    light, when = plan["light"], plan["when"]
    if when == "sunset":
        trigger = {"trigger": "sun", "event": "sunset"}
    elif SENSOR.fullmatch(when):
        trigger = {"trigger": "state", "entity_id": when, "from": "off", "to": "on"}
    else:
        trigger = {"trigger": "time", "at": when + ":00"}
    conditions: list[dict[str, Any]] = [
        {"condition": "state", "entity_id": light, "state": "off", "for": "00:01:00"}
    ]
    if device := plan["device"]:
        conditions.append({"condition": "template", "value_template":
                           "{{ device_id('" + light + "') == '" + device + "' }}"})
    if day := plan["on_date"]:
        conditions.append({"condition": "template", "value_template":
                           "{{ now().date().isoformat() == '" + day + "' and (not this.attributes.get('last_triggered') or as_local(this.attributes.last_triggered).date() != now().date()) }}"})
    alias = f"Agentic Home · {light} · {when}"
    if week := plan.get("week"):
        weekdays = [DAYS[int(n) - 1] for n in week]
        conditions.append({"condition": "time", "weekday": weekdays})
        alias += " · " + ", ".join(weekdays)
    return {
        "alias": alias,
        "description": HEADER + json.dumps([plan, previous], separators=(",", ":")),
        "triggers": [trigger], "conditions": conditions, "mode": "single",
        "actions": [{"action": "light.turn_on", "target": {"entity_id": light}}],
    }


def decode_rule(config: dict[str, Any]) -> tuple[dict[str, str], dict[str, str] | None] | None:
    """Do not overwrite a user's native edits, even if they kept the label."""
    description = config.get("description")
    if not isinstance(description, str) or not description.startswith(HEADER) or len(description) > 2048:
        return None
    try:
        current, previous = json.loads(description[len(HEADER):])
        if compile_rule(current, previous) != {k: v for k, v in config.items() if k != "id"}:
            return None
    except (TypeError, ValueError, KeyError, RecursionError):
        return None
    return current, previous


def replay(states: Iterable[tuple[float, str]], times: Iterable[float],
           details: deque[tuple[float, str]] | None = None) -> dict[str, int]:
    """Merge sorted observations and triggers. Never project simulated actions into history."""
    changes = iter(states)
    change = next(changes, None)
    state = ""
    changed = 0.0
    eligible = skipped = unknown = 0
    for instant in times:
        while change is not None and change[0] <= instant:
            changed, state = change
            change = next(changes, None)
        if state == "off":
            if instant - changed >= 60:
                reason = "eligible"
                eligible += 1
            else:
                reason = "recent_off"
                skipped += 1
        elif state == "on":
            reason = "already_on"
            skipped += 1
        else:
            reason = "unknown"
            unknown += 1
        if details is not None:
            details.append((instant, reason))
    return {"eligible": eligible, "skipped": skipped, "unknown": unknown}


def replay_report(states: Iterable[tuple[float, str]], times: Iterable[float], zone: tzinfo) -> dict[str, Any]:
    """Count every trigger but keep only the last twelve explanations, newest first."""
    recent: deque[tuple[float, str]] = deque(maxlen=12)
    counts = replay(states, times, recent)
    events = [{"time": datetime.fromtimestamp(stamp, zone).isoformat(timespec="seconds"), "reason": reason}
              for stamp, reason in reversed(recent)]
    return {"status": "estimate" if events else "no_events", **counts, "events": events}


def pattern(rows: Iterable[tuple[datetime, str]]) -> dict[str, int | str]:
    """Count one vote per local day per quarter hour. Source is deliberately unknown."""
    buckets: dict[str, set[date]] = {}
    active: set[date] = set()
    previous = ""
    for stamp, state in rows:
        if state == "on" and previous == "off":
            active.add(stamp.date())
            key = f"{stamp.hour:02}:{stamp.minute // 15 * 15:02}"
            buckets.setdefault(key, set()).add(stamp.date())
        previous = state
    best = max((len(days) for days in buckets.values()), default=0)
    winners = [time for time, days in buckets.items() if len(days) == best]
    return {"days": len(active), "matches": best,
            "when": winners[0] if len(winners) == 1 and best >= 3 else ""}


def utc_instant(day: date, clock: str, zone: tzinfo | None) -> datetime | None:
    """No guessed wall times across skipped or repeated local hours."""
    if zone is None or not TIME.fullmatch(clock):
        return None
    hour, minute = map(int, clock.split(":"))
    local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)
    tick = local.astimezone(UTC)
    if local.utcoffset() != local.replace(fold=1).utcoffset() or tick.astimezone(zone) != local:
        return None
    return tick


# Keep a clock explicit. Bare numbers are not times and no request implies a recurrence.
ZH_CLOCK = (r"(?:凌晨|早上|上午|中午|下午|晚上)?\s*(?:[0-9]{1,2}:[0-9]{2}|"
            r"(?:[0-9]{1,2}|[一二兩三四五六七八九十]{1,3})點(?:半|[0-9]{1,2}分)?)")
EN_CLOCK = r"(?:[0-9]{1,2}(?::[0-9]{2})?\s*[ap]\.?m\.?|[0-9]{1,2}:[0-9]{2})"
HOURS = {name: i for i, name in enumerate(["一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"], 1)}
HOURS["兩"] = 2


def clock_time(value: str) -> str | None:
    """Normalize a complete local clock. Reject conflicting day parts rather than shifting days."""
    if en := re.fullmatch(r"([0-9]{1,2})(?::([0-9]{2}))?\s*([ap])\.?m\.?", value):
        hour = int(en[1])
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if en[3] == "p" else 0)
        minute = int(en[2] or 0)
    else:
        zh = re.fullmatch(r"(凌晨|早上|上午|中午|下午|晚上)?\s*([0-9]{1,2}|[一二兩三四五六七八九十]{1,3})"
                          r"(?::([0-9]{2})|點(?:(半)|([0-9]{1,2})分)?)", value)
        if not zh:
            return None
        part = zh[1]
        hour = int(zh[2]) if zh[2].isdigit() else HOURS.get(zh[2], -1)
        minute = int(zh[3] or zh[5] or (30 if zh[4] else 0))
        if part in {"下午", "晚上"} and 1 <= hour <= 11:
            hour += 12
        if part == "凌晨" and hour == 12:
            hour = 0
        bounds = {"凌晨": (0, 5), "早上": (5, 11), "上午": (0, 11), "中午": (12, 12),
                  "下午": (12, 18), "晚上": (18, 23)}
        low, high = bounds.get(part, (0, 23))
        if not low <= hour <= high:
            return None
    return f"{hour:02}:{minute:02}" if minute < 60 else None


ZH_DAY = r"[一二三四五六日天]"
ZH_WEEK = r"每[週周]" + ZH_DAY + r"(?:\s*(?:[、，,和及]\s*[週周]?|[週周]?)" + ZH_DAY + r"){0,6}"
EN_DAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?"
EN_WEEK = r"(?:every )?" + EN_DAY + r"(?:(?:, (?:and )?| and )" + EN_DAY + r"){0,6}"


def named_days(value: str) -> str | None:
    """A weekly recurrence must be explicit. A bare 'Monday' may mean one date."""
    if value.startswith(("每週", "每周")):
        days = [str("一二三四五六日".index(d) + 1) for d in re.findall(ZH_DAY, value.replace("天", "日"))]
    else:
        names = re.findall(EN_DAY, value)
        if not value.startswith("every ") and any(not d.endswith("s") for d in names):
            return None
        days = [str(DAYS.index(d[:3]) + 1) for d in names]
    if not days or len(set(days)) != len(days):
        return None
    return "".join(sorted(days)) if len(days) < 7 else ""


def schedule(text: str, today: date) -> dict[str, str] | None:
    """Match a single explicit request. A result is never authority to save or operate a light."""
    if len(text) > 512:
        return None
    value = " ".join(text.casefold().strip(" 。.").replace("：", ":").split())
    if zh := re.fullmatch(
        r"(?:請|幫我|試算)?\s*(每天|每日|週末|周末|平日|工作日|今天|今晚|明天|明晚|" + ZH_WEEK + r")\s*"
        r"(?:在)?(日落(?:時)?|" + ZH_CLOCK + r")\s*(?:打開|開啟|開)\s*(.{1,180})", value
    ):
        repeat, at, name = zh.groups()
    elif en := re.fullmatch(
        r"(?:please |preview )?(?:turn on|switch on) (.{1,180}?) at "
        r"(sunset|" + EN_CLOCK + r") (?:on )?(weekdays|weekends|daily|every day|today|tomorrow|" + EN_WEEK + r")", value
    ):
        name, at, repeat = en.groups()
    else:
        return None
    week = ""
    on_date = ""
    if repeat in {"平日", "工作日", "weekdays"}:
        week = "12345"
    elif repeat in {"週末", "周末", "weekends"}:
        week = "67"
    elif repeat in {"今天", "今晚", "today", "明天", "明晚", "tomorrow"}:
        on_date = (today + timedelta(days=int(repeat in {"明天", "明晚", "tomorrow"}))).isoformat()
    elif repeat not in {"每天", "每日", "daily", "every day"}:
        selected = named_days(repeat)
        if selected is None:
            return None
        week = selected
    if at in {"日落", "日落時", "sunset"}:
        if on_date:
            return None
        at = "sunset"
    else:
        if repeat in {"今晚", "明晚"} and "點" in at and not at.startswith("晚上"):
            at = "晚上" + at
        clock = clock_time(at)
        if clock is None or (repeat in {"今晚", "明晚"} and int(clock[:2]) < 12):
            return None
        at = clock
    return {"query": name, "when": at, "week": week, "on_date": on_date}


def occurrences(start: datetime, end: datetime, zone: tzinfo, when: str, on_date: str,
                week: str, sunset: Callable[[date], datetime | None],
                limit: int = 3) -> tuple[list[datetime], bool]:
    """Enumerate instants in [start, end), applying days in HA time, including near the date line."""
    instants: set[datetime] = set()
    ambiguous = False
    first, last = start.astimezone(zone).date(), end.astimezone(zone).date()
    if on_date:
        first = last = date.fromisoformat(on_date)
    if when == "sunset":
        # Astral uses UTC days. A local evening may be tomorrow in UTC.
        first -= timedelta(days=1)
        last += timedelta(days=1)
    day = first
    while day <= last and len(instants) < limit:
        if when == "sunset":
            instant = sunset(day)
            if instant and not applies(instant.astimezone(zone).date(), on_date, week):
                instant = None
        elif applies(day, on_date, week):
            instant = utc_instant(day, when, zone)
            if instant is None:
                ambiguous = True
        else:
            instant = None
        if instant and start <= instant < end:
            instants.add(instant)
        if day == last:
            break
        day += timedelta(days=1)
    return sorted(instants), ambiguous


def overlaps(active: dict[str, dict[str, str]]) -> set[str]:
    """Find exact shared triggers without comparing every pair of automations.

    Only pass enabled, usable plans with future dates. A weekday index matches
    repeating plans to one-offs without equating two different Mondays.
    """
    weekly: dict[tuple[str, str, int], str] = {}
    once: dict[tuple[str, str, str], str] = {}
    matches: set[str] = set()
    for key, plan in active.items():
        if plan["on_date"]:
            continue
        for weekday in plan.get("week") or "1234567":
            other = weekly.setdefault((plan["light"], plan["when"], int(weekday)), key)
            if other != key:
                matches.update((key, other))
    for key, plan in active.items():
        if not (day := plan["on_date"]):
            continue
        light, when = plan["light"], plan["when"]
        other = once.setdefault((light, when, day), key)
        if other != key:
            matches.update((key, other))
        if weekly_id := weekly.get((light, when, date.fromisoformat(day).isoweekday())):
            matches.update((key, weekly_id))
    return matches


def conflict_dates(plan: dict[str, str], candidates: dict[str, dict[str, str]]) -> tuple[dict[str, str], str]:
    """Return the shared weekdays or exact date and a strictly smaller weekly alternative.

    A one-off conflict never justifies dropping that weekday every week.
    """
    days = plan.get("week") or "1234567"
    free = set(days)
    shared: dict[str, str] = {}
    for key, other in candidates.items():
        if (other["light"] != plan["light"] or other["device"] != plan["device"]
                or other["when"] != plan["when"]):
            continue
        if stamp := plan["on_date"] or other["on_date"]:
            day = date.fromisoformat(stamp)
            if (applies(day, plan["on_date"], plan.get("week", ""))
                    and applies(day, other["on_date"], other.get("week", ""))):
                shared[key] = stamp
                free.clear()
        elif common := set(days).intersection(other.get("week") or "1234567"):
            shared[key] = "".join(sorted(common))
            free.difference_update(common)
    return shared, "".join(sorted(free)) if shared else ""
