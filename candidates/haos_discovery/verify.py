"""Exercise the actual HA flow manager, authorization and LLM tool registry offline."""
import asyncio
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from importlib import import_module
from ipaddress import IPv4Address
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.bootstrap import async_setup_hass
from homeassistant.components import bluetooth, conversation
from homeassistant.components.http import KEY_HASS_REFRESH_TOKEN_ID, KEY_HASS_USER
from homeassistant.components.ipp.const import CONF_LEGACY_TLS
from homeassistant.components.shelly import config_flow as shelly
from homeassistant.components.websocket_api import current_connection
from homeassistant.components.wled.config_flow import WLEDFlowHandler
from homeassistant.components.yeelight.config_flow import YeelightConfigFlow
from homeassistant.components.yeelight.scanner import YeelightScanner
from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF, ConfigEntryState
from homeassistant.const import __version__
from homeassistant.core import Context
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import chat_session, device_registry, llm, translation
from homeassistant.helpers.http import current_request
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.runner import RuntimeConfig, create_event_loop
from zeroconf import IPVersion

DOMAIN = "agentic_discovery"


async def review(instance, response):
    """Play the human half of the protocol. The tool cannot access the ticket."""
    if not response.data.get("pending_approval"):
        return response
    assert response.data["loaded"] == 0 and "ticket" not in response.data
    api = instance.api
    context = instance.llm_context
    pending = api.offer(context.context.user_id)
    assert pending and len(pending.labels) <= 16
    assert (await api.approve(context, "wrong ticket")).error
    approved = await api.approve(context, pending.ticket)
    assert (await api.approve(context, pending.ticket)).error
    return approved


async def exercise_drivers(hass, api):
    devices = (
        ("wled", "Lamp", "_wled._tcp.local."),
        ("yeelight", "yeelink-light-12345678", "_miio._udp.local."),
        ("shelly", "shelly1-020000000003", "_shelly._tcp.local."),
    )
    with ExitStack() as mocks:
        mocks.enter_context(patch("homeassistant.components.onboarding.async_is_onboarded", return_value=True))
        mocks.enter_context(patch.object(WLEDFlowHandler, "_async_get_device", return_value=SimpleNamespace(
            info=SimpleNamespace(mac_address="02:00:00:00:00:01", name="Lamp")
        )))
        mocks.enter_context(patch.object(YeelightScanner, "_async_build_source_set",
                                         return_value={IPv4Address("127.0.0.1")}))
        mocks.enter_context(patch.object(YeelightConfigFlow, "_async_try_connect", return_value="color"))
        mocks.enter_context(patch.object(shelly.ShellyConfigFlow, "_async_get_info",
                                          return_value={shelly.CONF_MAC: "020000000003"}))
        mocks.enter_context(patch.object(shelly, "is_device_supported", return_value=True))
        mocks.enter_context(patch.object(shelly, "get_info_auth", return_value=False))
        mocks.enter_context(patch.object(shelly, "get_model_name", return_value="Relay"))
        mocks.enter_context(patch.object(shelly, "validate_input", return_value={
            "title": "Relay", shelly.CONF_MODEL: "SHSW-1", shelly.CONF_GEN: 1,
            shelly.CONF_SLEEP_PERIOD: 0,
        }))
        for number, (domain, name, service) in enumerate(devices, start=30):
            ip = IPv4Address(f"192.0.2.{number}")
            info = ZeroconfServiceInfo(
                ip_address=ip, ip_addresses=[ip], port=80, hostname="test.local.",
                type=service, name=f"{name}.{service}", properties={},
            )
            result = await hass.config_entries.flow.async_init(
                domain, context={"source": SOURCE_ZEROCONF}, data=info
            )
            assert result["type"] is FlowResultType.FORM, (domain, result.get("reason"))
            mocks.enter_context(patch(f"homeassistant.components.{domain}.async_setup_entry", return_value=None))
        report = await api.async_call_tool(llm.ToolInput("connect_home", {}))
        report = await review(api, report)
        assert report.data["loaded"] == 3, report.data
        for domain, _, _ in devices:
            [installed] = hass.config_entries.async_entries(domain)
            assert installed.state is ConfigEntryState.LOADED
        print("PASS: WLED, Yeelight and Shelly native discovery and confirmation with simulated devices")


