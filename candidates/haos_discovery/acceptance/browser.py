"""Exercise the packaged integration through a fresh Core server and Chromium."""
import os
import secrets
from ipaddress import IPv4Address
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

DOMAIN = "agentic_discovery"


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
        row = page.locator(f'ha-config-entry-row[data-entry-id="{entry_id}"]')
        button = row.locator('ha-icon-button[slot="end"] button')
        button.press("Enter")
        dialog = page.locator("dialog-data-entry-flow")
        dialog.get_by_text("0 linked enabled devices", exact=False).first.wait_for()
        print("PASS: admin diagnostics download, anonymous denial and native options rendered")
        print("PASS: fresh owner, Chromium integration page, Assist listing, bilingual chat and options refresh")
        browser.close()


if __name__ == "__main__":
    run()
