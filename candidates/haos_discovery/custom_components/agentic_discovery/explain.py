"""Classify per-run evidence without disclosing traces, states or driver exceptions."""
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