async def verify(directory):
    hass = await async_setup_hass(RuntimeConfig(directory, skip_pip=True))
    assert hass and not hass.config.recovery_mode
    try:
        await hass.async_start()
        async with asyncio.timeout(15):
            for domain in ("analytics", "marketplace"):
                for item in hass.config_entries.async_entries(domain):
                    while item.state in (ConfigEntryState.NOT_LOADED, ConfigEntryState.SETUP_IN_PROGRESS):
                        await asyncio.sleep(0.05)
                    assert item.state is ConfigEntryState.LOADED, (domain, item.state)
        entries = hass.config_entries
        flow = entries.flow
        # Core serves the settings pages inside an authenticated administrator request.
        operator = await hass.auth.async_create_user("Operator", group_ids=[GROUP_ID_ADMIN])
        current_request.set(cast("Any", {KEY_HASS_USER: operator}))
        form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        result = await flow.async_configure(form["flow_id"], {"domains": []})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        entry = result["result"]
        assert entry.state is ConfigEntryState.LOADED
        for lang in ("zh-Hant", "en"):
            strings = await translation.async_get_translations(hass, lang, "config", {DOMAIN})
            assert strings[f"component.{DOMAIN}.config.step.user.title"]

        async def agent(group):
            user = await hass.auth.async_create_user(group, group_ids=[group])
            context = llm.LLMContext("test", Context(user_id=user.id), "en", "conversation", None)
            return await llm.async_get_api(hass, DOMAIN, context)

        api = await agent(GROUP_ID_ADMIN)
        try:
            await agent(GROUP_ID_USER)
        except Unauthorized:
            pass
        else:
            raise AssertionError("non-admin gained access")

        panel = import_module("custom_components.agentic_discovery.panel")
        reading, unlock, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def slow_read(*args):
            reading.set()
            await unlock.wait()
            finished.set()
            return {"status": "empty"}

        with patch.object(panel, "backtest", side_effect=slow_read) as fake_read:
            data = entry.runtime_data
            task = asyncio.create_task(panel.history_request(data, {"action": "replay"}))
            try:
                await asyncio.wait_for(reading.wait(), 5)
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                assert await panel.history_request(data, {"action": "suggest"}) == {"status": "busy"}
                assert fake_read.await_count == 1
            finally:
                unlock.set()
            await asyncio.wait_for(finished.wait(), 5)
            assert not data.reading_history
        with patch.object(panel, "suggest", side_effect=TimeoutError):
            assert await panel.history_request(data, {"action": "suggest"}) == {"status": "unavailable"}
            assert not data.reading_history
        print("PASS: history worker survives cancellation, refuses concurrent read and recovers from timeout")

        basic = await hass.auth.async_create_user("Resident", group_ids=[GROUP_ID_USER])
        for actor in (None, basic):
            for action in ("list", "chat", "approve", "suggest", "explain", "replay", "health", "reserve", "confirm"):
                try:
                    panel.guide(hass, SimpleNamespace(user=actor), {"action": action, "id": 1})
                except Unauthorized:
                    continue
                raise AssertionError(f"panel accepted unauthorized {action}")
        print("PASS: non-admin and anonymous sidebar requests denied before any data access")

        async def call(name, instance=api):
            result = await instance.async_call_tool(llm.ToolInput(name, {}))
            assert not result.error
            return (await review(instance, result)).data

        async def provider_turn(name, text):
            """Feed simulated provider deltas into Core's actual tool dispatcher."""
            request = conversation.ConversationInput(
                text=text, agent_id="offline-model", context=api.llm_context.context,
                language="en", conversation_id=None, device_id=None, satellite_id=None,
            )

            async def deltas():
                yield {"role": "assistant", "content": "Checking"}
                yield {"content": " Home Assistant"}
                yield {"tool_calls": [llm.ToolInput(name, {}, id="one")]}

            with (
                chat_session.async_get_chat_session(hass, context=request.context) as session,
                conversation.async_get_chat_log(hass, session, request) as log,
            ):
                await log.async_provide_llm_data(request.as_llm_context("offline"), user_llm_hass_api=DOMAIN)
                events = [event async for event in log.async_add_delta_content_stream("offline-model", deltas())]
                assert len(events) == 2 and isinstance(events[0], conversation.AssistantContent)
                assert events[0].content == "Checking Home Assistant"
                result = events[1]
                assert isinstance(result, conversation.ToolResultContent)
                assert result.tool_call_id == "one" and result.tool_name == name
                assert not result.result.error and "private" not in str(result.result.data).lower()
                return (await review(api, result.result)).data

        async def printer(number):
            ip = IPv4Address(f"192.0.2.{number}")
            data = ZeroconfServiceInfo(
                ip_address=ip, ip_addresses=[ip], port=631, hostname="secret.local.",
                type="_ipp._tcp.local.", name=f"Private-{number}._ipp._tcp.local.",
                properties={"UUID": f"private-id-{number}"},
            )
            with patch("homeassistant.components.ipp.config_flow.validate_input",
                       return_value={CONF_LEGACY_TLS: False}):
                result = await flow.async_init("ipp", context={"source": SOURCE_ZEROCONF}, data=data)
            assert result["step_id"] == "zeroconf_confirm"
            return result["flow_id"]

        async def policy(domains, external=True):
            options = await entries.options.async_init(entry.entry_id)
            await entries.options.async_configure(options["flow_id"], {"domains": domains, "external": external})
            assert entry.options == {"domains": domains, "external": external}

        async def talk(text, thread=None, language="en"):
            result = await conversation.async_converse(
                hass, text, thread, api.llm_context.context, language=language, agent_id=entry.entry_id
            )
            return result.conversation_id, result.response.speech["plain"]["speech"]

        _, reply = await talk("refresh discovery")
        assert "Enable Zeroconf" in reply, reply
        from homeassistant.components import zeroconf

        with (
            patch.object(hass.config, "components", {*hass.config.components, "zeroconf"}),
            patch.object(zeroconf, "async_get_instance"),
            patch("zeroconf.asyncio.AsyncServiceBrowser") as browser,
        ):
            started = asyncio.Event()

            async def opened():
                started.set()

            browser.return_value.__aenter__.side_effect = opened
            refresh = asyncio.create_task(entry.runtime_data.refresh(api.llm_context))
            await asyncio.wait_for(started.wait(), 10)
            try:
                _, reply = await talk("重新探索", language="zh-Hant")
                assert "30 秒" in reply
                assert "_wled._tcp.local." in browser.call_args.args[1]
                browser.assert_called_once()
            finally:
                refresh.cancel()
                await asyncio.gather(refresh, return_exceptions=True)
            browser.return_value.__aexit__.assert_awaited_once()
            entry.runtime_data.next_refresh = 0
            _, reply = await talk("refresh discovery")
            assert "pending flows" in reply
            assert browser.return_value.__aexit__.await_count == 2

            entry.runtime_data.next_refresh = 0
            browser.return_value.__aenter__.side_effect = lambda: entries.async_update_entry(
                entry, options={"domains": ["ipp"]}
            )
            _, reply = await talk("discover and add all")
            assert "Permissions changed" in reply, reply
            entries.async_update_entry(entry, options={"domains": []})

        # Use Core's real mDNS instance on loopback with no external devices.
        with patch.object(hass.config, "components", {*hass.config.components, "zeroconf"}):
            entry.runtime_data.next_refresh = 0
            shared = await zeroconf.async_get_instance(hass)
            assert await entry.runtime_data.refresh(api.llm_context) == "requested"
            assert shared is await zeroconf.async_get_instance(hass) and not shared.done
        for question, expected in [
            ("Pair Zigbee", "coordinator"), ("pair matter", "QR"), ("pair bluetooth", "adapter")
        ]:
            _, guide = await talk(question)
            assert expected in guide and "Preview" in guide and "confirm add" not in guide, guide
        with patch.object(entry.runtime_data, "protocols", return_value={
            "zha": {"loaded": 1}, "bluetooth": {"scanners": 1}, "matter": {"loaded": 1},
        }):
            for question, expected in [
                ("配對 Zigbee", "新增裝置"), ("配對 Matter", "QR"), ("配對藍牙", "配對模式")
            ]:
                _, guide = await talk(question, language="zh-Hant")
                assert expected in guide and "Preview" in guide, guide
        extra = await printer(209)
        await printer(1)
        await printer(2)
        runtime = entry.runtime_data
        choices = runtime.snapshot(once=True).ready
        assert len(choices) == 3 and not runtime.snapshot().ready
        assert (await runtime.enroll(api.llm_context, tuple(choices), once=True)).error
        assert (await runtime.enroll(api.llm_context, once=True)).error
        link = SimpleNamespace(refresh_token_id="lab")
        chat_request = {"text": "list printers", "language": "en"}
        origin = api.llm_context.context
        offer = await panel.chat(runtime, origin, link, chat_request)
        assert offer["stage"] == "choose" and "ticket" in offer
        reply = {"text": "choose 1", "ticket": offer["ticket"]}
        assert (await panel.chat(runtime, Context(user_id=operator.id), link, reply))["status"] == "expired"
        link.refresh_token_id = "replaced"
        assert (await panel.chat(runtime, origin, link, reply))["status"] == "expired"
        link.refresh_token_id = "lab"
        with patch.object(panel, "monotonic", return_value=float("inf")):
            assert (await panel.chat(runtime, origin, link, reply))["status"] == "expired"
        fresh = await panel.chat(runtime, origin, link, chat_request)
        assert fresh["ticket"] != offer["ticket"]
        assert (await panel.chat(runtime, origin, link, reply))["status"] == "expired"
        assert "cancelled" in (await panel.chat(
            runtime, origin, link, {"text": "cancel", "ticket": fresh["ticket"]}
        ))["message"]
        assert not runtime.chats
        print("PASS: chat reply is scoped to current owner, session, deadline and latest prompt")
        [single] = [c for c in choices if c.flow_id == extra]
        with patch("homeassistant.components.ipp.async_setup_entry", return_value=None):
            thread, scoped = await talk("list wled")
            assert "No individual" in scoped
            assert "No active" in (await talk("confirm add", thread))[1]
            thread, scoped = await talk("只加入印表機", language="zh-Hant")
            assert "IPP" in scoped and "選第1台" in scoped
            assert "No active" in (await talk("confirm add", thread))[1]
            thread, listing = await talk("list devices")
            assert "choose 1" in listing and "Private" not in listing
            assert "No active" in (await talk("confirm add", thread))[1]
            thread, _ = await talk("列出裝置", language="zh-Hant")
            assert "只加入" in (await talk("選第1台", thread, "zh-Hant"))[1]
            await talk("取消", thread, "zh-Hant")
            assert "No active" in (await talk("confirm add", thread))[1]
            thread, _ = await talk("list devices")
            assert "Add only" in (await talk("choose 1", thread))[1]
            assert "1 loaded" in (await talk("confirm add", thread))[1]
            assert entry.options["domains"] == []
            assert (await runtime.enroll(api.llm_context, (single,), once=True)).data["review_required"] == 1
        [temporary] = entries.async_entries("ipp")
        await entries.async_remove(temporary.entry_id)
        print("PASS: one reviewed device leaves no grant, cannot expand or replay")
        with patch.object(entry.runtime_data, "protocols", wraps=entry.runtime_data.protocols) as protocols:
            thread, spoken = await talk("scan home")
            assert "IPP × 2" in spoken and "Settings" in spoken, spoken
            protocols.assert_not_called()
        assert thread and "2 pending" in spoken and "Private" not in spoken, spoken
        _, spoken = await talk("掃描家裡的設備", language="zh-Hant")
        assert "待設定 2" in spoken and "未授權" in spoken and "IPP × 2" in spoken, spoken
        _, spoken = await talk("全部加入", language="zh-Hant")
        assert "IPP × 2" in spoken and "確認加入" not in spoken, spoken
        report = await call("scan_home")
        assert not report["protocols"]["matter"]["loaded"]
        assert not report["protocols"]["zha"]["loaded"]
        assert report["protocols"]["bluetooth"]["scanners"] is None
        assert report["discovered"] == 2 and report["ready"] == 0
        assert report["unapproved"] == {"ipp": 2}
        with patch.object(flow, "async_progress", return_value=[
            {**flow.async_progress()[0], "handler": "private-unknown"}
        ]):
            assert (await call("scan_home"))["unapproved"] == {}
        assert "private" not in str(report).lower() and "192.0.2" not in str(report)
        assert {tool.name for tool in api.tools} == {"scan_home"}
        with (
            patch.object(hass.config, "components", {*hass.config.components, "bluetooth"}),
            patch.object(bluetooth, "async_scanner_count", return_value=1),
            patch.object(bluetooth, "async_discovered_service_info", return_value=[
                SimpleNamespace(name="Private watch"), SimpleNamespace(name="Private tag")
            ]),
        ):
            reply = await provider_turn("scan_home", "What can I add?")
            assert reply["protocols"]["bluetooth"]["advertisements"] == 2
            assert reply["protocols"]["bluetooth"]["scanners"] == 1
            assert not reply["ready"] and "192.0.2" not in str(reply)
        dashboard = await entries.options.async_init(entry.entry_id)
        counts = dashboard["description_placeholders"]
        assert counts and counts["discovered"] == "2" and counts["manual"] == "2"
        assert counts["unapproved"] == "IPP × 2"
        assert counts["linked"] == counts["loaded"] == counts["unloaded"] == "0"
        with patch.object(entry.runtime_data, "refresh", side_effect=["requested", "cooldown"]) as rescan:
            for status in (None, "cooldown"):
                update = await entries.options.async_configure(
                    dashboard["flow_id"], {"domains": [], "refresh": True}
                )
                assert update["type"] is FlowResultType.FORM
                assert (update.get("errors") or {}).get("base") == status
                assert update["description_placeholders"] == counts
                assert entry.options == {"domains": []}
            assert rescan.await_count == 2
        entries.options.async_abort(dashboard["flow_id"])
        await policy(["ipp"])
        authorized = await agent(GROUP_ID_ADMIN)
        restricted = await entry.runtime_data.enroll(authorized.llm_context, ())
        assert restricted.data["loaded"] == 0 and not entries.async_entries("ipp")
        assert (await call("scan_home", authorized))["ready"] == 2
        with patch("homeassistant.components.ipp.async_setup_entry", return_value=None) as setup:
            outcome = await provider_turn("connect_home", "Add all approved devices")
            assert outcome["loaded"] == 2 and setup.await_count == 2, outcome
            assert all(e.state is ConfigEntryState.LOADED for e in entries.async_entries("ipp"))
            assert (await call("connect_home", authorized))["loaded"] == 0
            assert setup.await_count == 2

        check = entry.runtime_data.verification()
        assert check == {"loaded": 2, "unloaded": 0, "linked": 0}, check
        first = entries.async_entries("ipp")[0]
        device_registry.async_get(hass).async_get_or_create(
            config_entry_id=first.entry_id, config_subentry_id=None,
            identifiers={("ipp", "private-device")}, name="Private printer"
        )
        _, reply = await talk("verify setup")
        assert "2 loaded" in reply and "1 linked" in reply and "private" not in reply.lower(), reply
        _, reply = await talk("驗證設定", language="zh-Hant")
        assert "關聯 1" in reply and "實機" in reply, reply

        diagnostics = await hass.async_add_executor_job(import_module, f"custom_components.{DOMAIN}.diagnostics")
        record = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
        assert record["verification"] == {"loaded": 2, "unloaded": 0, "linked": 1}
        assert record["approved_families"] == ["ipp"] and record["discovery"]["ready"] == 0
        assert record["discovery"]["unapproved"] == {}
        assert record["entry_state"] == "loaded" and not record["setup_in_progress"]
        assert all(value not in str(record).lower() for value in ("private", "192.0.2", entry.entry_id.lower()))
        # A non-discovery flow and a credential step may never be auto-submitted.
        third = await printer(3)
        observed = flow.async_get(third)
        for changed in (
            {"step_id": "credentials"},
            {"context": {**observed["context"], "source": SOURCE_USER}},
            {"context": {**observed["context"], "unique_id": None}},
            {"handler": "unknown"},
        ):
            assert entry.runtime_data.candidate({**observed, **changed}) is None
        stale = await entries.options.async_init(entry.entry_id)
        stale_selection = await entries.options.async_init(entry.entry_id)
        await policy([])
        rejected = await entries.options.async_configure(stale["flow_id"], {"domains": ["ipp"]})
        assert rejected["reason"] == "stale" and not entry.options["domains"]
        revoked = await authorized.async_call_tool(llm.ToolInput("connect_home", {}))
        assert revoked.error and revoked.data == {"disabled": True, "loaded": 0}
        assert len(entries.async_entries("ipp")) == 2
        await policy(["ipp"])
        rejected = await entries.options.async_configure(
            stale_selection["flow_id"], {"domains": ["ipp"], "devices": [third]}
        )
        assert rejected["reason"] == "stale" and flow.async_get(third)
        # Two concurrent advertisements can describe the same physical identity.
        duplicate = {**observed, "flow_id": "alternate-flow"}
        with patch.object(flow, "async_progress", return_value=[observed, duplicate]):
            ambiguous = await call("scan_home", authorized)
            assert ambiguous["ready"] == 0 and ambiguous["manual"] == 2, ambiguous
        from statistics import median
        from time import perf_counter_ns

        runtime = entry.runtime_data
        focused = runtime.candidate(observed)
        assert focused
        crowd = [{**observed, "flow_id": f"test-{i}", "context": {
            **observed["context"], "unique_id": f"unit-{i}"}} for i in range(511)]
        with patch.object(flow, "async_progress", return_value=[*crowd, observed]):
            full, one = [], []
            for _ in range(21):
                start = perf_counter_ns()
                expected = runtime.snapshot().ready[focused]
                middle = perf_counter_ns()
                assert runtime.recheck(focused) == expected
                full.append(middle - start)
                one.append(perf_counter_ns() - middle)
            print(f"512 flows / 21 samples, median µs: full={median(full)/1000:.1f} focused={median(one)/1000:.1f}")
        shadow = {**duplicate, "context": {**observed["context"], "unique_id": focused.unique_id.swapcase()}}
        for rows in ([observed, shadow], [shadow, observed], [], [observed, duplicate]):
            with patch.object(flow, "async_progress", return_value=rows):
                assert runtime.recheck(focused) is None and focused not in runtime.snapshot().ready
        similar = {**duplicate, "context": {**observed["context"], "unique_id": "new" + focused.unique_id}}
        with patch.object(flow, "async_progress", return_value=[observed, similar]):
            visible = runtime.snapshot(once=True)
            assert len(visible.ready) == 2 and not visible.distinguishable(spoken=True)
            assert not visible.distinguishable()
        # A second announcement can arrive after the batch was reviewed and
        # before this device is submitted.
        reviews = iter(([observed],))
        with (
            patch.object(flow, "async_progress", side_effect=lambda *a, **k: next(reviews, [observed, duplicate])),
            patch.object(flow, "async_configure", return_value={"type": FlowResultType.ABORT}) as late,
        ):
            await call("connect_home", authorized)
            late.assert_not_called()
        with patch.object(flow, "async_configure", side_effect=TimeoutError("sensitive")) as failing:
            failed = await call("connect_home", authorized)
            assert failed["uncertain"] == 1 and "sensitive" not in str(failed)
            assert (await call("connect_home", authorized))["loaded"] == 0
            with patch.object(flow, "async_progress", return_value=[]):
                assert (await call("scan_home", authorized))["discovered"] == 0
            with patch.object(flow, "async_progress", return_value=[duplicate]):
                assert (await call("scan_home", authorized))["ready"] == 0
                assert (await call("connect_home", authorized))["loaded"] == 0
            assert failing.await_count == 1
        # Simulate a disconnected conversation after Core inserted the entry,
        # while the first hardware refresh still blocks persistence and cleanup.
        fourth = await printer(4)
        started, release = asyncio.Event(), asyncio.Event()

        async def delayed_setup(*args):
            started.set()
            await release.wait()

        with patch("homeassistant.components.ipp.async_setup_entry", side_effect=delayed_setup):
            request = asyncio.create_task(call("connect_home", authorized))
            try:
                await asyncio.wait_for(started.wait(), timeout=5)
                request.cancel()
                try:
                    await request
                except asyncio.CancelledError:
                    pass
                else:
                    raise AssertionError("cancelled request returned a result")
                busy = await authorized.async_call_tool(llm.ToolInput("connect_home", {}))
                assert busy.error and busy.data["busy"]
            finally:
                release.set()
            await hass.async_block_till_done()
            assert fourth not in {f["flow_id"] for f in flow.async_progress()}
            assert len(entries.async_entries("ipp")) == 3
            assert all(e.state is ConfigEntryState.LOADED for e in entries.async_entries("ipp"))
        for lang, expected in (("en", "1 for manual review"), ("zh-Hant", "需核對 1 筆")):
            gone = await printer(99)
            thread, proposal = await talk("add approved devices", language=lang)
            assert thread and "1" in proposal
            flow.async_abort(gone)
            _, summary = await talk("confirm add", thread, lang)
            assert expected in summary, summary
        await printer(5)
        # A cancellation can arrive while the first turn waits for mDNS.
        agent_entity = conversation.async_get_agent(hass, entry.entry_id)
        from custom_components.agentic_discovery.conversation import HomeAgent
        assert isinstance(agent_entity, HomeAgent)

        async def turn(text):
            request = conversation.ConversationInput(
                text=text, agent_id=entry.entry_id, context=api.llm_context.context,
                language="en", conversation_id="same", device_id=None, satellite_id=None,
            )
            return await agent_entity.answer(request, "same", False)

        async def cancel_during_refresh(context):
            assert "cancelled" in await turn("cancel")
            return "requested"

        with patch.object(entry.runtime_data, "refresh", side_effect=cancel_during_refresh):
            delayed = await turn("discover and add all")
            assert "confirm add" not in delayed, delayed
        assert "No active request" in await turn("confirm add")
        old_chat, _ = await talk("add approved devices")
        await policy([])
        await policy(["ipp"])
        _, expired = await talk("confirm add", old_chat)
        assert "No active request" in expired
        clock = "custom_components.agentic_discovery.conversation.monotonic"
        with patch(clock, return_value=10):
            old_chat, _ = await talk("add approved devices")
        with patch(clock, return_value=100):
            _, expired = await talk("confirm add", old_chat)
            assert "No active request" in expired
        old_chat, _ = await talk("add approved devices")
        inactive = SimpleNamespace(is_active=False, is_admin=True)
        with patch.object(hass.auth, "async_get_user", return_value=inactive):
            _, refused = await talk("confirm add", old_chat)
            assert "administrator" in refused, refused
        _, expired = await talk("confirm add", old_chat)
        assert "No active request" in expired
        chat, prompt = await talk("add approved devices")
        assert chat and "1" in prompt and "confirm add" in prompt.lower(), prompt
        sixth = await printer(6)
        with patch("homeassistant.components.ipp.async_setup_entry", return_value=None) as chat_setup:
            await talk("confirm add")  # a different thread
            chat_setup.assert_not_called()
            _, spoken = await talk("confirm add", chat)
            assert "1 loaded" in spoken and chat_setup.await_count == 1, spoken
            assert entries.async_entry_for_domain_unique_id("ipp", "private-id-5")
            assert not entries.async_entry_for_domain_unique_id("ipp", "private-id-6")
            await talk("confirm add", chat)
            await talk("connect everything", chat)
            await talk("cancel", chat)
            await talk("confirm add", chat)
            assert chat_setup.await_count == 1
        with (
            patch.object(flow, "async_progress", wraps=flow.async_progress) as scans,
            patch.object(flow, "async_get", wraps=flow.async_get) as fetches,
        ):
            native = await entries.options.async_init(entry.entry_id)
            scans.assert_called_once()
            fetches.assert_not_called()
        seventh = await printer(7)
        with patch("homeassistant.components.ipp.async_setup_entry", return_value=None) as ui_setup:
            outcome = await entries.options.async_configure(
                native["flow_id"], {"domains": ["ipp"], "devices": [sixth]}
            )
            assert outcome["description_placeholders"] is not None
            assert outcome["reason"] == "batch" and outcome["description_placeholders"]["loaded"] == "1"
            assert ui_setup.await_count == 1 and entries.async_entry_for_domain_unique_id("ipp", "private-id-6")
            assert flow.async_get(seventh) and entry.options == {"domains": ["ipp"], "external": True}
        partial = [
            {**f, "context": {**f["context"], "title_placeholders": None}}
            if f["flow_id"] == seventh else f for f in flow.async_progress()
        ]
        with patch.object(flow, "async_progress", return_value=partial):
            fallback = await entries.options.async_init(entry.entry_id)
            assert fallback["type"] is FlowResultType.FORM
            entries.options.async_abort(fallback["flow_id"])

        await printer(8)
        await printer(9)
        with (
            patch("custom_components.agentic_discovery.monotonic", side_effect=[0, 25, 30]),
            patch.object(flow, "async_configure", return_value={"type": FlowResultType.ABORT}) as submit,
            patch.object(asyncio, "wait", wraps=asyncio.wait) as wait,
        ):
            deadline = await call("connect_home", authorized)
            assert submit.await_count == 1 and deadline["remaining"] == 2, deadline
            assert wait.call_args.kwargs["timeout"] == 5

        async def revoke_and_restore(*args):
            entries.async_update_entry(entry, options={"domains": []})
            entries.async_update_entry(entry, options={"domains": ["ipp"]})
            return {"type": FlowResultType.ABORT}

        with patch.object(flow, "async_configure", side_effect=revoke_and_restore) as submit:
            stopped = await call("connect_home", authorized)
            assert submit.await_count == 1 and stopped["remaining"] == 1, stopped

        for number in range(10, 26):
            await printer(number)
        with patch.object(entry.runtime_data, "refresh", return_value="requested") as refresh:
            chat, reply = await talk("掃描並全部加入", language="zh-Hant")
            assert "17" in reply and "確認加入" in reply, reply
            refresh.assert_awaited_once()
        arrival = await printer(26)
        with patch("homeassistant.components.ipp.async_setup_entry", return_value=None) as many:
            _, reply = await talk("確認加入", chat, language="zh-Hant")
            assert "已載入 17" in reply and many.await_count == 17, reply
            assert flow.async_get(arrival)
            await talk("確認加入", chat, language="zh-Hant")
            assert many.await_count == 17

        # Keep real config flow dispatch, identities and entry persistence.
        # Replace only hardware contact and platform startup.
        await policy(["wled", "yeelight", "shelly"])
        await exercise_drivers(hass, authorized)
        # Unloading deletes runtime_data before an in-progress form resumes.
        dashboard = await entries.options.async_init(entry.entry_id)

        async def unload_during_refresh(context):
            assert await entries.async_unload(entry.entry_id)
            return "requested"

        with (
            patch.object(hass.config, "components", {*hass.config.components, "zeroconf"}),
            patch("zeroconf.asyncio.AsyncServiceBrowser") as active_browser,
            # Only the unload may end this refresh, however slow the runner is.
            patch("custom_components.agentic_discovery.REFRESH_SECONDS", 60),
        ):
            entry.runtime_data.next_refresh = 0
            started.clear()
            active_browser.return_value.__aenter__.side_effect = opened
            running = asyncio.create_task(entry.runtime_data.refresh(api.llm_context))
            await asyncio.wait_for(started.wait(), 10)
            with patch.object(entry.runtime_data, "refresh", side_effect=unload_during_refresh):
                stopped_form = await entries.options.async_configure(
                    dashboard["flow_id"], {"domains": entry.options["domains"], "refresh": True}
                )
                assert stopped_form["reason"] == "unavailable", stopped_form
            assert await asyncio.wait_for(running, 10) == "offline"
            active_browser.return_value.__aexit__.assert_awaited_once()
        inactive_record = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
        assert inactive_record == {"entry_state": "not_loaded"}
        await entries.async_remove(entry.entry_id)
        try:
            await call("connect_home", authorized)
        except Unauthorized:
            pass
        else:
            raise AssertionError("stale tool retained access after removal")
        assert DOMAIN not in {a.id for a in llm.async_get_apis(hass)}
        print(f"PASS: Core {__version__} admin, privacy, IPP discovery, batch, replay, revocation and unload")
    finally:
        await hass.async_stop(force=True)


