"""Exercise the actual HA flow manager, authorization and LLM tool registry offline."""
import asyncio
import shutil
import tempfile
from ipaddress import IPv4Address
from pathlib import Path
from unittest.mock import patch

from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.bootstrap import async_setup_hass
from homeassistant.components import conversation
from homeassistant.components.ipp.const import CONF_LEGACY_TLS
from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF, ConfigEntryState
from homeassistant.const import __version__
from homeassistant.core import Context
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import llm, translation
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.runner import RuntimeConfig, create_event_loop

DOMAIN = "agentic_discovery"


async def verify(directory):
    hass = await async_setup_hass(RuntimeConfig(directory, skip_pip=True))
    assert hass and not hass.config.recovery_mode
    try:
        await hass.async_start()
        entries = hass.config_entries
        flow = entries.flow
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

        async def call(name, instance=api):
            result = await instance.async_call_tool(llm.ToolInput(name, {}))
            assert not result.error
            return result.data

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

        async def policy(domains):
            options = await entries.options.async_init(entry.entry_id)
            await entries.options.async_configure(options["flow_id"], {"domains": domains})
            assert entry.options["domains"] == domains

        async def talk(text, thread=None, language="en"):
            result = await conversation.async_converse(
                hass, text, thread, api.llm_context.context, language=language, agent_id=entry.entry_id
            )
            return result.conversation_id, result.response.speech["plain"]["speech"]

        await printer(1)
        await printer(2)
        thread, spoken = await talk("scan home")
        assert thread and "2 pending" in spoken and "Private" not in spoken, spoken
        _, spoken = await talk("掃描家裡的設備", language="zh-Hant")
        assert "待設定 2" in spoken, spoken
        report = await call("scan_home")
        assert report["discovered"] == 2 and report["ready"] == 0
        assert "private" not in str(report).lower() and "192.0.2" not in str(report)
        assert {tool.name for tool in api.tools} == {"scan_home"}
        dashboard = await entries.options.async_init(entry.entry_id)
        counts = dashboard["description_placeholders"]
        assert counts and counts["discovered"] == "2" and counts["manual"] == "2"
        entries.options.async_abort(dashboard["flow_id"])
        await policy(["ipp"])
        authorized = await agent(GROUP_ID_ADMIN)
        restricted = await entry.runtime_data.enroll(authorized.llm_context, ())
        assert restricted.data["loaded"] == 0 and not entries.async_entries("ipp")
        assert (await call("scan_home", authorized))["ready"] == 2
        with patch("homeassistant.components.ipp.async_setup_entry", return_value=None) as setup:
            outcome = await call("connect_home", authorized)
            assert outcome["loaded"] == 2 and setup.await_count == 2, outcome
            assert all(e.state is ConfigEntryState.LOADED for e in entries.async_entries("ipp"))
            assert (await call("connect_home", authorized))["loaded"] == 0
            assert setup.await_count == 2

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
        await policy([])
        assert (await call("connect_home", authorized))["loaded"] == 0
        assert len(entries.async_entries("ipp")) == 2
        await policy(["ipp"])
        with patch.object(flow, "async_configure", side_effect=TimeoutError("sensitive")) as failing:
            failed = await call("connect_home", authorized)
            assert failed["uncertain"] == 1 and "sensitive" not in str(failed)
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
        await printer(5)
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
        native = await entries.options.async_init(entry.entry_id)
        seventh = await printer(7)
        with patch("homeassistant.components.ipp.async_setup_entry", return_value=None) as ui_setup:
            outcome = await entries.options.async_configure(
                native["flow_id"], {"domains": ["ipp"], "devices": [sixth]}
            )
            assert outcome["description_placeholders"] is not None
            assert outcome["reason"] == "batch" and outcome["description_placeholders"]["loaded"] == "1"
            assert ui_setup.await_count == 1 and entries.async_entry_for_domain_unique_id("ipp", "private-id-6")
            assert flow.async_get(seventh) and entry.options == {"domains": ["ipp"]}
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


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        config = Path(directory)
        (config / "configuration.yaml").write_text("homeassistant: {}\n")
        (config / ".HA_VERSION").write_text(__version__)
        shutil.copytree(Path(__file__).parent / "custom_components", config / "custom_components")
        with asyncio.Runner(loop_factory=create_event_loop) as runner:
            runner.run(verify(directory))
