"""Local Home Assistant Assist agent for trusted household setup."""
import asyncio
import re
from dataclasses import dataclass, replace
from itertools import islice
from time import monotonic

from homeassistant.components import conversation
from homeassistant.components.websocket_api import current_connection
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import intent
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import (
    DOMAIN,
    REVIEW_LIMIT,
    Candidate,
    DiscoveryAPI,
    Inventory,
    adding_off,
    session_id,
)
from .intents import classify


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry[DiscoveryAPI], async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([HomeAgent(entry)])


@dataclass(frozen=True, slots=True)
class Proposal:
    expires: float
    policy: object
    targets: tuple[Candidate, ...]
    prompt: object = None
    session: str | None = None
    stage: str = "batch"
    labels: tuple[str, ...] = ()


def _permission_hint(inventory: Inventory, zh: bool) -> str:
    if not inventory.unapproved:
        return ""
    families = inventory.unapproved_label
    if zh:
        return f"偵測到未授權類別（{families}）。說「選一台」可單獨核對。請在「設定 → 裝置與服務」檢查探索權限。"
    return f"Detected but unapproved: {families}. Say list devices to choose one. Review discovery permissions in Settings → Devices & services."


def _opened_hint(inventory: Inventory, zh: bool) -> str:
    if not (count := inventory.opened):
        return ""
    if zh:
        return f"已開啟過的探索（{count} 筆）不會自動加入，請在「設定 → 裝置與服務」完成。"
    return f"Already opened, so not added automatically: {count}. Finish in Settings → Devices & services."


def _hints(inventory: Inventory, zh: bool) -> str:
    return ("" if zh else " ").join(filter(None, (_opened_hint(inventory, zh), _permission_hint(inventory, zh))))