async def release(directory):
    """Regression checks for the review gaps closed before the first release."""
    hass = await async_setup_hass(RuntimeConfig(directory, skip_pip=True))
    assert hass and not hass.config.recovery_mode
    try:
        await hass.async_start()
        entries = hass.config_entries
        flow = entries.flow
        async with asyncio.timeout(15):
            for domain in ("analytics", "marketplace"):
                for item in entries.async_entries(domain):
                    while item.state in (ConfigEntryState.NOT_LOADED, ConfigEntryState.SETUP_IN_PROGRESS):
                        await asyncio.sleep(0.05)
        operator = await hass.auth.async_create_user("Operator", group_ids=[GROUP_ID_ADMIN])
        settings = cast("Any", {KEY_HASS_USER: operator})
        current_request.set(settings)
        form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        entry = (await flow.async_configure(form["flow_id"], {"domains": ["ipp"]}))["result"]
        assert entry.state is ConfigEntryState.LOADED and entry.options == {"domains": ["ipp"]}
        origin = Context(user_id=operator.id)
        context = llm.LLMContext("test", origin, "en", "conversation", None)
        diagnostics = await hass.async_add_executor_job(import_module, f"custom_components.{DOMAIN}.diagnostics")
        from custom_components.agentic_discovery import Connect
        from custom_components.agentic_discovery.conversation import HomeAgent
        setup = "homeassistant.components.ipp.async_setup_entry"
        first = int(IPv4Address("198.18.0.0"))

        async def printer(number, uuid=None):
            ip = IPv4Address(first + number)
            data = ZeroconfServiceInfo(
                ip_address=ip, ip_addresses=[ip], port=631, hostname="secret.local.",
                type="_ipp._tcp.local.", name=f"Private-{number}._ipp._tcp.local.",
                properties={"UUID": uuid or f"private-id-{number}"},
            )
            with patch("homeassistant.components.ipp.config_flow.validate_input",
                       return_value={CONF_LEGACY_TLS: False}):
                result = await flow.async_init("ipp", context={"source": SOURCE_ZEROCONF}, data=data)
            assert result["step_id"] == "zeroconf_confirm"
            return result["flow_id"]

        async def save(external):
            page = await entries.options.async_init(entry.entry_id)
            await entries.options.async_configure(page["flow_id"], {"domains": ["ipp"], "external": external})
            assert entry.options == {"domains": ["ipp"], "external": external}

        async def choose(devices):
            page = await entries.options.async_init(entry.entry_id)
            return page["flow_id"], entries.options.async_configure(
                page["flow_id"], {"domains": ["ipp"], "devices": devices}
            )

        async def talk(text, thread=None, language="en", agent_id=None):
            result = await conversation.async_converse(
                hass, text, thread, origin, language=language, agent_id=agent_id or entry.entry_id
            )
            return result.conversation_id, result.response.speech["plain"]["speech"]

        async def tool(name, arguments=None):
            result = await model.async_call_tool(llm.ToolInput(name, arguments or {}))
            return await review(model, result)

        async def refused(name):
            try:
                await tool(name)
            except Unauthorized:
                return True
            return False

        def printers():
            return len(entries.async_entries("ipp"))

        def waiting():
            return len(flow.async_progress_by_handler("ipp"))

        # Preview boundary. Family permission alone never lets an external model write.
        await printer(1)
        await printer(2)
        model = await llm.async_get_api(hass, DOMAIN, context)
        assert {item.name for item in model.tools} == {"scan_home"} and "cannot add" in model.api_prompt
        denied = await Connect(entry.runtime_data).async_call(hass, llm.ToolInput("connect_home", {}), context)
        assert denied.error and denied.data == {"disabled": True, "loaded": 0} and not printers()
        record = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
        assert record["external_tools"] is False and record["discovery"]["ready"] == 2
        local = conversation.async_get_agent(hass, entry.entry_id)
        assert isinstance(local, HomeAgent)
        with patch(setup, return_value=None) as loaded:
            # A question is not consent, and it withdraws the request.
            for language, ask, question, confirm, hint, none in (
                ("en", "add approved devices", "confirm add?", "confirm add", "Try scan home", "No active request"),
                ("zh-Hant", "全部加入", "確認加入？", "確認加入", "試試", "沒有有效的要求"),
            ):
                thread, proposal = await talk(ask, language=language)
                assert "2" in proposal and "ipp" in proposal and local.pending, proposal
                _, reply = await talk(question, thread, language)
                assert hint in reply and not local.pending, reply
                _, reply = await talk(confirm, thread, language)
                assert none in reply, reply
            # A refusal or the opposite request never opens a new one.
            for words, language, expected in (
                ("請勿全部加入", "zh-Hant", "已取消"), ("別加入所有裝置", "zh-Hant", "已取消"),
                ("skip adding all devices", "en", "cancelled"), ("disconnect everything", "en", "Try scan home"),
                ("禁止全部加入", "zh-Hant", "已取消"), ("不允許全部加入", "zh-Hant", "已取消"),
                ("forbid adding all devices", "en", "cancelled"), ("清除所有裝置", "zh-Hant", "試試"),
                ("clear all devices", "en", "Try scan home"), ("要不要全部加入？", "zh-Hant", "才會開始"),
                ("全部加入，OK 嗎？", "zh-Hant", "才會開始"), ("直接全部加入就好了吧", "zh-Hant", "才會開始"),
                ("剛剛掃到的裝置都自動連到 HA 囉", "zh-Hant", "試試"),
                ("Discover and add all?", "en", "Try scan home"),
                # Worry or asking for advice gets the safeguards instead.
                ("全部加入太危險了", "zh-Hant", "才會開始"), ("should I add all devices?", "en", "start only if you reply"),
                ("is it safe to add all devices?", "en", "start only if you reply"),
                ("這個別加，其他全部加入", "zh-Hant", "已取消"), ("prevent adding all devices", "en", "cancelled"),
                ("don't连接所有设备", "zh-Hant", "已取消"), ("turn auto-add off for all devices", "en", "Try scan home"),
                ("put off adding all devices", "en", "cancelled"), ("全部加入？ＮＯ啦", "zh-Hant", "已取消"),
            ):
                thread, _ = await talk("add approved devices")
                assert local.pending
                _, reply = await talk(words, thread, language)
                assert expected in reply and not local.pending, (words, reply)
            # An A-not-A question is still a request.
            thread, proposal = await talk("能不能幫我全部加入", language="zh-Hant")
            assert "準備加入 2 筆" in proposal and local.pending, proposal
            _, reply = await talk("可不可以加入所有裝置", thread, "zh-Hant")
            assert "準備加入 2 筆" in reply and local.pending, reply
            await talk("取消", thread, "zh-Hant")
            assert not local.pending
            # So is a request whose negation is about a manual, one-by-one way.
            for words, language, expected in (
                ("我不會手動設定，幫我全部加入", "zh-Hant", "準備加入 2 筆"), ("why not add them all", "en", "Add 2 (ipp)?"),
            ):
                thread, proposal = await talk(words, language=language)
                assert expected in proposal and local.pending, (words, proposal)
                # Any later turn withdraws the proposal; the reply shows that "cancel" was read as cancel.
                _, reply = await talk("取消" if language == "zh-Hant" else "cancel", thread, language)
                assert ("已取消" if language == "zh-Hant" else "cancelled") in reply and not local.pending, reply
            # Another assistant answering in the same conversation withdraws it too.
            thread, _ = await talk("add approved devices")
            await talk("cancel", thread, agent_id=conversation.HOME_ASSISTANT_AGENT)
            _, reply = await talk("confirm add", thread)
            assert "No active request" in reply and not loaded.await_count and not printers(), reply
            # The confirmed local request does not depend on the Preview switch.
            thread, _ = await talk("add approved devices")
            _, reply = await talk("confirm add", thread)
            assert "2 loaded" in reply and loaded.await_count == 2 and printers() == 2, reply
        print("PASS: external tools off by default; questions, refusals and another assistant withdraw a request")

        # Only a real true turns a switch on. Core's own switch would read the
        # word "false" as on.
        switches = (await entries.options.async_init(entry.entry_id))["flow_id"]
        for key, wrong in (("external", "false"), ("external", "true"), ("external", 1), ("external", None),
                           ("refresh", "false")):
            try:
                await entries.options.async_configure(switches, {"domains": ["ipp"], key: wrong})
            except InvalidData:
                continue
            raise AssertionError((key, wrong))
        entries.options.async_abort(switches)
        assert not entry.options.get("external")
        await save(True)
        model = await llm.async_get_api(hass, DOMAIN, context)
        assert {item.name for item in model.tools} == {"scan_home", "connect_home"}
        record = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
        assert record["external_tools"] is True
        await printer(3)
        with patch(setup, return_value=None) as loaded:
            # Core passes arguments through unchecked. A narrowed or dry-run
            # request must not become the whole batch.
            unwanted: tuple[Any, ...] = ({"domains": ["ipp"]}, {"dry_run": True}, None, False, 0, [], "")
            for arguments in unwanted:
                scoped = await model.async_call_tool(llm.ToolInput("connect_home", arguments))
                assert scoped.error and scoped.data == {"unsupported_arguments": True, "loaded": 0}, arguments
            assert not loaded.await_count and printers() == 2
            api = entry.runtime_data
            proposed = await model.async_call_tool(llm.ToolInput("connect_home", {}))
            assert proposed.data["pending_approval"] == 1
            pending = api.offer(operator.id)
            assert pending and not api.offer("another-admin")
            with patch("custom_components.agentic_discovery.proposal_clock", return_value=pending.expires):
                assert (await api.approve(context, pending.ticket)).error
            assert not api.offer(operator.id) and not loaded.await_count and printers() == 2
            # Turning the switch off stops a model that still holds the tool.
            await save(False)
            stale = await tool("connect_home")
            assert stale.error and stale.data == {"disabled": True, "loaded": 0} and printers() == 2
            await save(True)
            # 17 eligible: one externally proposed set adds exactly 16 after local approval.
            for number in range(4, 20):
                await printer(number)
            outcome = (await tool("connect_home")).data
            assert outcome["loaded"] == 16 and outcome["remaining"] == 1 and printers() == 18, outcome
            # 17 eligible: settings refuse 17 and add exactly 16.
            for number in range(20, 36):
                await printer(number)
            eligible = [item["flow_id"] for item in flow.async_progress_by_handler("ipp")]
            assert len(eligible) == 17
            _, expired = await choose(eligible[:1])
            with patch("custom_components.agentic_discovery.config_flow.monotonic", return_value=float("inf")):
                assert (await expired)["reason"] == "review" and printers() == 18
            _, over = await choose(eligible)
            assert (await over)["reason"] == "review" and printers() == 18
            _, exact = await choose(eligible[:16])
            done = await exact
            assert done["reason"] == "batch" and done["description_placeholders"]["loaded"] == "16"
            assert printers() == 34 and waiting() == 1
            # 129 eligible: one confirmed local request adds exactly 128.
            for number in range(36, 164):
                await printer(number)
            thread, proposal = await talk("add approved devices")
            assert "Add 128 (ipp)" in proposal and "other 1" in proposal, proposal
            _, reply = await talk("confirm add", thread)
            assert "128 loaded" in reply and printers() == 162 and waiting() == 1, reply
            assert (await tool("connect_home")).data["loaded"] == 1 and printers() == 163
        print("PASS: unscoped tool arguments refused; limits of 16, 16 and 128 hold at the boundary")

        started, release = asyncio.Event(), asyncio.Event()

        async def held(*args):
            started.set()
            await release.wait()

        # Closing the settings dialog stops what was not submitted yet.
        trio = [await printer(number) for number in (170, 171, 172)]
        with patch(setup, side_effect=held):
            page, request = await choose(trio)
            batch = asyncio.create_task(request)
            await asyncio.wait_for(started.wait(), 10)
            entries.options.async_abort(page)
            release.set()
            await asyncio.gather(batch, return_exceptions=True)
            await hass.async_block_till_done()
        assert printers() == 164 and waiting() == 2
        # The administrator who submitted a batch is checked again before each device.
        helper = await hass.auth.async_create_user("Helper", group_ids=[GROUP_ID_ADMIN])
        current_request.set(cast("Any", {KEY_HASS_USER: helper}))
        started.clear()
        release.clear()
        with patch(setup, side_effect=held):
            page, request = await choose(trio[1:])
            batch = asyncio.create_task(request)
            await asyncio.wait_for(started.wait(), 10)
            await hass.auth.async_deactivate_user(helper)
            release.set()
            stopped = (await asyncio.gather(batch, return_exceptions=True))[0]
            assert isinstance(stopped, Unauthorized), stopped
            await hass.async_block_till_done()
        entries.options.async_abort(page)
        assert printers() == 165 and waiting() == 1
        # Without an identifiable administrator there is no refresh and no write.
        current_request.set(None)
        _, request = await choose(trio[2:])
        assert (await request)["reason"] == "unavailable"
        page = (await entries.options.async_init(entry.entry_id))["flow_id"]
        blind = await entries.options.async_configure(page, {"domains": ["ipp"], "refresh": True})
        assert blind["reason"] == "unavailable" and printers() == 165
        # A signed-out session cannot start a write, even for an active administrator.
        token = await hass.auth.async_create_refresh_token(operator, client_id="https://lab.invalid/")
        current_request.set(cast("Any", {KEY_HASS_USER: operator, KEY_HASS_REFRESH_TOKEN_ID: token.id}))
        hass.auth.async_remove_refresh_token(token)
        page, request = await choose(trio[2:])
        stopped = (await asyncio.gather(request, return_exceptions=True))[0]
        assert isinstance(stopped, Unauthorized), stopped
        entries.options.async_abort(page)
        current_request.set(settings)
        token = await hass.auth.async_create_refresh_token(operator, client_id="https://lab.invalid/")
        session = current_connection.set(cast("Any", SimpleNamespace(refresh_token_id=token.id, can_coalesce=True)))
        try:
            assert (await tool("scan_home")).data["ready"] == 1
            hass.auth.async_remove_refresh_token(token)
            assert await refused("scan_home") and await refused("connect_home")
            _, reply = await talk("add approved devices")
            assert "administrator" in reply, reply
        finally:
            current_connection.reset(session)
        assert printers() == 165 and waiting() == 1
        print("PASS: a closed dialog, a deactivated administrator and a signed-out session stop further writes")

        # A reload during a batch reports what already loaded instead of an access error.
        await printer(173)
        thread, _ = await talk("add approved devices")
        started.clear()
        release.clear()
        with patch(setup, side_effect=held):
            batch = asyncio.create_task(talk("confirm add", thread))
            await asyncio.wait_for(started.wait(), 10)
            assert await entries.async_reload(entry.entry_id)
            release.set()
            _, summary = await asyncio.wait_for(batch, 10)
            await hass.async_block_till_done()
        assert "1 loaded" in summary and "1 not submitted" in summary, summary
        assert printers() == 166 and waiting() == 1
        model = await llm.async_get_api(hass, DOMAIN, context)
        # A driver that succeeds after the wait must not block rediscovery until a reload.
        started.clear()
        release.clear()
        with (
            patch(setup, side_effect=held),
            patch("custom_components.agentic_discovery.ITEM_SECONDS", 0.05),
        ):
            slow = (await tool("connect_home")).data
            assert slow["uncertain"] == 1 and slow["loaded"] == 0, slow
            assert entry.runtime_data.submitted_devices == {("ipp", "private-id-173")}
            await asyncio.wait_for(started.wait(), 10)
            release.set()
            await hass.async_block_till_done()
        late = entries.async_entry_for_domain_unique_id("ipp", "private-id-173")
        assert late and late.state is ConfigEntryState.LOADED and not entry.runtime_data.submitted_devices
        assert await entries.async_remove(late.entry_id)
        await printer(173)
        assert (await tool("scan_home")).data["ready"] == 1
        # One device announcing its identifier in another letter case is never added twice.
        upper = await printer(180, "AB12CD34-0000-4000-8000-00000000C0DE")
        await printer(181, "ab12cd34-0000-4000-8000-00000000c0de")
        report = (await tool("scan_home")).data
        assert report["ready"] == 1 and report["manual"] == 2, report
        flow.async_abort(upper)
        with patch(setup, return_value=None):
            assert (await tool("connect_home")).data["loaded"] == 2
        await printer(182, "AB12CD34-0000-4000-8000-00000000C0DE")
        report = (await tool("scan_home")).data
        assert report["ready"] == 0 and report["manual"] == 1 and printers() == 168, report
        # The same holds when the second announcement arrives while an earlier
        # device of the batch is still being set up.
        one = await printer(183, "cd34ab12-0000-4000-8000-00000000c0de")
        two = await printer(184, "ef56ab12-0000-4000-8000-00000000c0de")
        started.clear()
        release.clear()
        with patch(setup, side_effect=held):
            _, request = await choose([one, two])
            batch = asyncio.create_task(request)
            await asyncio.wait_for(started.wait(), 10)
            twin = await printer(185, "EF56AB12-0000-4000-8000-00000000C0DE")
            release.set()
            done = await asyncio.wait_for(batch, 10)
            await hass.async_block_till_done()
        assert done["reason"] == "batch" and done["description_placeholders"] == {"loaded": "1", "review": "1"}, done
        assert printers() == 169 and {two, twin} <= {item["flow_id"] for item in flow.async_progress_by_handler("ipp")}
        # Channels that Core stores as child devices count as devices.
        api = entry.runtime_data
        registry = device_registry.async_get(hass)
        owner = entries.async_entry_for_domain_unique_id("ipp", "private-id-173")
        assert owner and owner.state is ConfigEntryState.LOADED

        def devices():
            return api.verification()["linked"], api.counts(api.snapshot())["registered"]

        linked, registered = devices()
        parent = registry.async_get_or_create(
            config_entry_id=owner.entry_id, config_subentry_id=None,
            identifiers={("ipp", "private-main")}, name="Private main"
        )
        channels = [
            registry.async_get_or_create_child(
                config_entry_id=owner.entry_id, identifiers={("ipp", f"private-channel-{number}")},
                name=f"Private channel {number}", parent_device_id=parent.id,
            ) for number in (1, 2)
        ]
        assert devices() == (linked + 3, registered + 3)
        registry.async_update_child_device(channels[0].id, disabled_by=device_registry.DeviceEntryDisabler.USER)
        assert devices() == (linked + 2, registered + 3)
        print(f"PASS: Core {__version__} reload, late success, letter case and child devices")

        # A discovery that an administrator opened stays with Core after the
        # device vanishes, and IPP would add it without asking the printer.
        def progress():
            return {item["flow_id"] for item in flow.async_progress_by_handler("ipp")}

        local = conversation.async_get_agent(hass, entry.entry_id)
        assert isinstance(local, HomeAgent)
        before, entered = (await tool("scan_home")).data, printers()
        opened, vanished = await printer(190), await printer(191)
        # The frontend shows a discovery by configuring it without input.
        assert (await flow.async_configure(opened))["step_id"] == "zeroconf_confirm"
        gone = {f"Private-{number}._ipp._tcp.local." for number in (190, 191)}
        flow.async_dismiss_discovery_flows(ZeroconfServiceInfo, lambda info: info.name in gone)
        assert opened in progress() and vanished not in progress()
        report = (await tool("scan_home")).data
        assert report["ready"] == before["ready"] and report["manual"] == before["manual"] + 1, report
        assert report["opened"] == before["opened"] + 1, report
        with patch(setup, return_value=None) as loaded:
            for language, words, expected in (
                ("en", "add approved devices", "Already opened, so not added automatically: 1. Finish in Settings"),
                ("zh-Hant", "全部加入", "已開啟過的探索（1 筆）不會自動加入"),
            ):
                _, reply = await talk(words, language=language)
                assert expected in reply and not local.pending, reply
            _, reply = await talk("scan home")
            assert "Already opened" in reply, reply
            outcome = (await tool("connect_home")).data
            assert outcome["loaded"] == 0 and outcome["manual"] == report["manual"], outcome
            # Opened after the proposal and before the confirmation.
            late = await printer(192)
            thread, proposal = await talk("add approved devices")
            assert "Add 1 (ipp)?" in proposal and "not added automatically: 1." in proposal, proposal
            await flow.async_configure(late)
            _, summary = await talk("confirm add", thread)
            assert "0 loaded" in summary and "1 for manual review" in summary, summary
            assert not loaded.await_count and printers() == entered
            # An untouched discovery is added as before.
            untouched = await printer(193)
            thread, proposal = await talk("add approved devices")
            assert "Add 1 (ipp)?" in proposal and "not added automatically: 2." in proposal, proposal
            _, summary = await talk("confirm add", thread)
            assert "1 loaded" in summary and loaded.await_count == 1, summary
        assert untouched not in progress() and entries.async_entry_for_domain_unique_id("ipp", "private-id-193")
        assert {opened, late} <= progress() and printers() == entered + 1
        # Opened while an earlier device of the same batch is still being set up.
        ahead, behind = await printer(195), await printer(196)
        started.clear()
        release.clear()
        with (
            patch(setup, side_effect=held),
            patch("custom_components.agentic_discovery.ITEM_SECONDS", 1),
        ):
            thread, proposal = await talk("add approved devices")
            assert proposal.startswith("Add 2 (ipp)?"), proposal
            batch = asyncio.create_task(talk("confirm add", thread))
            await asyncio.wait_for(started.wait(), 10)
            await flow.async_configure(behind)
            _, summary = await asyncio.wait_for(batch, 10)
            assert "1 uncertain, 0 not submitted, 1 for manual review" in summary, summary
            # A reload while that setup still runs: the new instance does not
            # call its predecessor's submission an opened discovery.
            hint = entry.runtime_data.snapshot().opened
            assert await asyncio.wait_for(entries.async_reload(entry.entry_id), 10)
            assert ahead in progress() and entry.runtime_data.snapshot().opened == hint, hint
            local = conversation.async_get_agent(hass, entry.entry_id)
            model = await llm.async_get_api(hass, DOMAIN, context)
            _, reply = await talk("scan home")
            assert f"Already opened, so not added automatically: {hint}." in reply, reply
            release.set()
            await hass.async_block_till_done()
        assert ahead not in progress() and behind in progress() and printers() == entered + 2
        assert isinstance(local, HomeAgent)
        print("PASS: a discovery opened in settings is never added automatically; untouched ones are")

        # Outside the supported set the replies and the settings page name the reason.
        async def rendered(page, key):
            # As the frontend does: the viewer's language, then the placeholders.
            texts, values = {}, page["description_placeholders"] or {}
            for language in ("en", "zh-Hant"):
                strings = await translation.async_get_translations(hass, language, "options", {DOMAIN})
                texts[language] = re.sub(
                    r"\{(\w+)\}", lambda name: values[name[1]],
                    strings[f"component.{DOMAIN}.options.{key}"],
                )
            return texts

        ready = await printer(194)
        page = await entries.options.async_init(entry.entry_id)
        assert not page["errors"] and "version" not in (page["description_placeholders"] or {}), page
        for text in (await rendered(page, "step.init.description")).values():
            assert "{" not in text and "\n\n\n" not in text, text
        entries.options.async_abort(page["flow_id"])
        older = "2026.11.1"
        off = (f"Adding devices is off on Core {older}. This integration adds devices only on "
               "Core 2026.12.2, 2026.12.3 and 2026.12.4. Scanning and checks still work.")
        zh_off = f"這個 Core 版本（{older}）不開放加入裝置，只在 Core 2026.12.2、2026.12.3 與 2026.12.4 開放；盤點與核對仍可使用。"
        with (
            patch("custom_components.agentic_discovery.__version__", older),
            patch.object(entry.runtime_data, "refresh", return_value="requested") as rescan,
            patch(setup, return_value=None) as loaded,
        ):
            for words, language, expected in (
                ("add approved devices", "en", off), ("discover and add all", "en", off),
                ("全部加入", "zh-Hant", zh_off), ("掃描並全部加入", "zh-Hant", zh_off),
            ):
                _, reply = await talk(words, language=language)
                assert reply == expected and not local.pending, (words, reply)
            # The counts keep their hints, and advice keeps the safeguards. The version note comes last.
            for words, language, expected, hint in (
                ("scan home", "en", off, "Already opened, so not added automatically"),
                ("掃描家裡的設備", "zh-Hant", zh_off, "已開啟過的探索"),
                ("is it safe to add all devices?", "en", off, "start only if you reply"),
                ("全部加入安全嗎", "zh-Hant", zh_off, "才會開始"),
            ):
                _, reply = await talk(words, language=language)
                assert reply.endswith(expected) and hint in reply, (words, reply)
            # The settings page shows a translated warning in either language.
            page = await entries.options.async_init(entry.entry_id)
            assert page["errors"] == {"base": "unsupported_core"}, page
            assert await rendered(page, "error.unsupported_core") == {
                "en": f"Adding devices is off on Core {older}. This integration adds devices only on "
                      "Core 2026.12.2 / 2026.12.3 / 2026.12.4. Permissions, scanning and checks still work.",
                "zh-Hant": f"這個 Core 版本（{older}）不開放加入裝置，只在 Core 2026.12.2 / 2026.12.3 / 2026.12.4 開放。"
                           "授權、盤點與核對仍可使用。",
            }, page
            entries.options.async_abort(page["flow_id"])
            report = (await tool("scan_home")).data
            assert report["supported_core"] is False and report["ready"] == 0, report
            rescan.assert_not_called()
            assert not loaded.await_count and ready in progress()
        thread, proposal = await talk("add approved devices")
        assert proposal.startswith("Add 1 (ipp)?") and local.pending, proposal
        await talk("cancel", thread)
        print("PASS: a Core outside the supported set says in replies and settings why nothing is added")
    finally:
        await hass.async_stop(force=True)


SCENARIOS = {"core": verify, "release": release}


def main(name):
    with tempfile.TemporaryDirectory() as directory:
        config = Path(directory)
        (config / "configuration.yaml").write_text("homeassistant: {}\n")
        (config / ".HA_VERSION").write_text(__version__)
        shutil.copytree(Path(__file__).parent / "custom_components", config / "custom_components")
        # Docker --network none exposes only loopback. Keep the real shared
        # Zeroconf sockets and lifecycle without joining the host network.
        with (
            patch("homeassistant.components.zeroconf._async_get_zc_args",
                  return_value={"interfaces": ["127.0.0.1"], "ip_version": IPVersion.V4Only}),
            asyncio.Runner(loop_factory=create_event_loop) as runner,
        ):
            runner.run(SCENARIOS[name](directory))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        # Each scenario starts its own Core in a fresh process.
        for scenario in SCENARIOS:
            subprocess.run([sys.executable, __file__, scenario], check=True)
