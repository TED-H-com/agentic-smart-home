"""Admin-only discovery and enrollment via Home Assistant's own flow manager."""

import asyncio
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from itertools import islice
from secrets import token_urlsafe
from time import monotonic
from time import monotonic as proposal_clock

from homeassistant.components.http import KEY_HASS_REFRESH_TOKEN_ID
from homeassistant.components.websocket_api import current_connection
from homeassistant.config_entries import (
    DEFAULT_DISCOVERY_UNIQUE_ID,
    DISCOVERY_SOURCES,
    ConfigEntry,
    ConfigEntryState,
    ConfigFlowResult,
)
from homeassistant.const import Platform, __version__
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, UnknownFlow
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import device_registry, llm
from homeassistant.helpers.http import current_request
from homeassistant.loader import IntegrationNotLoaded, async_get_loaded_integration
from homeassistant.util.json import JsonObjectType

DOMAIN = "agentic_discovery"
# These built-in confirmation steps create the entry on {}. Never advance
# credentials, reauth, user-started, or arbitrary third-party config flows.
RULES = {
    "ipp": ("zeroconf_confirm", {"zeroconf"}),
    "wled": ("zeroconf_confirm", {"zeroconf"}),
    "shelly": ("confirm_discovery", {"zeroconf"}),
    "yeelight": ("discovery_confirm", {"zeroconf", "ssdp", "dhcp", "homekit"}),
}
# The only Core releases on which this integration adds devices.
SUPPORTED_CORES = ("2026.12.2", "2026.12.3", "2026.12.4")
BATCH_LIMIT = 16
REVIEW_LIMIT = 128
BATCH_SECONDS = 30
ITEM_SECONDS = 15
REFRESH_SECONDS = 2


def supported() -> bool:
    """Whether this Core may add devices. The version is read on each call."""
    return __version__ in SUPPORTED_CORES


def unsupported() -> dict[str, str]:
    """Placeholders for the translated settings warning. Empty where adding is on."""
    if supported():
        return {}
    return {"version": __version__, "versions": " / ".join(SUPPORTED_CORES)}


def adding_off(zh: bool) -> str:
    """Say that this Core cannot add devices. Empty where it can."""
    if supported():
        return ""
    *earlier, last = SUPPORTED_CORES
    if zh:
        versions = f"{'、'.join(earlier)} 與 {last}" if earlier else last
        return f"這個 Core 版本（{__version__}）不開放加入裝置，只在 Core {versions} 開放；盤點與核對仍可使用。"
    versions = f"{', '.join(earlier)} and {last}" if earlier else last
    return (f"Adding devices is off on Core {__version__}. This integration adds devices only on "
            f"Core {versions}. Scanning and checks still work.")


def session_id() -> str | None:
    """Opaque session binding. Never send this value to clients or models."""
    token: str | None = None
    if (connection := current_connection.get()) is not None:
        token = connection.refresh_token_id
    elif (request := current_request.get()) is not None:
        token = request.get(KEY_HASS_REFRESH_TOKEN_ID)
    return token


def _signed_out(hass: HomeAssistant) -> bool:
    token = session_id()
    return token is not None and hass.auth.async_get_refresh_token(token) is None


@dataclass(frozen=True, slots=True)
class Candidate:
    flow_id: str
    domain: str
    source: str
    unique_id: str

    def spoken(self) -> str:
        suffix = "".join(c for c in self.unique_id[-6:] if c.isalnum())
        return f"{self.domain.upper()} · {suffix}"

    def label(self, info: ConfigFlowResult) -> str:
        """Untrusted labels are display-only, never selectors or instructions."""
        names = info["context"].get("title_placeholders") or {}
        names = names if isinstance(names, dict) else {}
        name = str(names.get("name") or names.get("model") or self.domain)
        plain = "".join(c for c in name[:60] if c.isprintable())
        suffix = "".join(c for c in self.unique_id[-6:] if c.isalnum())
        return f"{self.domain} · {plain} · {suffix}"


