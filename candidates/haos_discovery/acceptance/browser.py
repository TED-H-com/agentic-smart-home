"""Exercise the packaged integration through a fresh Core server and Chromium."""
import json
import os
import secrets
import subprocess
import sys
import time
from ipaddress import IPv4Address
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

DOMAIN = "agentic_discovery"
ENABLE = Path(__file__).resolve().parents[3] / "scripts/enable-discovery.py"


def enable(base: str, token: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run the documented one-line command as an operator would, with no .env file."""
    return subprocess.run(
        [sys.executable, str(ENABLE), "--env", os.devnull, *arguments], capture_output=True, text=True,
        env={**os.environ, "HA_URL": base, "HA_TOKEN": token}, timeout=300, check=False,
    )


def restart_lab(host: IPv4Address) -> None:
    """Restart only the labelled, unpublished container that serves this test."""
    container = os.environ["DISCOVERY_TEST_CONTAINER"]
    info = json.loads(subprocess.check_output(["docker", "inspect", "--type", "container", container]))[0]
    networks = info["NetworkSettings"]["Networks"]
    if (
        info["Id"] != container or info["Config"]["Labels"].get("agentic.discovery.lab") != "true"
        or info["HostConfig"]["PortBindings"] or len(networks) != 1
        or next(iter(networks.values()))["IPAddress"] != str(host)
        or not next(iter(networks)).startswith("discovery-test-")
    ):
        raise RuntimeError("Refusing to restart a non-lab container")
    subprocess.run(["docker", "restart", "--timeout", "45", container], timeout=60, check=True,
                   stdout=subprocess.DEVNULL)


def run():
    base = os.environ["DISCOVERY_TEST_URL"]
    host = IPv4Address(urlsplit(base).hostname or "")
    assert host.is_private and base == f"http://{host}:8123"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
        context = browser.new_context(locale="en-US", service_workers="block")
        context.route("**/*", lambda route: route.continue_()
                      if route.request.url.startswith(base + "/") else route.abort())
        http = context.request
        steps = http.get(base + "/api/onboarding").json()
        assert any(step["step"] == "user" and not step["done"] for step in steps)
        client = base + "/"
        password = secrets.token_hex(24)
        owner = http.post(base + "/api/onboarding/users", data={
            "client_id": client, "name": "Lab", "username": "discovery_lab",
            "password": password, "language": "en",
        })
        assert owner.ok, owner.status
        tokens = http.post(base + "/auth/token", form={
            "client_id": client, "code": owner.json()["auth_code"], "grant_type": "authorization_code",
        })
        assert tokens.ok, tokens.status
        headers = {"Authorization": "Bearer " + tokens.json()["access_token"]}

        def post(path, data):
            result = http.post(base + "/api/" + path, headers=headers, data=data)
            assert result.ok, (path, result.status)
            return result.json()

        for step in ("core_config", "analytics", "integration"):
            if any(s["step"] == step and not s["done"] for s in steps):
                post("onboarding/" + step, {"client_id": client, "redirect_uri": client}
                     if step == "integration" else {})
        # The documented enable command adds the integration: a backup first,
        # nothing approved, then a read-only check. A bad token changes nothing.
        token = tokens.json()["access_token"]
        entries = base + "/api/config/config_entries/entry?domain=" + DOMAIN
        refused = enable(base, "not-a-token")
        assert refused.returncode == 1 and "administrator" in refused.stderr, refused
        assert "not-a-token" not in refused.stdout + refused.stderr
        assert http.get(entries, headers=headers).json() == []
        enabled = enable(base, token)
        assert enabled.returncode == 0, enabled
        for expected in ("backup created", "no device family approved", "approved families: none",
                         "external AI tools (Preview): off", "DONE"):
            assert expected in enabled.stdout, (expected, enabled.stdout)
        saved_backups = subprocess.check_output(
            ["docker", "exec", os.environ["DISCOVERY_TEST_CONTAINER"], "sh", "-c", "ls /config/backups"], text=True
        ).split()
        assert len(saved_backups) == 1 and saved_backups[0].endswith(".tar"), saved_backups
        again = enable(base, token)
        assert again.returncode == 0 and "already added" in again.stdout and "backup" not in again.stdout, again
        [installed] = http.get(entries, headers=headers).json()
        entry_id = installed["entry_id"]
        print("PASS: one command made a backup, added the integration with nothing approved and checked it")
        page = context.new_page()
        page.set_default_timeout(20000)
        page.goto(client, wait_until="domcontentloaded")
        auth = page.locator("ha-auth-flow")
        auth.locator('input[autocomplete="username"],input[name="username"]').first.fill("discovery_lab")
        auth.locator('input[type="password"]').first.fill(password)
        auth.locator("form .action ha-button").first.click()
        page.wait_for_function("Boolean(document.querySelector('home-assistant')?.hass?.user)")
        page.goto(base + "/config/integrations/integration/" + DOMAIN, wait_until="domcontentloaded")
        page.get_by_text("Agentic Home Discovery", exact=True).filter(visible=True).first.wait_for()

        def call(message):
            return page.evaluate("(message) => document.querySelector('home-assistant').hass.callWS(message)", message)

        def open_guide():
            page.keyboard.press("Escape")
            page.locator("dialog-data-entry-flow").wait_for(state="hidden")
            page.locator('a[href="/agentic-home"]').first.click()
            panel = page.locator("agentic-home-guide")
            panel.get_by_role("heading", name="Choose one device").wait_for(timeout=40000)
            return panel

        agents = call({"type": "conversation/agent/list", "language": "en"})["agents"]
        [agent] = [item for item in agents if item["name"] == "Agentic Home"]
        # Like HA's text chat, subscribe and use the unsubscribe callback on
        # intent-end. A coalesced reply can arrive before subscribe resolves.
        pipeline = call({
            "type": "assist_pipeline/pipeline/create", "name": "Discovery test",
            "conversation_engine": agent["id"], "conversation_language": "en", "language": "en",
            "stt_engine": None, "stt_language": None, "tts_engine": None, "tts_language": None,
            "tts_voice": None, "wake_word_entity": None, "wake_word_id": None,
        })
        for _ in range(3):
            outcome = page.evaluate("""async (id) => {
                const conn = document.querySelector("home-assistant").hass.connection;
                let unsubscribe;
                let finish;
                const result = new Promise(resolve => {finish = resolve;});
                const timer = setTimeout(() => finish("timeout"), 10000);
                unsubscribe = await conn.subscribeMessage(event => {
                    if (event.type === "error") finish("pipeline error");
                    if (event.type === "intent-end") {
                        const speech = event.data.intent_output.response.speech.plain.speech;
                        finish(unsubscribe ? speech : "reply before subscription");
                    }
                }, {type:"assist_pipeline/run", pipeline:id, start_stage:"intent",
                    end_stage:"intent", input:{text:"scan home"}});
                const text = await result;
                clearTimeout(timer);
                await unsubscribe();
                return text;
            }""", pipeline["id"])
            assert "registered devices" in outcome, outcome
        print("PASS: Assist subscription resolves before each fast local answer")
        for language, text, expected in (
            ("en", "scan home", "registered devices"), ("zh-Hant", "驗證設定", "實機"),
        ):
            reply = call({"type": "conversation/process", "text": text, "language": language,
                          "agent_id": agent["id"]})
            assert expected in reply["response"]["speech"]["plain"]["speech"]
        options = "config/config_entries/options/flow"
        form = post(options, {"handler": entry_id})
        refreshed = post(options + "/" + form["flow_id"], {"refresh": True, "domains": []})
        assert refreshed["type"] == "form" and not refreshed.get("errors"), refreshed.get("errors")
        assert "registered" in refreshed["description_placeholders"]
        assert refreshed["description_placeholders"]["linked"] == "0"
        capabilities = call({"type": "diagnostics/get", "domain": DOMAIN})
        assert capabilities["handlers"]["config_entry"]
        url = base + "/api/diagnostics/config_entry/" + entry_id
        assert http.get(url).status == 401
        report = http.get(url, headers=headers)
        assert report.ok and "attachment" in report.headers["content-disposition"]
        data = report.json()["data"]
        assert data["approved_families"] == [] and data["mdns_available"]
        assert data["external_tools"] is False
        assert data["verification"]["linked"] == 0 and entry_id not in str(data)
        for _ in range(30):
            flows = call({"type": "config_entries/flow/progress"})
            if any(f["handler"] == "ipp" and f["step_id"] == "zeroconf_confirm" for f in flows):
                break
            time.sleep(1)
        else:
            raise AssertionError("No IPP confirmation from the isolated mDNS advertisement")
        discovery = http.get(url, headers=headers).json()["data"]["discovery"]
        assert discovery["discovered"] > 0 and discovery["ready"] == 0, discovery
        print("PASS: real multicast found the IPP endpoint, no authorization by default")
        row = page.locator(f'ha-config-entry-row[data-entry-id="{entry_id}"]')
        button = row.get_by_role("button", name="Configure", exact=True)
        button.press("Enter")
        dialog = page.locator("dialog-data-entry-flow")
        dialog.get_by_text("0 linked enabled devices", exact=False).first.wait_for()
        dialog.get_by_text("IPP × 1", exact=False).first.wait_for()
        # The Preview switch is labelled as such and starts off.
        dialog.get_by_text("Preview: let external AI models propose devices", exact=False).first.wait_for()
        print("PASS: admin diagnostics download, anonymous denial and native options rendered")
        print("PASS: fresh owner, Chromium integration page, Assist listing, bilingual chat and options refresh")
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)[:120]))
        guide = open_guide()
        guide.get_by_role("button", name="ipp ·", exact=False).click()
        guide.get_by_role("button", name="Confirm add").wait_for()
        guide.get_by_role("button", name="Cancel").click()
        guide.get_by_text("Cancelled.", exact=True).wait_for()
        assert call({"type": "agentic_discovery/guide", "action": "confirm", "ticket": "missing"})["status"] == "stale"
        print("PASS: native sidebar, single-device review, cancellation and stale ticket")
        def choose_in_chat():
            guide.get_by_role("button", name="Start local chat").click()
            guide.get_by_role("button", name="List devices", exact=True).click()
            guide.get_by_role("button", name="1 · IPP", exact=False).click()
            guide.get_by_role("button", name="Approve listed devices").wait_for()

        chat = {"type": "agentic_discovery/guide", "action": "chat", "language": "en"}
        original = call({**chat, "text": "list printers"})
        assert original["stage"] == "choose"
        def select_reply():
            return call({**chat, "text": "choose 1", "ticket": original["ticket"]})

        assert select_reply()["stage"] == "one"
        assert select_reply()["status"] == "expired"
        choose_in_chat()
        guide.get_by_role("button", name="Cancel request").click()
        guide.get_by_text("Pending request cancelled.", exact=False).wait_for()
        field = guide.get_by_role("textbox", name="Ask about a device or rule")
        field.fill("confirm add")
        field.press("Enter")
        guide.get_by_text("No active request", exact=False).wait_for()
        assert http.get(url, headers=headers).json()["data"]["verification"]["linked"] == 0
        guide.get_by_role("button", name="Check status").click()
        page.locator("agentic-home-guide[aria-busy=false]").wait_for()
        print("PASS: local chat rejected repeated choice and confirmation after cancellation")
        saved = post(options + "/" + form["flow_id"], {"domains": ["ipp"]})
        assert saved["type"] == "create_entry"
        eligible = http.get(url, headers=headers).json()["data"]["discovery"]
        assert eligible["by_integration"]["ipp"] == 1, eligible

        def ask(text, thread=None):
            message = {"type": "conversation/process", "text": text, "language": "en", "agent_id": agent["id"]}
            if thread:
                message["conversation_id"] = thread
            answer = call(message)
            return answer["conversation_id"], answer["response"]["speech"]["plain"]["speech"]

        _, summary = ask("scan home")
        assert "1 ready" in summary and "unapproved" not in summary
        thread, proposal = ask("add approved devices")
        assert thread and "Add 1 (ipp)" in proposal, proposal
        assert http.get(url, headers=headers).json()["data"]["verification"]["linked"] == 0
        _, cancelled = ask("cancel", thread)
        assert "cancelled" in cancelled, cancelled
        choose_in_chat()
        guide.get_by_role("button", name="Approve listed devices").click()
        guide.get_by_text("1 loaded", exact=False).first.wait_for()
        page.locator("agentic-home-guide[aria-busy=false]").wait_for()
        print("PASS: local sidebar approval used the native Assist agent")
        _, replay = ask("confirm add", thread)
        assert "No active request" in replay, replay
        verified = http.get(url, headers=headers).json()["data"]
        assert verified["verification"] == {"loaded": 1, "unloaded": 0, "linked": 1}, verified
        assert verified["discovery"]["ready"] == 0
        sensors = call({"type": "config/entity_registry/list"})
        [sensor] = [item["entity_id"] for item in sensors
                    if item["platform"] == "ipp" and item["disabled_by"] is None
                    and item["entity_id"].startswith("sensor.") and not item["entity_category"]]
        state_url = base + "/api/states/" + sensor
        assert http.get(state_url, headers=headers).json()["state"] == "idle"
        print("PASS: Assist confirmed one native IPP setup, refused replay and read the real driver state")
        guide.get_by_role("button", name="Check status").click()
        guide.locator("main").wait_for()
        page.locator("agentic-home-guide[aria-busy=false]").wait_for()
        guide.locator("summary").first.click()
        guide.get_by_text(" · idle · ", exact=False).first.wait_for()
        area = call({"type": "config/area_registry/create", "name": "Printer lab"})
        page.wait_for_function("id => document.querySelector('home-assistant').hass.areas[id]", arg=area["area_id"])
        guide.get_by_role("button", name="Check status").click()
        guide.locator("main").wait_for()
        page.locator("agentic-home-guide[aria-busy=false]").wait_for()
        guide.locator("summary").first.click()
        guide.get_by_role("combobox", name="Room", exact=True).select_option(area["area_id"])
        page.once("dialog", lambda dialog: dialog.accept())
        guide.get_by_role("button", name="Save room").click()
        guide.get_by_text("Room verified.", exact=True).wait_for()
        assert not errors, errors
        print("PASS: admin verified IPP state and room assignment in the sidebar")
        # Only simulated HA demo lights on the isolated bridge.
        def rules():
            return [s for s in page.evaluate("Object.values(document.querySelector('home-assistant').hass.states)"
                                              ".filter(s=>s.entity_id.startsWith('automation.'))")
                    if str(s["attributes"].get("id", "")).startswith("agentic_")]

        guide.get_by_role("button", name="Check 7 days", exact=False).click()
        guide.get_by_text("Days with recorded", exact=False).wait_for()
        light = guide.get_by_role("combobox", name="Light", exact=True).input_value()
        _, suggestion = ask(f"Turn on {light} at 18:30 on weekdays")
        assert "Nothing saved" in suggestion, suggestion
        guide.get_by_role("button", name="Start local chat").click()
        guide.get_by_role("button", name="Plan a light rule").click()
        guide.get_by_role("button", name="at 18:30 on weekdays", exact=False).click()
        assert light in field.input_value()
        field.press("Enter")
        guide.get_by_role("button", name="Mon Tue Wed Thu Fri", exact=False).click()
        guide.get_by_text("Upcoming in HA local time").wait_for()
        assert guide.locator("ol li").count() == 3
        assert not rules()
        guide.get_by_role("button", name="Back without saving").click()
        for phrase in (f"每週一、三、五晚上六點半開{light}",
                       f"turn on {light} at 6:30 pm every Monday, Wednesday and Friday"):
            field.fill(phrase)
            field.press("Enter")
            guide.get_by_role("button", name="Mon Wed Fri · 18:30", exact=False).click()
            guide.get_by_role("button", name="Edit draft").click()
            assert guide.get_by_label("Local time").input_value() == "18:30"
            assert guide.get_by_label("Wed", exact=True).is_checked()
            assert not guide.get_by_label("Thu", exact=True).is_checked()
            guide.get_by_label("Wed", exact=True).uncheck()
            guide.get_by_label("Local time").fill("19:03")
            guide.get_by_role("button", name="Preview only").click()
            guide.get_by_text("Mon Fri · 19:03", exact=False).first.wait_for()
            guide.get_by_role("button", name="Back without saving").click()
            assert guide.get_by_label("Local time").input_value() == "19:03"
            guide.get_by_role("button", name="Cancel edits").click()
            assert phrase in guide.get_by_role("log").inner_text()
            assert not rules()
        print("PASS: bilingual spoken weekday draft, edit, re-preview and return to chat with no writes")
        field.fill("每天 18:05 開" + light)
        field.press("Enter")
        guide.get_by_role("button", name="Daily · 18:05", exact=False).click()
        print("PASS: native agent draft, English weekday preview, return and Chinese daily request")
        guide.get_by_text("Simulation · no device calls", exact=True).wait_for()
        guide.get_by_role("button", name="Replay 24 hours", exact=False).click()
        guide.get_by_text("Estimated against recorded states", exact=False).wait_for()
        assert guide.locator("li time").count() == 1
        guide.get_by_role("button", name="Replay 7 days").click()
        page.locator("agentic-home-guide[aria-busy=false]").wait_for()
        assert 6 <= guide.locator("li time").count() <= 8
        assert not rules()
        guide.get_by_role("button", name="Save and enable in HA").click()
        page.locator("agentic-home-guide[aria-busy=false]").wait_for()
        note = guide.locator("#message").inner_text()
        assert note == "Saved and enabled.", (note, errors)
        [rule] = rules()
        assert rule["state"] == "on"
        print("PASS: preview made no changes, confirmed light rule loaded into native HA")
        light = rule["attributes"]["friendly_name"].split(" · ")[1]
        def request(action, **args):
            return call({"type": "agentic_discovery/guide", "action": action, "light": light, **args})

        assert request("replay", when="08:15", period="month") == {"status": "invalid"}
        assert request("replay", when="08:15", on_date="2020-01-01", period="week") == {"status": "no_events"}
        assert request("replay", rule=rule["entity_id"], before={}) == {"status": "changed"}
        assert request("preview", when="18:05").get("status") == "duplicate"
        assert request("reserve", when="18:06", on_date="2020-01-01")["status"] == "expired"
        lease = request("reserve", when="19:07")["ticket"]
        request("release", ticket="stale")
        assert request("reserve", when="19:07")["status"] == "busy"
        request("release", ticket=lease)
        print("PASS: duplicate rule and overlapping sidebar saves refused")
        post("services/light/turn_on", {"entity_id": light})
        post("services/automation/trigger", {"entity_id": rule["entity_id"], "skip_condition": False})
        guide.get_by_role("combobox", name="Rule", exact=True).select_option(rule["entity_id"])
        guide.get_by_role("button", name="Explain runs").click()
        guide.get_by_text("a condition blocked", exact=False).wait_for()
        _, evidence = ask("explain " + rule["entity_id"])
        assert "a condition blocked" in evidence and "60 seconds" in evidence, evidence
        guide.get_by_role("combobox", name="Time range").select_option("last_night")
        guide.get_by_role("button", name="Explain runs").click()
        guide.get_by_text("HA local time", exact=False).first.wait_for()
        _, night = ask(f"why didn't {light} turn on last night?")
        _, chinese = ask(f"昨晚{light}怎麼沒亮？")
        assert "HA local time" in night and "HA local time" in chinese, (night, chinese)
        assert "18:00" in night and "18:00" in chinese
        for result in (night, chinese):
            assert ("No saved run in this period" in result) or ("60 seconds" in result), result
        print("PASS: saved guard identified and last-night window applied in two languages")
        _, detail = ask(f"why didn't {light} turn on?")
        assert rule["entity_id"] in detail and "a condition blocked" in detail, detail
        print("PASS: real condition trace on simulated light explained in panel and Assist")

        def click_rule():
            guide.get_by_role("button", name="Agentic Home · light.", exact=False).first.click()
            guide.get_by_role("button", name="Remove rule").wait_for()

        def save():
            guide.get_by_role("button", name="Save and enable in HA").click()
            page.locator("agentic-home-guide[aria-busy=false]").wait_for()
            assert guide.locator("#message").inner_text() == "Saved and enabled."

        click_rule()
        guide.get_by_role("button", name="Replay 7 days").click()
        guide.get_by_text("Estimated against recorded states", exact=False).wait_for()
        assert 6 <= guide.locator("li time").count() <= 8
        assert len(rules()) == 1 and rules()[0]["state"] == "on"
        print("PASS: draft and saved weekly replay, timestamps, invalid period and stale config")
        assert guide.get_by_label("Local time").input_value() == "18:05"
        guide.get_by_role("combobox", name="Turn on", exact=True).select_option("clock")
        guide.get_by_label("Local time").fill("20:10")
        guide.get_by_role("button", name="Weekend", exact=True).click()
        guide.get_by_role("button", name="Preview only").click()
        guide.get_by_text("Simulation · no device calls", exact=True).wait_for()
        page.evaluate("() => {window.realNow = Date.now; Date.now = () => window.realNow()+91000}")
        try:
            guide.get_by_role("button", name="Save and enable in HA").click()
            guide.get_by_text("Preview expired.", exact=False).wait_for()
        finally:
            page.evaluate("() => {Date.now = window.realNow; delete window.realNow}")
        assert guide.get_by_label("Local time").input_value() == "20:10"
        assert guide.get_by_label("Sat", exact=True).is_checked()
        assert not guide.get_by_label("Mon", exact=True).is_checked()
        assert "18:05" in rules()[0]["attributes"]["friendly_name"]
        guide.get_by_role("button", name="Preview only").click()
        save()
        assert "20:10 · sat, sun" in rules()[0]["attributes"]["friendly_name"]
        assert request("preview", when="20:10", week="67")["status"] == "duplicate"
        assert request("preview", when="20:10", week="12", device="replaced")["status"] == "changed"
        guide.get_by_role("combobox", name="Light", exact=True).select_option(light)
        guide.get_by_role("combobox", name="Turn on", exact=True).select_option("clock")
        guide.get_by_label("Local time").fill("20:10")
        guide.get_by_role("button", name="Preview only").click()
        guide.get_by_role("button", name="Review remaining days · Mon Tue Wed Thu Fri", exact=False).click()
        assert not guide.get_by_label("Sat", exact=True).is_checked()
        assert guide.get_by_label("Thu", exact=True).is_checked()
        assert guide.get_by_label("Local time").input_value() == "20:10"
        guide.get_by_role("button", name="Preview only").click()
        guide.get_by_text("Upcoming in HA local time").wait_for()
        assert guide.get_by_text("Overlapping schedule.", exact=False).count() == 0
        assert len(rules()) == 1
        guide.get_by_role("button", name="Back without saving").click()
        guide.get_by_role("button", name="Cancel edits").click()
        print("PASS: narrowed a daily proposal around the existing weekend without modifying it")
        click_rule()
        assert guide.get_by_label("Sat", exact=True).is_checked()
        assert not guide.get_by_label("Mon", exact=True).is_checked()
        guide.get_by_role("button", name="Preview previous version").click()
        save()
        assert "18:05" in rules()[0]["attributes"]["friendly_name"]
        guide.get_by_role("combobox", name="Light", exact=True).select_option(light)
        guide.get_by_role("combobox", name="Turn on", exact=True).select_option("clock")
        guide.get_by_label("Local time").fill("18:05")
        guide.get_by_role("button", name="Preview only").click()
        guide.get_by_text("Already saved. No duplicate created.", exact=True).wait_for()
        assert len(rules()) == 1
        guide.get_by_role("button", name="Check status").click()
        page.locator("agentic-home-guide[aria-busy=false]").wait_for()
        [healthy] = request("health")["rules"]
        assert healthy["status"] == "ok" and set(healthy) == {"entity", "id", "status", "detail"}, healthy
        assert "檢查通過" in request("health", language="zh-Hant")["rules"][0]["detail"]
        guide.get_by_role("combobox", name="Light", exact=True).select_option(light)
        guide.get_by_role("combobox", name="Turn on", exact=True).select_option("clock")
        guide.get_by_label("Local time").fill("18:05")
        guide.get_by_role("button", name="Weekend", exact=True).click()
        guide.get_by_role("button", name="Preview only").click()
        guide.get_by_text("Overlapping schedule.", exact=False).wait_for()
        assert request("preview", when="18:05", week="67")["shared"] == [rule["entity_id"]]
        assert request("preview", when="18:06", week="67")["shared"] == []
        assert len(rules()) == 1
        save()
        assert len(rules()) == 2
        guide.get_by_role("button", name="Check light rules").click()
        guide.get_by_text("Review 2 · Paused 0 · Passed 0").wait_for()
        assert len(guide.get_by_role("link", name="Open HA editor").all()) == 2
        for phrase in ("check light rules", "檢查燈光規則"):
            _, report = ask(phrase)
            assert "Review 2." in report and "Same trigger" in report, report
        guide.get_by_role("button", name="Inspect rule").first.click()
        guide.get_by_role("button", name="Pause", exact=True).click()
        guide.get_by_text("Change verified.", exact=True).wait_for()
        guide.get_by_role("button", name="Check light rules").click()
        guide.get_by_text("Review 0 · Paused 1 · Passed 1").wait_for()
        guide.get_by_role("button", name="Inspect rule").first.click()
        page.once("dialog", lambda dialog: dialog.accept())
        guide.get_by_role("button", name="Remove rule").click()
        guide.get_by_text("Change verified.", exact=True).wait_for()
        assert len(rules()) == 1 and rules()[0]["state"] == "on"
        print("PASS: native rule overlap found in panel and Assist and cleared by pausing one")
        for label, expected in (("Pause", "off"), ("Resume", "on")):
            click_rule()
            guide.get_by_role("button", name=label, exact=True).click()
            guide.get_by_text("Change verified.", exact=True).wait_for()
            assert rules()[0]["state"] == expected
        click_rule()
        page.once("dialog", lambda dialog: dialog.accept())
        guide.get_by_role("button", name="Remove rule").click()
        guide.get_by_text("Change verified.", exact=True).wait_for()
        assert not rules() and not errors, errors
        assert request("health")["rules"] == []
        print("PASS: edited, restored, paused, resumed and removed the native rule")
        test_id = "agentic_" + "7" * 32
        path = "config/automation/config/" + test_id
        past = request("preview", when="12:00", on_date="2020-01-01")["config"]
        def wait_loaded(expected):
            # Native REST writes schedule reload as a background task.
            deadline = time.monotonic() + 6
            while True:
                rows = request("health")["rules"]
                statuses = [row["status"] for row in rows]
                if statuses == expected:
                    return rows
                assert time.monotonic() < deadline, (statuses, expected)
                time.sleep(0.1)

        post(path, past)
        [old] = wait_loaded(["expired"])
        before = {**past, "id": test_id}
        assert request("replay", rule=old["entity"], before=before) == {"status": "no_events"}
        guide.get_by_role("button", name="Check status", exact=True).click()
        click_rule()
        post(path, {**past, "alias": "Changed in HA"})
        # The UI must reject the stale draft immediately, even before native reload finishes.
        guide.get_by_role("button", name="Replay 7 days").click()
        guide.get_by_text("Rule or devices changed. Review again.", exact=True).wait_for()
        wait_loaded(["external"])
        assert request("replay", rule=old["entity"], before=before) == {"status": "changed"}
        assert http.delete(base + "/api/" + path, headers=headers).ok
        wait_loaded([])
        print("PASS: one-time and externally edited native rules distinguished")
        # Onboarding also installs an internet radio catalog. Finish its
        # pending setup on this offline bridge before restarting the lab.
        radio_url = base + "/api/config/config_entries/entry?domain=radio_browser"
        [radio] = http.get(radio_url, headers=headers).json()
        assert radio["source"] == "onboarding" and radio["domain"] == "radio_browser"
        call({"type": "config_entries/disable", "entry_id": radio["entry_id"], "disabled_by": "user"})
        assert http.get(radio_url, headers=headers).json()[0]["disabled_by"] == "user"
        browser.close()
        restart_lab(host)
        # A new connection and an existing owner credential must reach the
        # same saved entry. No new onboarding or configuration POST.
        client_after_boot = playwright.request.new_context(extra_http_headers=headers)
        try:
            for _ in range(90):
                try:
                    status = client_after_boot.get(base + "/api/config", timeout=3000)
                except PlaywrightError:
                    time.sleep(1)
                    continue
                if status.ok and status.json()["state"] == "RUNNING":
                    break
                time.sleep(1)
            else:
                raise AssertionError("Core did not resume the authenticated session")
            restored = client_after_boot.get(url)
            assert restored.ok, restored.status
            record = restored.json()["data"]
            assert record["entry_state"] == "loaded" and record["approved_families"] == ["ipp"]
            assert not record["setup_in_progress"]
            assert record["verification"] == verified["verification"]
            assert client_after_boot.get(state_url).json()["state"] == "idle"
            print("PASS: the original IPP sensor is still linked and idle after restart")
            print("PASS: cold Core restart preserved owner access, entry identity and IPP permission")
            status = enable(base, token, "--status")
            assert status.returncode == 0 and "approved families: ipp" in status.stdout, status
            # Rolling back removes only this integration. The printer it added stays.
            removed = enable(base, token, "--rollback")
            assert removed.returncode == 0 and "entry removed" in removed.stdout, removed
            assert client_after_boot.get(entries).json() == []
            assert client_after_boot.get(state_url).json()["state"] == "idle"
            assert enable(base, token, "--status").returncode == 1
            print("PASS: status check and rollback; the printer added earlier is untouched")
        finally:
            client_after_boot.dispose()


if __name__ == "__main__":
    run()
