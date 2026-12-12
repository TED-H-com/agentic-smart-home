// This fixture touches only the throwaway GitHub runner's loopback HAOS guest.
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { pathToFileURL } from "node:url";

const base = "http://127.0.0.1:18123";
const source = "https://github.com/TED-H-com/agentic-smart-home";
const branch = "haos-native-ingress-preview";
const expected = "fe57bf8daac5a47598967f7e33cfbc2719f941ef";
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let phase = "preview revision check";
let ws;
let browser;

function assert(ok, code) {
  if (!ok) throw new Error(code);
}
function verifyRevision() {
  const result = execFileSync("git", ["ls-remote", "--exit-code", source, "refs/heads/" + branch], {
    encoding: "utf8", timeout: 20000, stdio: ["ignore", "pipe", "ignore"],
  });
  assert(result.split(/\s/)[0] === expected, "preview head differs from pinned revision");
}
async function request(path, { token, data, fields, cookie } = {}) {
  assert(path.startsWith("/") && !path.startsWith("//"), "refusing non-loopback path");
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (cookie) headers.Cookie = cookie;
  let body;
  if (fields) body = new URLSearchParams(fields);
  if (data) { body = JSON.stringify(data); headers["Content-Type"] = "application/json"; }
  return fetch(base + path, { headers, body, method: body !== undefined ? "POST" : "GET",
    redirect: "manual", signal: AbortSignal.timeout(20000) });
}
async function json(path, options) {
  const result = await request(path, options);
  assert(result.ok, "HTTP " + result.status);
  return result.json();
}

function connect(token) {
  ws = new WebSocket(base.replace(/^http:/, "ws:") + "/api/websocket");
  let seq = 0;
  const pending = new Map();
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("WebSocket auth deadline")), 15000);
    ws.addEventListener("error", () => { clearTimeout(timer); reject(new Error("WebSocket transport failure")); });
    ws.addEventListener("message", (event) => {
      let m;
      try { m = JSON.parse(event.data); } catch { return; }
      if (m.type === "auth_required") ws.send(JSON.stringify({type:"auth", access_token:token}));
      if (m.type === "auth_invalid") { clearTimeout(timer); reject(new Error("WebSocket denied")); }
      if (m.type === "auth_ok") {
        clearTimeout(timer);
        resolve((message, limit = 30000) => new Promise((success, failure) => {
          const id = ++seq;
          const deadline = setTimeout(() => { pending.delete(id); failure(new Error("WebSocket command deadline")); }, limit);
          pending.set(id, (reply) => {
            clearTimeout(deadline);
            if (reply.success) success(reply.result);
            else {
              const code = reply.error?.code;
              failure(new Error("WebSocket command rejected" + (/^[a-z_]+$/.test(code ?? "") ? " " + code : "")));
            }
          });
          ws.send(JSON.stringify({ id, ...message }));
        }));
      }
      if (m.type === "result" && pending.has(m.id)) {
        const callback = pending.get(m.id);
        pending.delete(m.id);
        callback(m);
      }
    });
  });
}

async function until(get, match, attempts = 20) {
  for (let i = 0; i < attempts; i++) {
    let value;
    try { value = await get(); } catch { value = undefined; }
    if (value !== undefined && match(value)) return value;
    await pause(3000);
  }
  throw new Error("state did not converge");
}