@dataclass(frozen=True, slots=True)
class Inventory:
    discovered: int
    ready: dict[Candidate, ConfigFlowResult]
    unapproved: Counter[str]
    # Approved discoveries that someone already opened. They stay manual.
    opened: int

    def distinguishable(self, *, spoken: bool = False) -> dict[Candidate, ConfigFlowResult]:
        """Count across the whole list, including options on the next page."""
        keys = {c: (c.spoken() if spoken else c.label(f)).casefold() for c, f in self.ready.items()}
        counts = Counter(keys.values())
        return {c: f for c, f in self.ready.items() if counts[keys[c]] == 1}

    @property
    def unapproved_label(self) -> str:
        return ", ".join(f"{domain.upper()} × {count}" for domain, count in sorted(self.unapproved.items()))


@dataclass(frozen=True, slots=True)
class Offer:
    ticket: str
    expires: float
    policy: object
    targets: tuple[Candidate, ...]
    labels: tuple[str, ...]
    extra: int


@dataclass(kw_only=True)
class DiscoveryAPI(llm.API):
    entry: ConfigEntry
    offers: dict[str, Offer] = field(default_factory=dict)
    saves: dict[str, tuple[float, str]] = field(default_factory=dict)
    chats: dict[int, object] = field(default_factory=dict)
    reviews: dict[int, object] = field(default_factory=dict)
    attempted: set[str] = field(default_factory=set)
    submitted_devices: set[tuple[str, str]] = field(default_factory=set)
    busy: bool = False
    reading_history: bool = False
    next_refresh: float = 0
    stopped: asyncio.Event = field(default_factory=asyncio.Event)
    inflight: asyncio.Task[ConfigFlowResult] | None = None

    def finished(self, item: Candidate, task: asyncio.Task[ConfigFlowResult]) -> None:
        if self.inflight is task:
            self.inflight = None
        # Observe errors even after a chat disconnect.
        if task.cancelled() or task.exception() is not None:
            return
        result = task.result()
        # A slow driver can finish after the caller stopped waiting. Only a
        # confirmed entry takes over the replay guard.
        if result["type"] is FlowResultType.CREATE_ENTRY and result["result"].unique_id == item.unique_id:
            self.submitted_devices.discard((item.domain, item.unique_id.casefold()))

    def external(self) -> bool:
        """Preview. External models may add devices only after an explicit opt-in."""
        options = self.entry.options
        return bool(supported() and options.get("domains") and options.get("external"))

    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        tools: list[llm.Tool] = [Scan(self)]
        prompt = (
            "Scan first. Report loaded entries separately from devices, "
            "and direct manual setup to Settings > Devices & services. "
            "Discovery is partial. Never ask for pairing secrets in chat."
        )
        if self.external():
            tools.append(Connect(self))
            prompt += " On an explicit request, connect_home only proposes devices. Tell the user to review in the Agentic Home sidebar."
        else:
            prompt += " This API cannot add devices. Adding is done in Settings or by the Agentic Home assistant."
        return llm.APIInstance(api=self, llm_context=llm_context, tools=tools, api_prompt=prompt)

    def current(self) -> bool:
        return self.entry.state is ConfigEntryState.LOADED and self.entry.runtime_data is self

    async def admin(self, context: llm.LLMContext) -> bool:
        request = context.context
        return bool(
            request and request.user_id
            and (user := await self.hass.auth.async_get_user(request.user_id))
            and user.is_active and user.is_admin and not _signed_out(self.hass)
        )

    async def check_access(self, context: llm.LLMContext) -> None:
        if not await self.admin(context) or not self.current():
            raise Unauthorized(context=context.context)

    def taken(self, domain: str) -> set[str]:
        return {
            entry.unique_id.casefold() for entry in self.hass.config_entries.async_entries(domain)
            if isinstance(entry.unique_id, str)
        }

    def candidate(self, flow: ConfigFlowResult, known: dict[str, set[str]] | None = None, *,
                  once: bool = False) -> Candidate | None:
        domain = flow["handler"]
        source = flow["context"].get("source", "")
        uid = flow["context"].get("unique_id")
        if (
            not supported() or domain not in RULES
            or (not once and domain not in self.entry.options.get("domains", ()))
            or flow.get("step_id") != RULES[domain][0] or source not in RULES[domain][1]
            or not isinstance(uid, str) or not uid or uid == DEFAULT_DISCOVERY_UNIQUE_ID
            or flow["flow_id"] in self.attempted or (domain, uid.casefold()) in self.submitted_devices
            # Core marks a discovery as soon as anyone opens it, in settings or
            # through us, and keeps it after the device stops announcing
            # itself. IPP would then create the entry without contacting it.
            or flow["context"].get("dismiss_protected")
        ):
            return None
        # Core compares identities literally. One device may announce the
        # same identifier in another letter case on a second service.
        if known is None:
            used = self.taken(domain)
        else:
            if domain not in known:
                known[domain] = self.taken(domain)
            used = known[domain]
        if uid.casefold() in used:
            return None
        try:
            if not async_get_loaded_integration(self.hass, domain).is_built_in:
                return None
        except IntegrationNotLoaded:
            return None
        return Candidate(flow["flow_id"], domain, source, uid)

    def recheck(self, item: Candidate, *, once: bool = False) -> ConfigFlowResult | None:
        """Revalidate only the target, retaining the duplicate and replay guards."""
        current = None
        identity = item.unique_id.casefold()
        for flow in self.hass.config_entries.flow.async_progress():
            if flow["handler"] != item.domain or flow["context"].get("source") not in DISCOVERY_SOURCES:
                continue
            uid = flow["context"].get("unique_id")
            if not isinstance(uid, str) or uid.casefold() != identity:
                continue
            if current is not None or flow["flow_id"] != item.flow_id:
                return None
            current = flow
        return current if current and self.candidate(current, once=once) == item else None

    def snapshot(self, *, once: bool = False) -> Inventory:
        pending = [
            f for f in self.hass.config_entries.flow.async_progress()
            if f["context"].get("source") in DISCOVERY_SOURCES
        ]
        # A second advertisement may replace a flow ID during driver setup.
        # Neither a duplicate identity nor an uncertain write can be auto-retried.
        identities = Counter(
            (f["handler"], uid.casefold()) for f in pending
            if isinstance(uid := f["context"].get("unique_id"), str)
        )
        known: dict[str, set[str]] = {}
        if self.attempted:
            self.attempted.intersection_update(f["flow_id"] for f in pending)
        # Empty discovery windows do not settle an uncertain driver write.
        # Only a confirmed entry can take over its replay guard.
        ready = {
            item: f for f in pending
            if (item := self.candidate(f, known, once=once)) and identities[item.domain, item.unique_id.casefold()] == 1
        }
        disabled = RULES.keys() - self.entry.options.get("domains", ())
        unapproved = Counter(f["handler"] for f in pending if f["handler"] in disabled)
        approved = RULES.keys() - disabled

        def has_entry(flow: ConfigFlowResult) -> bool:
            if not isinstance(uid := flow["context"].get("unique_id"), str):
                return False
            if (domain := flow["handler"]) not in known:
                known[domain] = self.taken(domain)
            return uid.casefold() in known[domain]

        # Our own submissions are reported in the batch result instead, also
        # those of an instance from before a reload, whose entry exists already.
        opened = sum(
            1 for f in pending if f["handler"] in approved
            and f["context"].get("dismiss_protected") and f["flow_id"] not in self.attempted and not has_entry(f)
        )
        return Inventory(len(pending), ready, unapproved, opened)

    def model_offer(self, context: llm.LLMContext) -> llm.ToolResult:
        if not self.external() or not context.context or not (owner := context.context.user_id):
            return llm.ToolResult(data={"disabled": True, "loaded": 0}, error=True)
        if self.busy or (self.inflight is not None and not self.inflight.done()):
            return llm.ToolResult(data={"busy": True, "loaded": 0}, error=True)
        inventory = self.snapshot()
        targets = tuple(islice(inventory.distinguishable(), BATCH_LIMIT))
        self.offers.pop(owner, None)
        if targets:
            labels = tuple(item.label(inventory.ready[item]) for item in targets)
            if len(self.offers) >= 32:
                self.offers.pop(next(iter(self.offers)))
            self.offers[owner] = Offer(token_urlsafe(24), proposal_clock() + 90, self.entry.options,
                                       targets, labels, len(inventory.ready) - len(targets))
        return llm.ToolResult(data={"loaded": 0, "pending_approval": len(targets),
                                    "manual": inventory.discovered - len(inventory.ready)})

    def offer(self, owner: str | None) -> Offer | None:
        if not owner or not (pending := self.offers.get(owner)):
            return None
        if not self.external() or pending.policy is not self.entry.options or pending.expires <= proposal_clock():
            self.offers.pop(owner, None)
            return None
        return pending

    async def approve(self, context: llm.LLMContext, ticket: str) -> llm.ToolResult:
        """Only the local panel receives this single-use ticket, never the requesting tool."""
        await self.check_access(context)
        owner = context.context.user_id if context.context else None
        if not owner or not (pending := self.offer(owner)) or ticket != pending.ticket:
            return llm.ToolResult(data={"stale": True, "loaded": 0}, error=True)
        del self.offers[owner]
        result = await self.enroll(
            context, pending.targets, labels=pending.labels,
            stop=lambda: self.entry.options is not pending.policy or pending.expires <= proposal_clock(),
        )
        if not result.error:
            remaining = result.data["remaining"]
            assert isinstance(remaining, int)
            result.data["remaining"] = remaining + pending.extra
        return result

    async def enroll(
        self, context: llm.LLMContext, reviewed: tuple[Candidate, ...] | None = None,
        stop: Callable[[], bool] | None = None, *, once: bool = False,
        labels: tuple[str, ...] = (), spoken: bool = False,
    ) -> llm.ToolResult:
        """Submit only an explicitly reviewed immutable set."""
        policy = self.entry.options
        deadline = monotonic() + BATCH_SECONDS
        await self.check_access(context)
        # Only a single immutable target reviewed in a local interface can
        # bypass a persistent family grant. No model tool accepts this flag.
        if once and (reviewed is None or len(reviewed) != 1):
            return llm.ToolResult(data={"review_required": True, "loaded": 0}, error=True)
        if reviewed is None:
            return llm.ToolResult(data={"disabled": True, "loaded": 0}, error=True)
        if self.busy or (self.inflight is not None and not self.inflight.done()):
            return llm.ToolResult(data={"busy": True, "loaded": 0}, error=True)
        self.busy = True
        try:
            inventory = self.snapshot(once=once)
            eligible = inventory.distinguishable(spoken=spoken) if once or labels else inventory.ready
            reviewed_labels = dict(zip(reviewed, labels, strict=True)) if labels else {}
            manual = inventory.discovered - len(eligible)
            requested = dict.fromkeys(reviewed)
            ready = [item for item in requested if item in eligible]
            manager = self.hass.config_entries.flow
            loaded = pending = uncertain = skipped = sent = 0
            limit = REVIEW_LIMIT
            for item in ready[:limit]:
                if not await self.admin(context):
                    raise Unauthorized(context=context.context)
                # A reload, a saved policy or a closed dialog ends the batch
                # and still reports what already loaded.
                budget = deadline - monotonic()
                if budget <= 0 or self.entry.options is not policy or not self.current() or (stop and stop()):
                    break
                # Every target past this point is counted exactly once below.
                sent += 1
                try:
                    # Judge the device again by the rules of the first review. A
                    # second announcement, also in another letter case, may have
                    # arrived while an earlier device was being set up.
                    current = self.recheck(item, once=once)
                    if not current or (labels and item.label(current) != reviewed_labels[item]):
                        skipped += 1
                        continue
                    # Fence replays even on a timeout or caller cancellation.
                    self.attempted.add(item.flow_id)
                    self.submitted_devices.add((item.domain, item.unique_id.casefold()))
                    # Core inserts an entry before first refresh and schedules
                    # its save afterward. Only bound the wait, never that write.
                    task = self.hass.async_create_task(
                        manager.async_configure(item.flow_id, {}), "complete native discovery"
                    )
                    self.inflight = task
                    task.add_done_callback(partial(self.finished, item))
                except UnknownFlow:
                    skipped += 1
                    continue
                # Waiting on the task leaves an already-submitted write with
                # Core even if the caller disappears or our deadline expires.
                done, _ = await asyncio.wait({task}, timeout=min(ITEM_SECONDS, budget))
                if not done:
                    uncertain += 1
                    break
                if task.cancelled():
                    uncertain += 1
                    continue
                if (error := task.exception()) is not None:
                    if isinstance(error, UnknownFlow):
                        skipped += 1
                    else:
                        # Never echo driver exceptions to the model.
                        uncertain += 1
                    continue
                result = task.result()
                if result["type"] is not FlowResultType.CREATE_ENTRY:
                    skipped += 1
                    continue
                created = result["result"]
                if created.unique_id == item.unique_id:
                    self.submitted_devices.discard((item.domain, item.unique_id.casefold()))
                if created.state is ConfigEntryState.LOADED:
                    loaded += 1
                else:
                    pending += 1
            # A target opened, replaced or gone while the batch ran can no
            # longer be sent. It needs review rather than another request.
            if (unsent := ready[sent:]) and self.entry.options is policy and self.current():
                still = self.snapshot(once=once).ready
                skipped += sum(1 for item in unsent if item not in still)
            counts: JsonObjectType = {
                "loaded": loaded, "created_not_loaded": pending, "uncertain": uncertain,
                "manual": manual + skipped, "remaining": len(ready) - loaded - pending - uncertain - skipped,
            }
            counts["review_required"] = len(requested) - len(ready) + skipped
            return llm.ToolResult(data=counts)
        finally:
            self.busy = False

    async def refresh(self, context: llm.LLMContext) -> str:
        """Prompt fresh advertisements on Core's shared mDNS cache and listener."""
        await self.check_access(context)
        if self.stopped.is_set() or "zeroconf" not in self.hass.config.components:
            return "offline"
        from homeassistant.components import zeroconf
        from zeroconf import NotRunningException
        from zeroconf.asyncio import AsyncServiceBrowser

        if (now := monotonic()) < self.next_refresh:
            return "cooldown"
        self.next_refresh = now + 30
        services = [
            "_ipp._tcp.local.", "_ipps._tcp.local.", "_wled._tcp.local.",
            "_miio._udp.local.", "_shelly._tcp.local.", "_http._tcp.local.",
            "_matterc._udp.local.",
        ]
        try:
            shared = await zeroconf.async_get_instance(self.hass)
            # HA handles the responses. Do not retain or forward device names.
            async with AsyncServiceBrowser(shared, services, handlers=[lambda **event: None]):
                try:
                    async with asyncio.timeout(REFRESH_SECONDS):
                        await self.stopped.wait()
                        return "offline"
                except TimeoutError:
                    pass
        except (OSError, NotRunningException):
            return "offline"
        return "requested"

    def verification(self, device_ids: set[str] | None = None) -> dict[str, int]:
        """Check Core's registry after setup without reading household state."""
        registry = device_registry.async_get(self.hass)
        linked: set[str] = set() if device_ids is None else device_ids
        loaded = unloaded = 0
        for domain in (*RULES, "zha", "matter", "bluetooth"):
            for entry in self.hass.config_entries.async_entries(domain, include_ignore=False):
                if entry.state is not ConfigEntryState.LOADED:
                    unloaded += 1
                    continue
                loaded += 1
                # Core keeps the channels of a multi-channel device as child devices.
                linked.update(
                    device.id for device in (
                        *device_registry.async_entries_for_config_entry(registry, entry.entry_id),
                        *device_registry.async_child_entries_for_config_entry(registry, entry.entry_id),
                    ) if not device.disabled
                )
        return {"loaded": loaded, "unloaded": unloaded, "linked": len(linked)}

    async def explain_light(self, query: str, zh: bool, period: str = "recent") -> str:
        """Resolve an exact light. Direct references are clues, never proof of cause."""
        from homeassistant.components.automation import automations_with_entity

        lights = [s for s in self.hass.states.async_all("light")
                  if query.casefold() in {s.entity_id.casefold(), s.name.casefold()}]
        if len(lights) != 1:
            return "請提供唯一燈具名稱或 light. 開頭的 ID。" if zh else "Use a unique light name or light. ID."
        light = lights[0]
        references = sorted(automations_with_entity(self.hass, light.entity_id))
        header = (f"{light.entity_id} 目前狀態 {light.state}。找到 {len(references)} 條直接引用，最多列三條。"
                  "動態目標可能漏列，請核對執行時間與燈具回報。" if zh else
                  f"{light.entity_id} now {light.state}. {len(references)} direct references, showing up to three. "
                  "Dynamic targets may be missed. Compare times with the light history.")
        messages = [header]
        for rule in references[:3]:
            info = await self.explain(rule, zh, period)
            messages.append(rule + " · " + info["message"])
        return "\n".join(messages)

    async def explain(self, query: str, zh: bool, period: str = "recent") -> dict[str, str]:
        """Return recent outcomes, never raw trace variables or driver errors."""
        from homeassistant.components.trace.util import (
            async_get_trace,
            async_list_traces,
        )
        from homeassistant.util import dt as dt_util

        from .explain import MESSAGES, blocked_step, outcome, recent_runs, time_range
        from .recipes import decode_rule

        choices = [s for s in self.hass.states.async_all("automation")
                   if query.casefold() in {s.entity_id.casefold(), s.name.casefold()}]
        if len(choices) != 1:
            return {"message": "請在 Agentic Home 選擇一條規則。" if zh else "Select a unique rule in Agentic Home."}
        state = choices[0]
        key = state.attributes.get("id")
        messages = []
        now = dt_util.now()
        try:
            window = time_range(period, now)
        except ValueError:
            return {"message": "請重新選擇時段。" if zh else "Choose a time range again."}
        if window:
            left, right = window
            span = f"{left:%Y-%m-%d %H:%M} – {min(right, now):%Y-%m-%d %H:%M}"
            messages.append(("HA 當地時間 " if zh else "HA local time ") + span)
        if state.state != "on":
            messages.append(MESSAGES["disabled" if state.state == "off" else "unavailable"][int(zh)])
        traces = []
        if key and "trace" in self.hass.config.components:
            traces = await async_list_traces(self.hass, "automation", f"automation.{key}")
        records = recent_runs(traces, now, window)
        if not records:
            messages.append(("此時段沒有保存的執行紀錄，請核對觸發條件與保留筆數。" if zh else
                             "No saved run in this period. Check the trigger and trace retention.")
                            if window else MESSAGES["missing"][int(zh)])
        # Keep separate recent events for different sources. Never substitute
        # a successful remote-control branch for a broken motion trigger.
        sources: dict[str, int] = {}
        for stamp, trace in records:
            start = stamp.isoformat(sep=" ", timespec="seconds")
            source = str(trace.get("trigger") or "")
            number = sources.setdefault(source, len(sources) + 1)
            tag = (f"來源 {number}" if zh else f"Source {number}") if source else "—"
            step = str(trace.get("last_step") or "").split("/")[0]
            if step not in {"condition", "trigger", "action"}:
                step = "—"
            reason = outcome(trace)
            message = f"{start} · {tag} · {step} · {MESSAGES[reason][int(zh)]}"
            if reason == "condition" and isinstance(run_id := trace.get("run_id"), str):
                # Match the configuration captured at run time, never today's edited rule.
                try:
                    detail = await async_get_trace(self.hass, f"automation.{key}", run_id)
                except KeyError:  # Evicted since the summary was read.
                    detail = {}
                raw = detail.get("config")
                if isinstance(raw, dict) and (decoded := decode_rule(raw)):
                    guard = blocked_step(str(trace.get("last_step")), decoded[0], zh)
                    if guard:
                        message += " " + guard
            messages.append(message)
        return {"message": "\n".join(messages), "id": str(key or "")}

    def protocols(self) -> JsonObjectType:
        """Distinguish installed integrations from live scanners and advertised devices."""
        protocols: JsonObjectType = {}
        for key in ("matter", "zha", "bluetooth"):
            entries = self.hass.config_entries.async_entries(key, include_ignore=False)
            protocols[key] = {
                "configured": len(entries),
                "loaded": sum(entry.state is ConfigEntryState.LOADED for entry in entries),
            }
        scanners = advertisements = None
        if "bluetooth" in self.hass.config.components:
            from homeassistant.components import bluetooth

            scanners = bluetooth.async_scanner_count(self.hass, connectable=False)
            advertisements = sum(1 for _ in bluetooth.async_discovered_service_info(self.hass, connectable=False))
        ble = protocols["bluetooth"]
        assert isinstance(ble, dict)
        ble.update({"scanners": scanners, "advertisements": advertisements})
        return protocols

    def counts(self, inventory: Inventory) -> dict[str, int]:
        discovered, ready = inventory.discovered, len(inventory.ready)
        registry = device_registry.async_get(self.hass)
        return {
            "registered": len(registry.devices) + len(registry.child_devices),
            "discovered": discovered, "ready": ready, "manual": discovered - ready,
        }

    def report(self) -> llm.ToolResult:
        inventory = self.snapshot()
        families = Counter(item.domain for item in inventory.ready)
        return llm.ToolResult(data={
            **self.counts(inventory),
            # Approved-family entries of "manual" that someone already opened in Settings.
            "opened": inventory.opened,
            "unapproved": dict(inventory.unapproved),
            "supported_core": supported(), "protocols": self.protocols(),
            "by_integration": {key: families[key] for key in RULES},
        })