class HomeAgent(conversation.ConversationEntity, conversation.AbstractConversationAgent):
    _attr_name = "Agentic Home"

    def __init__(self, entry: ConfigEntry[DiscoveryAPI]) -> None:
        self.entry = entry
        self.api = entry.runtime_data
        self.pending: dict[tuple[str | None, str], Proposal] = {}
        self._turns: dict[tuple[str | None, str], object] = {}
        self._attr_unique_id = entry.entry_id

    @property
    def supported_languages(self) -> list[str]:
        return ["en", "zh", "zh-Hant", "zh-TW"]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        conversation.async_set_agent(self.hass, self.entry, self)

    async def async_will_remove_from_hass(self) -> None:
        conversation.async_unset_agent(self.hass, self.entry)
        await super().async_will_remove_from_hass()

    async def _async_handle_message(
        self, user_input: conversation.ConversationInput, chat_log: conversation.ChatLog
    ) -> conversation.ConversationResult:
        zh = user_input.language.startswith("zh")
        key = (user_input.context.user_id, chat_log.conversation_id)
        log = chat_log.content
        # Core appends this message before calling the agent. A confirmation
        # counts only as the direct reply to our own question, so a turn that
        # another assistant answered in between withdraws the request.
        if (asked := self.pending.get(key)) and (len(log) < 2 or log[-2] is not asked.prompt):
            del self.pending[key]
        del log
        try:
            reply = await self.answer(user_input, chat_log.conversation_id, zh)
        except Unauthorized:
            reply = "請使用管理員帳號。" if zh else "Please sign in as an administrator."
        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=self.entity_id, content=reply)
        )
        if asked := self.pending.get(key):
            self.pending[key] = replace(asked, prompt=chat_log.content[-1])
        response = intent.IntentResponse(language=user_input.language)
        response.async_set_speech(reply)
        return conversation.ConversationResult(
            response, chat_log.conversation_id, continue_conversation=key in self.pending,
        )

    def light_proposal(self, text: str, zh: bool) -> tuple[str, list[dict[str, str]]] | None:
        """Require a registered target, including when two lights have the same name."""
        from homeassistant.helpers import entity_registry as er
        from homeassistant.util import dt as dt_util

        from .recipes import schedule

        request = schedule(text, dt_util.now().date())
        if not request:
            return None
        query = request.pop("query")
        registry = er.async_get(self.hass)
        plans = []
        for state in self.hass.states.async_all("light"):
            if query not in (state.entity_id.casefold(), state.name.casefold()):
                continue
            entity = registry.async_get(state.entity_id)
            if entity and entity.device_id and state.state in {"off", "on"}:
                plans.append(dict(request, light=state.entity_id, device=entity.device_id))
        if not plans:
            return ("找不到已登錄且在線的燈，請核對名稱或 light. 開頭的 ID。" if zh else
                    "No online registered light matched. Check its name or light. ID."), []
        if len(plans) > 1:
            return ("找到多盞同名燈，請核對設備 ID 再選擇。尚未儲存。" if zh else
                    "Several lights match. Check the device ID and choose one. Nothing saved."), plans
        return ("請在 Agentic Home 側邊欄試算並確認。尚未儲存或開燈。" if zh else
                "Preview and confirm in the Agentic Home sidebar. Nothing saved or switched on."), plans

    async def answer(self, request: conversation.ConversationInput, thread: str, zh: bool) -> str:
        context = request.as_llm_context(DOMAIN)
        key = (request.context.user_id, thread)
        previous = self.pending.pop(key, None)
        api = self.api
        if previous and (previous.session != session_id() or previous.expires <= monotonic()
                         or previous.policy is not self.entry.options):
            previous = None
        # A later message owns this thread even if an older lookup finishes last.
        self._turns[key] = turn = object()
        superseded = "已由較新的訊息取代。" if zh else "Superseded by a newer message."
        try:
            # The text Assist UI needs the subscribe promise to resolve before
            # intent-end. A synchronous reply can share the subscription's
            # WebSocket frame. Give Core's coalescing writer a short flush
            # window after claiming the turn, before rechecking authorization.
            if (connection := current_connection.get()) is not None and connection.can_coalesce:
                await asyncio.sleep(0.01)
            await api.check_access(context)
            if self._turns.get(key) is not turn:
                return superseded
            if proposal := self.light_proposal(request.text, zh):
                return proposal[0]
            action = classify(request.text)
            now = monotonic()
            if action in {"connect", "discover_add"} and (off := adding_off(zh)):
                return off
            if action in {"refresh", "discover_add"}:
                policy = self.entry.options
                refresh_status = await api.refresh(context)
                await api.check_access(context)
                if self._turns.get(key) is not turn:
                    return superseded
                if policy is not self.entry.options:
                    return "授權已改變，請重新提出要求。" if zh else "Permissions changed. Ask again."
                if refresh_status == "offline":
                    return "請啟用 Zeroconf 並檢查網路。" if zh else "Enable Zeroconf and check the network."
                if refresh_status == "cooldown":
                    return "每 30 秒可重新探索一次。" if zh else "Wait 30 seconds between discovery requests."
                action = "scan" if action == "refresh" else "connect"
        finally:
            if self._turns.get(key) is turn:
                del self._turns[key]
        text = request.text.strip().casefold()
        if text.rstrip("?？。.") in {"check light rules", "check my light rules", "檢查燈光規則", "燈光規則健檢"}:
            from .health import summary

            return summary(self.hass, zh)
        if light := re.fullmatch(
            r"(?:why (?:didn['’]t |did not )?(.{1,180}?) (?:turn on|light up)(?: (last night|today|yesterday))?"
            r"|(昨晚|昨天|今天)?(.{1,180}?)(昨晚|昨天|今天)?(?:怎麼沒亮|為什麼沒亮))[?？]?", text
        ):
            period = light[2] or light[3] or light[5]
            if light[3] and light[5] and light[3] != light[5]:
                return "請一次查一個時段。" if zh else "Choose one time range."
            ranges = {"昨晚": "last_night", "last night": "last_night", "昨天": "yesterday", "今天": "today"}
            light_report = await api.explain_light((light[1] or light[4]).strip(), zh,
                                                   ranges.get(period, period or "recent"))
            await api.check_access(context)
            return light_report
        if why := re.fullmatch(r"(?:explain |檢查規則\s*|解釋規則\s*)(.{1,255})", text):
            info = await api.explain(why[1].strip(), zh)
            await api.check_access(context)
            return info["message"]
        family = re.fullmatch(
            r"(?:list |只加(?:入)?|列出)\s*(ipp|printers|印表機|wled|yeelight|shelly)(?:裝置)?", text
        )
        if action == "cancel" and not family:
            return "已取消待確認的要求。" if zh else "Pending request cancelled."
        domain = ("ipp" if family[1] in {"printers", "印表機"} else family[1]) if family else ""
        show = bool(domain) or text in {"list devices", "choose a device", "選一台", "列出裝置"}
        pick = re.fullmatch(r"(?:choose |select |選擇第?|選第?)([1-9][0-9]?)台?", text)
        if show or pick:
            if off := adding_off(zh):
                return off
            if len(self.pending) >= 32:
                self.pending.pop(next(iter(self.pending)))
            choices = api.snapshot(once=True).distinguishable(spoken=True)
            if show:
                displayed = tuple(islice((c for c in choices if not domain or c.domain == domain), 8))
                if not displayed:
                    return ("沒有可單獨加入的裝置。請開啟 Agentic Home。" if zh else
                            "No individual devices ready. Open Agentic Home.")
                # Do not read untrusted advertised names aloud or send them to a model.
                labels = tuple(c.spoken() for c in displayed)
                self.pending[key] = Proposal(monotonic() + 90, self.entry.options, displayed,
                                             session=session_id(), stage="choose", labels=labels)
                listing = ", ".join(f"{i}. {label}" for i, label in enumerate(labels, 1))
                return listing + ("。請說「選第1台」等編號，完整清單在 Agentic Home。" if zh else
                                  ". Say choose 1 or another number. Full list in Agentic Home.")
            assert pick
            index = int(pick[1]) - 1
            if (not previous or previous.stage != "choose" or index >= len(previous.targets)
                    or previous.expires <= monotonic() or previous.policy is not self.entry.options
                    or previous.targets[index] not in choices
                    or previous.labels.count(previous.labels[index]) != 1):
                return ("無法唯一核對，請重新列出裝置或到 Agentic Home 核對。" if zh else
                        "Cannot verify a unique choice. List devices again or open Agentic Home.")
            label = previous.labels[index]
            self.pending[key] = replace(previous, targets=(previous.targets[index],), stage="one",
                                        expires=monotonic() + 90, prompt=None)
            return (f"只加入 {label}，不授權整個類別。90 秒內回覆「確認加入」或「取消」。" if zh else
                    f"Add only {label} without a family grant? Reply confirm add or cancel within 90 seconds.")
        if action == "advice":
            # Worry or a question about adding gets the safeguards, never a proposal.
            off = adding_off(zh)
            if zh:
                return ("加入只處理你在設定裡授權的類別中、不需要帳號密碼的裝置。我會先說要加入幾筆、哪些類別，"
                        "你在 90 秒內回覆「確認加入」才會開始；回覆「取消」或不回覆就不會加入。"
                        f"想先看看有哪些，可以說「掃描家裡的設備」。{off}")
            off = f" {off}" if off else ""
            return ("Adding covers only devices that need no credentials, in the families you approved in Settings. "
                    "I first say how many and which families, and start only if you reply “confirm add” within "
                    f"90 seconds; “cancel” or no reply adds nothing. To see what is there first, say scan home.{off}")
        if action == "connect":
            inventory = api.snapshot()
            ready = inventory.ready
            targets = tuple(islice(ready, REVIEW_LIMIT))
            if not targets:
                if hints := _hints(inventory, zh):
                    return hints
                return ("沒有已授權的待加入裝置。請查看裝置與服務。" if zh else
                        "No approved discoveries. Review Devices & services.")
            if len(self.pending) >= 32:
                self.pending.pop(next(iter(self.pending)))
            self.pending[key] = Proposal(monotonic() + 90, self.entry.options, targets, session=session_id())
            families = ", ".join(sorted({c.domain for c in targets}))
            extra = len(ready) - len(targets)
            opened = _opened_hint(inventory, zh)
            if zh:
                more = f"其餘 {extra} 筆請另外提出要求。" if extra else ""
                return (f"準備加入 {len(targets)} 筆（{families}）。{more}{opened}"
                        "請在 90 秒內回覆「確認加入」或「取消」。")
            more = f" Ask again for the other {extra}." if extra else ""
            opened = f" {opened}" if opened else ""
            return f"Add {len(targets)} ({families})?{more}{opened} Reply “confirm add” within 90 seconds or “cancel”."
        if action == "confirm":
            if previous is None or previous.stage == "choose" or previous.expires <= now or previous.policy is not self.entry.options:
                return "沒有有效的要求，請重新提出。" if zh else "No active request. Ask again."
            outcome = await api.enroll(
                context, previous.targets, once=previous.stage == "one", spoken=True,
                stop=lambda: previous.expires <= monotonic() or previous.policy is not self.entry.options,
            )
            if outcome.error:
                return "仍有工作進行中。" if zh else "A setup is already running."
            data = outcome.data
            loaded = data["loaded"]
            remaining = data["remaining"]
            uncertain = data["uncertain"]
            pending = data["created_not_loaded"]
            review = data["review_required"]
            if zh:
                return (f"已載入 {loaded} 筆，尚未載入 {pending} 筆，結果不確定 {uncertain} 筆，"
                        f"尚未送出 {remaining} 筆，需核對 {review} 筆。請在裝置與服務核對。")
            return (f"{loaded} loaded, {pending} not loaded, {uncertain} uncertain, "
                    f"{remaining} not submitted, {review} for manual review. Check Devices & services.")
        if action in {"matter", "zha", "bluetooth"}:
            status = api.protocols()[action]
            assert isinstance(status, dict)
            # Preview. These steps were checked against Core, not real radios.
            note = "（Preview 引導，尚未經實機驗證。）" if zh else " (Preview guidance, not yet verified on real hardware.)"
            if action == "matter":
                if not status["loaded"]:
                    return ("請先在裝置與服務設定 Matter，再用手機 App 掃描 QR 碼。" if zh else
                            "Set up Matter in Devices & services first, then scan the QR code in the mobile app.") + note
                return ("請在手機 App 新增 Matter 裝置，掃描 QR 碼。請勿傳送配對碼。" if zh else
                        "Choose Add Matter device in the mobile app and scan the QR code. Keep codes out of chat.") + note
            if action == "zha":
                if not status["loaded"]:
                    return ("請先連接 Zigbee 協調器並設定 ZHA。" if zh else
                            "Connect a Zigbee coordinator and set up ZHA first.") + note
                return ("請在 ZHA 選擇新增裝置，然後按裝置配對鍵。" if zh else
                        "Open ZHA, choose Add device, then press the device pairing button.") + note
            if not status["scanners"]:
                return ("請先設定藍牙介面或代理。" if zh else "Set up a Bluetooth adapter or proxy first.") + note
            return ("請讓裝置進入配對模式，再到裝置與服務完成設定。" if zh else
                    "Put the device in pairing mode and finish setup under Devices & services.") + note
        if action == "verify":
            check = api.verification()
            if zh:
                return (f"支援的整合已載入 {check['loaded']} 筆，未載入 {check['unloaded']} 筆，"
                        f"關聯 {check['linked']} 台啟用的裝置。請在裝置頁確認實機連線。")
            return (f"Supported integrations: {check['loaded']} loaded, {check['unloaded']} unloaded, "
                    f"{check['linked']} linked enabled devices. Check physical connectivity on each device page.")
        if action == "scan":
            inventory = api.snapshot()
            report = api.counts(inventory)
            hint = ("" if zh else " ").join(filter(None, (_hints(inventory, zh), adding_off(zh))))
            if zh:
                return (f"已登錄 {report['registered']} 台，待設定 {report['discovered']} 筆，"
                        f"可加入 {report['ready']} 筆，手動處理 {report['manual']} 筆。{hint}")
            return (f"{report['registered']} registered devices, {report['discovered']} pending flows, "
                    f"{report['ready']} ready, {report['manual']} manual. {hint}").rstrip()
        return ("試試「掃描家裡的設備」、「列出裝置」、「列出印表機」、「重新探索」或「全部加入」。Preview：「配對 Matter」、「配對 Zigbee」、「配對藍牙」。"
                if zh else "Try scan home, list devices, list printers, refresh discovery or add approved devices. "
                "Preview: pair Matter, pair Zigbee or pair Bluetooth.")