try {
  verifyRevision();
  phase = "stock HAOS test-owner onboarding";
  const steps = await json("/api/onboarding");
  assert(steps.some((step) => step.step === "user" && step.done === false), "not a fresh guest");
  const client_id = base + "/";
  const username = "preview_ci";
  const password = randomBytes(24).toString("hex");
  const owner = await json("/api/onboarding/users", { data: {
    name: "Preview CI", username, password, language: "en", client_id,
  } });
  assert(typeof owner.auth_code === "string", "missing auth code");
  const tokenResponse = await json("/auth/token", {fields:{grant_type:"authorization_code",code:owner.auth_code,client_id}});
  const token = tokenResponse.access_token;
  assert(typeof token === "string", "missing access token");
  await json("/api/onboarding/core_config", {token, data:{}});
  for (const step of ["analytics", "integration"]) {
    if (!steps.some((s) => s.step === step && !s.done)) continue;
    await json("/api/onboarding/" + step, {
      token, data: step === "integration" ? {client_id,redirect_uri:base + "/"} : {},
    });
  }
  console.log("PASS: synthetic owner completed onboarding in a fresh guest.");
  const call = await connect(token);
  const supervisor = async (endpoint, method = "get", data, wait = 30000) => {
    const response = await call({type:"supervisor/api",endpoint,method, ...data && {data}, timeout:null}, wait);
    assert(response?.result !== "error", "Supervisor returned error");
    return response?.data ?? response;
  };
  phase = "create unrelated synthetic automation before app install";
  const automationId = "preview_ci_unrelated";
  await json("/api/config/automation/config/" + automationId, {token, data:{
    alias: "Preview CI Unrelated",
    triggers: [{trigger:"event",event_type:"preview_ci_baseline_input"}],
    actions: [{event:"preview_ci_baseline_result"}],
  }});
  const statePath = "/api/states/automation." + automationId;
  const automation = () => json(statePath, {token});
  const trigger = () => call({type:"call_service",domain:"automation",service:"trigger",target:{entity_id:"automation."+automationId}});
  await until(automation, (a) => a?.state === "on", 12);
  await trigger();
  const before = await until(automation, (a) => Boolean(a?.attributes?.last_triggered), 8);

  phase = "add exact preview repository and discover app";
  await supervisor("/store/repositories", "post", {repository: source + "#" + branch}, 90000);
  const store = await until(() => supervisor("/store"), (s) => s?.addons?.some((a) => a.name === "Agentic Smart Home"));
  const slug = store.addons.find((a) => a.name === "Agentic Smart Home").slug;
  assert(/^[0-9a-f]{8}_agentic_smart_home$/.test(slug), "unexpected store app slug");
  verifyRevision();
  phase = "install and start the preview from the Supervisor store";
  await supervisor("/addons/" + slug + "/install", "post", undefined, 240000);
  await supervisor("/addons/" + slug + "/start", "post", undefined, 90000);
  await until(() => supervisor("/addons/" + slug + "/info"), (row) => row?.state === "started");
  console.log("PASS: Supervisor installed and started the public preview branch.");
  phase = "check native ingress without enabling a sidebar shortcut";
  const info = await until(() => call({type:"supervisor/ingress/info",slug}), (row) => typeof row?.ingress_url === "string");
  const ingressPath = info.ingress_url.replace(/\/?$/, "/");
  assert(ingressPath.startsWith("/api/hassio_ingress/"), "unexpected ingress path");
  const session = await call({type:"supervisor/ingress/session",slug});
  assert(/^[A-Za-z0-9_.~-]+$/.test(session?.session ?? ""), "unexpected ingress session format");
  const cookie = "ingress_session=" + session.session;
  const checkPage = async () => {
    const response = await request(ingressPath, {cookie});
    return response.status === 200 && (await response.text()).includes("No devices or AI providers are connected");
  };
  await until(checkPage, Boolean);
  const noAuth = await request(ingressPath);
  assert(noAuth.status === 401 || noAuth.status === 403, "signed-out ingress did not deny access");
  console.log("PASS: native ingress served status to admin session and denied a signed-out request.");
  phase = "launch Chromium";
  const {chromium} = await import(pathToFileURL(process.env.HAOS_PLAYWRIGHT).href);
  browser = await chromium.launch({headless:true});
  async function login(user, pass, viewport) {
    const role = user === username ? "administrator" : "standard";
    phase = role + " browser: open stock Home Assistant";
    const context = await browser.newContext({viewport, locale:"en-US"});
    const page = await context.newPage();
    page.setDefaultTimeout(18000);
    await page.goto(base + "/", {waitUntil:"domcontentloaded"});

    phase = role + " browser: locate username and password fields";
    const authFlow = page.locator("ha-auth-flow");
    const userControl = authFlow.locator('input[autocomplete="username"],input[name="username"]').first();
    const passwordControl = authFlow.locator('input[autocomplete="current-password"],input[type="password"]').first();
    await userControl.waitFor({state:"visible"});
    await passwordControl.waitFor({state:"visible"});
    await userControl.fill(user);
    await passwordControl.fill(pass);

    phase = role + " browser: submit Home Assistant login";
    const submit = authFlow.locator("form .action ha-button").first();
    await submit.click();

    phase = role + " browser: wait for the authenticated shell";
    await page.locator("ha-sidebar").waitFor({state:"attached",timeout:30000});
    await page.waitForFunction(() => Boolean(document.querySelector("home-assistant")?.hass?.user));
    return page;
  }
  const label = "Agentic Smart Home";
  const adminPage = await login(username, password, {width:1280,height:800});
  const appInfo = base + "/config/app/" + slug + "/info";
  const item = (page) => page.locator("ha-sidebar").locator("ha-list-item-button").filter({hasText:label});
  const rawFrame = (page) => page.frameLocator('iframe[src*="/api/hassio_ingress/"]');
  const assertFrame = (page) => rawFrame(page).getByRole("heading", {name:label,exact:true}).waitFor({state:"visible"});

  phase = "administrator browser: open installed App info page";
  await adminPage.goto(appInfo, {waitUntil:"domcontentloaded"});
  const openWeb = adminPage.getByText("Open Web UI", {exact:true});
  await openWeb.waitFor({state:"visible",timeout:30000});
  phase = "administrator browser: click Open Web UI";
  await openWeb.click();
  await assertFrame(adminPage);
  console.log("PASS: Open Web UI showed the read-only page without enabling a sidebar shortcut.");

  phase = "administrator browser: enable Show in sidebar using App page";
  await adminPage.goto(appInfo, {waitUntil:"domcontentloaded"});
  const toggle = adminPage.locator("ha-list-item-switch").filter({hasText:"Show in sidebar"});
  await toggle.getByText("Show in sidebar", {exact:true}).click();
  await until(() => supervisor("/addons/" + slug + "/info"), (app) => app?.ingress_panel === true, 8);
  // Reload so this verifies the actual persisted sidebar, not only a live panel notification.
  await adminPage.reload({waitUntil:"domcontentloaded"});
  phase = "administrator browser: click persisted sidebar entry";
  await item(adminPage).click();
  phase = "administrator browser: wait for real sidebar ingress iframe";
  await assertFrame(adminPage);
  phase = "administrator browser: verify 390px content layout";
  await adminPage.setViewportSize({width:390,height:844});
  const narrow = rawFrame(adminPage);
  await narrow.getByRole("heading", {name: label, exact:true}).waitFor({state:"visible"});
  const noOverflow = await narrow.locator("html").evaluate((el) => el.scrollWidth <= el.clientWidth + 2);
  assert(noOverflow, "narrow page overflows horizontally");
  console.log("PASS: the actual desktop sidebar opened the page and the narrow frame fits without horizontal scroll.");

  phase = "verify standard-account sidebar and actual ingress separately";
  const standardName = "preview_standard";
  const standardSecret = randomBytes(24).toString("hex");
  const standard = await call({type:"config/auth/create",name:"Preview Standard",group_ids:["system-users"]});
  assert(standard?.user?.id, "standard user creation failed");
  await call({type:"config/auth_provider/homeassistant/create",user_id:standard.user.id,username:standardName,password:standardSecret});
  const standardPage = await login(standardName, standardSecret, {width:1280,height:800});
  phase = "standard browser: verify sidebar visibility and ingress authorization";
  const visibility = await standardPage.evaluate(() => document.querySelector("home-assistant")?.hass?.user?.is_admin);
  assert(visibility === false, "fixture account is not a standard user");
  assert(await item(standardPage).count() === 0, "standard account sees the admin sidebar item");
  const roleResult = await standardPage.evaluate(async (slug) => {
    const hass = document.querySelector("home-assistant")?.hass;
    if (!hass) return "unavailable";
    try {
      const value = await hass.callWS({type:"supervisor/ingress/session",slug});
      return value?.session ? "allowed" : "unexpected";
    } catch (error) {
      return /unauthorized|forbidden|permission/i.test(String(error?.code ?? "") + " " + String(error?.message ?? "")) ? "denied" : "unexpected";
    }
  }, slug);
  assert(roleResult === "denied", "standard-account ingress result " + roleResult);
  console.log("PASS: standard account did not see the sidebar item and its ingress-session request was denied.");

  phase = "restart and uninstall";
  await supervisor("/addons/" + slug + "/restart", "post", undefined, 90000);
  await until(checkPage, Boolean);
  await supervisor("/addons/" + slug + "/uninstall", "post", {remove_config:true}, 90000);
  await until(() => supervisor("/addons"), (row) => Array.isArray(row?.addons) && !row.addons.some((a) => a.slug === slug));
  phase = "verify unrelated automation still runs after app removal";
  await trigger();
  await until(automation, (a) => a?.state === "on" && a?.attributes?.last_triggered > before.attributes.last_triggered, 8);
  verifyRevision();
  console.log("PASS: unrelated synthetic automation still ran after app removal.");
  console.log("PASS: the status page recovered after restart, and Supervisor removed the app.");
  console.log("Not tested: browser sidebar opening at narrow width (render only), or aarch64.");
} catch (error) {
  const message = String(error?.message ?? "");
  // Errors may embed application data. Print only the narrow forms this fixture generates.
  const safe = /^(HTTP \d{3}|WebSocket [\w ]+|preview head differs from pinned revision|state did not converge|not a fresh guest|missing (auth code|access token)|Supervisor returned error|unexpected (store app slug|ingress path|ingress session format)|signed-out ingress did not deny access|narrow page overflows horizontally|fixture account is not a standard user|standard user creation failed|standard account sees the admin sidebar item|standard-account ingress result (allowed|unexpected|unavailable))$/.test(message) ? message : "see the named phase";
  console.error("FAIL [" + phase + "]: " + (error?.name === "TimeoutError" ? "operation timed out" : safe));
  process.exitCode = 1;
} finally {
  ws?.close();
  await browser?.close();
}