class Scan(llm.Tool):
    name = "scan_home"
    description = (
        "Count registered devices, pending discovery flows, eligible confirmations and approved"
        " discoveries someone already opened in Settings, which must be finished by hand."
    )
    integration = DOMAIN
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)

    def __init__(self, api: DiscoveryAPI) -> None:
        self.api = api

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        await self.api.check_access(llm_context)
        return self.api.report()


class Connect(llm.Tool):
    name = "connect_home"
    description = (
        "Request local review of up to 16 approved discoveries. Adds nothing. Takes no arguments and "
        "cannot be narrowed to one device or family. Never retry uncertain results."
    )
    integration = DOMAIN

    def __init__(self, api: DiscoveryAPI) -> None:
        self.api = api

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        await self.api.check_access(llm_context)
        # Core does not validate arguments. A model that sends a filter, a
        # dry-run flag or anything but an empty object expects something else
        # than the whole batch.
        if tool_input.tool_args != {}:
            return llm.ToolResult(data={"unsupported_arguments": True, "loaded": 0}, error=True)
        return self.api.model_offer(llm_context)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[DiscoveryAPI]) -> bool:
    api = DiscoveryAPI(hass=hass, id=DOMAIN, name="Agentic Home Discovery (Preview)", requires_admin=True, entry=entry)
    entry.runtime_data = api
    entry.async_on_unload(api.stopped.set)
    entry.async_on_unload(api.offers.clear)
    entry.async_on_unload(api.reviews.clear)
    entry.async_on_unload(api.saves.clear)
    entry.async_on_unload(api.chats.clear)
    entry.async_on_unload(llm.async_register_api(hass, api))
    if "frontend" in hass.config.components:
        from .panel import register

        await register(api)
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.CONVERSATION])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[DiscoveryAPI]) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, [Platform.CONVERSATION])
