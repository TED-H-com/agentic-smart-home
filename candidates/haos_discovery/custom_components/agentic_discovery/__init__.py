"""Admin-only discovery and enrollment via Home Assistant's own flow manager."""

import asyncio
from collections import Counter
from dataclasses import dataclass, field
from time import monotonic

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
SUPPORTED = __version__ in {"2026.12.2", "2026.12.3"}
BATCH_LIMIT = 16
REVIEW_LIMIT = 128
BATCH_SECONDS = 30


@dataclass(frozen=True, slots=True)
class Candidate:
    flow_id: str
    domain: str
    source: str
    unique_id: str


@dataclass(frozen=True, slots=True)
class Inventory:
    discovered: int
    ready: dict[Candidate, ConfigFlowResult]
    unapproved: Counter[str]

    @property
    def unapproved_label(self) -> str:
        return ", ".join(f"{domain.upper()} × {count}" for domain, count in sorted(self.unapproved.items()))


@dataclass(kw_only=True)
class DiscoveryAPI(llm.API):
    entry: ConfigEntry
    attempted: set[str] = field(default_factory=set)
    submitted_devices: set[tuple[str, str]] = field(default_factory=set)
    busy: bool = False
    next_refresh: float = 0
    stopped: asyncio.Event = field(default_factory=asyncio.Event)
    inflight: asyncio.Task[ConfigFlowResult] | None = None

    def finished(self, task: asyncio.Task[ConfigFlowResult]) -> None:
        if self.inflight is task:
            self.inflight = None
        if not task.cancelled():
            task.exception()  # Observe errors even after a chat disconnect.

    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        tools: list[llm.Tool] = [Scan(self)]
        if SUPPORTED and self.entry.options.get("domains"):
            tools.append(Connect(self))
        return llm.APIInstance(
            api=self, llm_context=llm_context, tools=tools,
            api_prompt=(
                "Scan first. Only call connect_home on an explicit request to add all "
                "eligible devices. Report loaded entries separately from devices, "
                "and direct manual setup to Settings > Devices & services. "
                "Discovery is partial. Never ask for pairing secrets in chat."
            ),
        )

    async def check_access(self, context: llm.LLMContext) -> None:
        request = context.context
        if (
            not request or not request.user_id
            or not (user := await self.hass.auth.async_get_user(request.user_id))
            or not user.is_active or not user.is_admin
            or self.entry.state is not ConfigEntryState.LOADED
            or self.entry.runtime_data is not self
        ):
            raise Unauthorized(context=request)

    def candidate(self, flow: ConfigFlowResult) -> Candidate | None:
        domain = flow["handler"]
        source = flow["context"].get("source", "")
        uid = flow["context"].get("unique_id")
        if (
            not SUPPORTED or domain not in RULES
            or domain not in self.entry.options.get("domains", ())
            or flow.get("step_id") != RULES[domain][0] or source not in RULES[domain][1]
            or not isinstance(uid, str) or not uid or uid == DEFAULT_DISCOVERY_UNIQUE_ID
            or flow["flow_id"] in self.attempted or (domain, uid) in self.submitted_devices
            or self.hass.config_entries.async_entry_for_domain_unique_id(domain, uid)
        ):
            return None
        try:
            if not async_get_loaded_integration(self.hass, domain).is_built_in:
                return None
        except IntegrationNotLoaded:
            return None
        return Candidate(flow["flow_id"], domain, source, uid)

    def snapshot(self) -> Inventory:
        pending = [
            f for f in self.hass.config_entries.flow.async_progress()
            if f["context"].get("source") in DISCOVERY_SOURCES
        ]
        # A second advertisement may replace a flow ID during driver setup.
        # Neither a duplicate identity nor an uncertain write can be auto-retried.
        identities = Counter(
            (f["handler"], uid) for f in pending
            if isinstance(uid := f["context"].get("unique_id"), str)
        )
        if self.attempted:
            self.attempted.intersection_update(f["flow_id"] for f in pending)
        # Empty discovery windows do not settle an uncertain driver write.
        # Only a confirmed entry can take over its replay guard.
        ready = {
            item: f for f in pending
            if (item := self.candidate(f)) and identities[item.domain, item.unique_id] == 1
        }
        disabled = RULES.keys() - self.entry.options.get("domains", ())
        unapproved = Counter(f["handler"] for f in pending if f["handler"] in disabled)
        return Inventory(len(pending), ready, unapproved)

    async def enroll(
        self, context: llm.LLMContext | None, reviewed: tuple[Candidate, ...] | None = None
    ) -> llm.ToolResult:
        """Only Core's admin options flow may submit a reviewed batch without chat."""
        policy = self.entry.options
        deadline = monotonic() + BATCH_SECONDS
        if context is not None:
            await self.check_access(context)
        elif reviewed is None:
            raise Unauthorized()
        if self.busy or (self.inflight is not None and not self.inflight.done()):
            return llm.ToolResult(data={"busy": True, "loaded": 0}, error=True)
        self.busy = True
        try:
            inventory = self.snapshot()
            eligible = inventory.ready
            manual = inventory.discovered - len(eligible)
            if reviewed is None:
                ready = list(eligible)
            else:
                requested = dict.fromkeys(reviewed)
                ready = [item for item in requested if item in eligible]
            manager = self.hass.config_entries.flow
            loaded = pending = uncertain = skipped = 0
            limit = REVIEW_LIMIT if reviewed is not None else BATCH_LIMIT
            for item in ready[:limit]:
                if context is not None:
                    await self.check_access(context)
                budget = deadline - monotonic()
                if (
                    budget <= 0 or self.entry.options is not policy
                    or self.entry.state is not ConfigEntryState.LOADED or self.entry.runtime_data is not self
                ):
                    break
                try:
                    matches = manager.async_progress_by_handler(
                        item.domain, match_context={"unique_id": item.unique_id}
                    )
                    if len(matches) != 1 or self.candidate(matches[0]) != item:
                        skipped += 1
                        continue
                    # Fence replays even on a timeout or caller cancellation.
                    self.attempted.add(item.flow_id)
                    self.submitted_devices.add((item.domain, item.unique_id))
                    # Core inserts an entry before first refresh and schedules
                    # its save afterward. Only bound the wait, never that write.
                    task = self.hass.async_create_task(
                        manager.async_configure(item.flow_id, {}), "complete native discovery"
                    )
                    self.inflight = task
                    task.add_done_callback(self.finished)
                except UnknownFlow:
                    skipped += 1
                    continue
                # Waiting on the task leaves an already-submitted write with
                # Core even if the caller disappears or our deadline expires.
                done, _ = await asyncio.wait({task}, timeout=min(15, budget))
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
                    self.submitted_devices.discard((item.domain, item.unique_id))
                if created.state is ConfigEntryState.LOADED:
                    loaded += 1
                else:
                    pending += 1
            counts: JsonObjectType = {
                "loaded": loaded, "created_not_loaded": pending, "uncertain": uncertain,
                "manual": manual + skipped, "remaining": len(ready) - loaded - pending - uncertain - skipped,
            }
            if reviewed is not None:
                counts["review_required"] = len(requested) - len(ready) + skipped
            return llm.ToolResult(data=counts)
        finally:
            self.busy = False

    async def refresh(self, context: llm.LLMContext | None) -> str:
        """Prompt fresh advertisements on Core's shared mDNS cache and listener."""
        if context is not None:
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
                    async with asyncio.timeout(2):
                        await self.stopped.wait()
                        return "offline"
                except TimeoutError:
                    pass
        except (OSError, NotRunningException):
            return "offline"
        return "requested"

    def verification(self) -> dict[str, int]:
        """Check Core's registry after setup without reading household state."""
        registry = device_registry.async_get(self.hass)
        linked: set[str] = set()
        loaded = unloaded = 0
        for domain in (*RULES, "zha", "matter", "bluetooth"):
            for entry in self.hass.config_entries.async_entries(domain, include_ignore=False):
                if entry.state is not ConfigEntryState.LOADED:
                    unloaded += 1
                    continue
                loaded += 1
                linked.update(
                    device.id for device in device_registry.async_entries_for_config_entry(registry, entry.entry_id)
                    if not device.disabled
                )
        return {"loaded": loaded, "unloaded": unloaded, "linked": len(linked)}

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
        return {
            "registered": len(device_registry.async_get(self.hass).devices),
            "discovered": discovered, "ready": ready, "manual": discovered - ready,
        }

    def report(self) -> llm.ToolResult:
        inventory = self.snapshot()
        families = Counter(item.domain for item in inventory.ready)
        return llm.ToolResult(data={
            **self.counts(inventory),
            "unapproved": {key: value for key, value in inventory.unapproved.items()},
            "supported_core": SUPPORTED, "protocols": self.protocols(),
            "by_integration": {key: families[key] for key in RULES},
        })

class Scan(llm.Tool):
    name = "scan_home"
    description = "Count registered devices, pending discovery flows and eligible confirmations."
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
    description = "Add up to 16 approved no-credential discoveries. Never retry uncertain results."
    integration = DOMAIN

    def __init__(self, api: DiscoveryAPI) -> None:
        self.api = api

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        return await self.api.enroll(llm_context)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[DiscoveryAPI]) -> bool:
    api = DiscoveryAPI(hass=hass, id=DOMAIN, name="Agentic Home Discovery", requires_admin=True, entry=entry)
    entry.runtime_data = api
    entry.async_on_unload(api.stopped.set)
    entry.async_on_unload(llm.async_register_api(hass, api))
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.CONVERSATION])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[DiscoveryAPI]) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, [Platform.CONVERSATION])
