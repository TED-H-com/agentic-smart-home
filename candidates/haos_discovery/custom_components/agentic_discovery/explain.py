"""Classify per-run evidence without disclosing traces, states or driver exceptions."""
from datetime import datetime, timedelta
from heapq import nlargest
from typing import Any

MESSAGES = {
    "disabled": ("Paused. Check whether this rule should be enabled.", "已暫停，請核對是否要啟用。"),
    "missing": ("No saved run. Check the trigger and trace retention.", "沒有保存的執行紀錄，請核對觸發條件與紀錄設定。"),
    "unavailable": ("Rule unavailable. Check the integration.", "規則無法使用，請檢查整合。"),
    "not_triggered": ("The trigger did not match. Check the source.", "未符合觸發要求，請檢查來源。"),
    "condition": ("Triggered, but a condition blocked the action.", "已觸發，但條件未成立，未執行動作。"),
    "error": ("Run failed. Open the trace at the indicated step.", "執行失敗，請查看對應步驟的紀錄。"),
    "stopped": ("Stopped early. Check waits and run mode.", "執行提前停止，請核對等待條件與執行模式。"),
    "running": ("Still running. Check for a wait.", "仍在執行中，請核對是否正在等待。"),
    "finished": ("Run finished. Check the device response separately.", "流程已結束，仍需核對設備是否回應。"),
    "unknown": ("Insufficient evidence. Open the trace.", "證據不足，請查看執行紀錄。"),
}


def outcome(trace: dict[str, Any]) -> str:
    """An absent last_triggered alone never proves a trigger was missed."""
    status = trace.get("script_execution")
    if trace.get("error") or status == "error":
        return "error"
    if trace.get("not_triggered") or status == "not_triggered":
        return "not_triggered"
    if status == "failed_conditions":
        return "condition"
    if status in ("cancelled", "aborted", "failed_single", "failed_max_runs"):
        return "stopped"
    if status == "finished":
        return "finished"
    return "running" if trace.get("state") == "running" else "unknown"


def time_range(period: str, now: datetime) -> tuple[datetime, datetime] | None:
    """Wall-time boundaries in the HA zone. Never silently widen a requested period."""
    if period == "recent":
        return None
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "last_night":
        return midnight - timedelta(hours=6), midnight + timedelta(hours=6)
    if period == "yesterday":
        return midnight - timedelta(days=1), midnight
    if period == "today":
        return midnight, midnight + timedelta(days=1)
    raise ValueError("period")


def recent_runs(traces: list[dict[str, Any]], now: datetime,
                window: tuple[datetime, datetime] | None) -> list[tuple[datetime, dict[str, Any]]]:
    """Handle both in-memory datetime and serialized ISO strings across restarts."""
    selected = []
    for trace in traces:
        timestamp = trace.get("timestamp")
        stamp = timestamp.get("start") if isinstance(timestamp, dict) else None
        try:
            if isinstance(stamp, str):
                stamp = datetime.fromisoformat(stamp)
            if not isinstance(stamp, datetime) or stamp.tzinfo is None:
                continue
            local = stamp.astimezone(now.tzinfo)
            if window and not window[0] <= local < window[1]:
                continue
            if local.timestamp() <= now.timestamp():
                selected.append((local, trace))
        except (ValueError, OverflowError):
            continue
    return nlargest(5, selected, key=lambda row: row[0].timestamp())


def blocked_step(step: str, plan: dict[str, str], zh: bool) -> str:
    """Only classify a failed guard from a verified managed recipe, never raw template text."""
    guards = [("The light was not confirmed off for 60 seconds.", "未能確認燈具連續關閉滿 60 秒。")]
    if plan.get("device"):
        guards.append(("The registered light identity did not match.", "燈具和原先登錄的裝置不符。"))
    if plan.get("on_date"):
        guards.append(("Check the selected date and whether it already ran.", "請核對指定日期及當天是否已執行。"))
    if plan.get("week"):
        guards.append(("The local weekday was outside the schedule.", "當地星期不在指定的排程內。"))
    parts = step.split("/")
    if len(parts) < 2 or parts[0] != "condition" or parts[1] not in {"0", "1", "2"}:
        return ""
    index = int(parts[1])
    return guards[index][int(zh)] if index < len(guards) else ""
