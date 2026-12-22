"""Exercise the packaged integration through a fresh Core server and Chromium."""
import json
import os
import secrets
import subprocess
import time
from ipaddress import IPv4Address
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

DOMAIN = "agentic_discovery"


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
        path = "config/config_entries/flow"
        flow = post(path, {"handler": DOMAIN})
        installed = post(path + "/" + flow["flow_id"], {"domains": []})
        assert installed["type"] == "create_entry"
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

        agents = call({"type": "conversation/agent/list", "language": "en"})["agents"]
        [agent] = [item for item in agents if item["name"] == "Agentic Home"]
        for language, text, expected in (
            ("en", "scan home", "registered devices"), ("zh-Hant", "驗證設定", "實機"),
        ):
            reply = call({"type": "conversation/process", "text": text, "language": language,
                          "agent_id": agent["id"]})
            assert expected in reply["response"]["speech"]["plain"]["speech"]
        options = "config/config_entries/options/flow"
        form = post(options, {"handler": installed["result"]["entry_id"]})
        refreshed = post(options + "/" + form["flow_id"], {"refresh": True, "domains": []})
        assert refreshed["type"] == "form" and not refreshed.get("errors"), refreshed.get("errors")
        assert "registered" in refreshed["description_placeholders"]
        assert refreshed["description_placeholders"]["linked"] == "0"
        entry_id = installed["result"]["entry_id"]
        capabilities = call({"type": "diagnostics/get", "domain": DOMAIN})
        assert capabilities["handlers"]["config_entry"]
        url = base + "/api/diagnostics/config_entry/" + entry_id
        assert http.get(url).status == 401
        report = http.get(url, headers=headers)
        assert report.ok and "attachment" in report.headers["content-disposition"]
        data = report.json()["data"]
        assert data["approved_families"] == [] and data["mdns_available"]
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
        button = row.locator('ha-icon-button[slot="end"] button')
        button.press("Enter")
        dialog = page.locator("dialog-data-entry-flow")
        dialog.get_by_text("0 linked enabled devices", exact=False).first.wait_for()
        dialog.get_by_text("IPP × 1", exact=False).first.wait_for()
        print("PASS: admin diagnostics download, anonymous denial and native options rendered")
        print("PASS: fresh owner, Chromium integration page, Assist listing, bilingual chat and options refresh")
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
        _, outcome = ask("confirm add", thread)
        assert "1 loaded" in outcome, outcome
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
        finally:
            client_after_boot.dispose()


if __name__ == "__main__":
    run()
