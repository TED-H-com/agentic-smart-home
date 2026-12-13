// This fixture touches only the throwaway GitHub runner's loopback HAOS guest.
import { randomBytes } from "node:crypto";
import { pathToFileURL } from "node:url";

const base = "http://127.0.0.1:18123";
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let phase = "preview revision check";
let ws;
let browser;

function assert(ok, code) {
  if (!ok) throw new Error(code);
}
async function request(path, { token, data, fields, method } = {}) {
  assert(path.startsWith("/") && !path.startsWith("//"), "refusing non-loopback path");
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  let body;
  if (fields) body = new URLSearchParams(fields);
  if (data) { body = JSON.stringify(data); headers["Content-Type"] = "application/json"; }
  return fetch(base + path, { headers, body, method: method ?? (body !== undefined ? "POST" : "GET"),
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

  phase = "check pinned Core and registered synthetic source labels";
  const config = await json("/api/config", {token});
  assert(config.version === "2026.12.2", "wrong Core version");
  const temp = await until(() => json("/api/states/sensor.fixture_temperature", {token}),
    (state) => state?.attributes?.friendly_name === "Hallway test thermometer");
  assert(temp.state === "23", "wrong synthetic value");
  const canary = await json("/api/states/sensor.fixture_canary", {token});
  assert(canary.attributes.friendly_name === "Spare test sensor", "wrong canary label");
  const handler = "agentic_read_fixture";
  const flowPath = "/api/config/config_entries/flow";

  phase = "launch Chromium";
  const {chromium} = await import(pathToFileURL(process.env.HAOS_PLAYWRIGHT).href);
  browser = await chromium.launch({headless:true});
  async function login(user, pass, viewport, role, locale = "en-US") {
    phase = role + " browser: open stock Home Assistant";
    const context = await browser.newContext({viewport, locale});
    await context.addInitScript((locale) => {
      localStorage.setItem("selectedLanguage", JSON.stringify(locale));
    }, locale);;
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

  async function account(label, group) {
    phase = "create synthetic role " + label;
    const name = "consent_ci_" + label;
    const secret = randomBytes(24).toString("hex");
    const result = await call({type:"config/auth/create",name,group_ids:[group]});
    assert(result?.user?.id, "account creation failed");
    await call({type:"config/auth_provider/homeassistant/create",user_id:result.user.id,username:name,password:secret});
    return login(name, secret, {width:1440,height:900}, label);
  }

  const adminPage = await account("delegated_admin", "system-admin");
  const standardPage = await account("standard", "system-users");
  phase = "verify test accounts have distinct Home Assistant roles";
  const role = (page) => page.evaluate(() => {
    const user = document.querySelector("home-assistant")?.hass?.user;
    return {admin:user?.is_admin, owner:user?.is_owner};
  });
  const a = await role(adminPage);
  const s = await role(standardPage);
  assert(a.admin === true && a.owner === false && s.admin === false, "wrong account roles");

  function api(page, method, path, data) {
    return page.evaluate(async ({method,path,data}) => {
      const hass = document.querySelector("home-assistant").hass;
      const response = await hass.callApiRaw(method, path.slice(5), data);
      const json = response.headers.get("content-type")?.includes("application/json");
      return {ok:response.ok, status:response.status, data:response.ok && json ? await response.json() : null};
    }, {method,path,data});
  }
  const denied = (result) => !result.ok && [401,403].includes(result.status);
  phase = "verify both signed-in sessions against the basic API";
  for (const page of [adminPage, standardPage]) {
    assert((await api(page,"GET","/api/")).ok, "authenticated API control failed");
  }
  phase = "standard account denied starting native consent";
  const deniedSetup = await api(standardPage,"POST",flowPath,{handler});
  console.log("Standard setup HTTP status:", deniedSetup.status);
  assert(denied(deniedSetup), "standard setup was not denied");
  phase = "non-owner administrator completes native consent";
  const setup = await api(adminPage,"POST",flowPath,{handler});
  assert(setup.ok && setup.data.type === "form", "native consent form missing");
  const active = await api(adminPage,"POST",flowPath + "/" + setup.data.flow_id,{entity:"sensor.fixture_temperature"});
  assert(active.ok && active.data.type === "create_entry", "admin could not save consent");
  const entryPath = "/api/config/config_entries/entry/" + active.data.result.entry_id;
  phase = "standard account denied removing consent; non-owner admin removes";
  const deniedRemoval = await api(standardPage,"DELETE",entryPath);
  console.log("Standard removal HTTP status:", deniedRemoval.status);
  assert(denied(deniedRemoval), "standard removal was not denied");
  assert((await api(adminPage,"DELETE",entryPath)).ok, "admin could not remove consent");
  const listed = await api(adminPage,"GET","/api/config/config_entries/entry");
  assert(listed.ok && Array.isArray(listed.data) && !listed.data.some((e)=>e.domain === handler), "fixture entry remained");
  console.log("PASS: delegated (non-owner) admin configured and removed consent; standard account was denied both.");
  console.log("PASS: two synthetic sources had recognizable friendly names.");

  const cases = [
    {width:1440, height:900, locale:"en-US", lang:"en",
      consent:"Only the selected sensor’s current value will be read, and no devices will be controlled."},
    {width:390, height:844, locale:"zh-TW", lang:"zh-Hant",
      consent:"只讀取所選感測器的目前數值，不會控制任何裝置。"},
  ];
  for (const {width,height,locale,lang,consent} of cases) {
    const page = await login(username, password, {width,height}, "owner-" + lang, locale);
    phase = lang + " wait for frontend language";
    await page.waitForFunction((lang) =>
      document.querySelector("home-assistant")?.hass?.locale?.language === lang, lang);
    phase = lang + " open the standard add integration route";
    await page.goto(base + "/config/integrations/dashboard/add?domain=" + handler,
      {waitUntil:"domcontentloaded"});
    const confirm = page.locator("dialog-box [slot=primaryAction]").first();
    await confirm.click();
    const flow = page.locator("dialog-data-entry-flow");
    phase = lang + " read the rendered consent copy";
    await flow.getByText(consent,{exact:true}).waitFor({state:"visible"});
    const picker = flow.locator("ha-entity-picker");
    const trigger = picker.locator("ha-picker-field").or(picker.getByRole("combobox")).first();
    phase = lang + " open the rendered entity picker";
    await trigger.click();
    const options = picker.locator("ha-picker-combo-box");
    await options.waitFor({state:"visible"});
    phase = lang + " choose the sensor by its visible friendly name";
    const option = options.getByText("Hallway test thermometer",{exact:true}).first();
    try {
      await option.click();
    } catch (error) {
      console.log("Synthetic picker visible rows:", await options.locator("ha-combo-box-item").count(),
        "known named option:", await option.count());
      throw error;
    }
    phase = lang + " confirm the picker labels and horizontal fit";
    await picker.getByText("Hallway test thermometer",{exact:true}).first().waitFor({state:"visible"});
    assert(await page.locator("html").evaluate((el)=>el.scrollWidth <= el.clientWidth + 2),
      "document overflow");
    assert(await flow.locator("ha-dialog").evaluate((el)=>{
      const box = el.getBoundingClientRect();
      return box.left >= -2 && box.right <= window.innerWidth + 2;
    }), "dialog overflow");
    phase = lang + " submit consent through the actual native dialog";
    await flow.locator("[slot=primaryAction]").first().click();
    const entry = await until(async () => {
      const list = await api(page,"GET","/api/config/config_entries/entry");
      return list.ok ? list.data.find((entry)=>entry.domain === handler) : null;
    }, Boolean, 10);
    assert((await api(page,"DELETE","/api/config/config_entries/entry/" + entry.entry_id)).ok,
      "test cleanup could not remove entry");
    await page.context().close();
    console.log("PASS: native " + lang + " consent rendered and submitted at " + width + " px using the named test sensor.");
  }
  phase = "prepare one synthetic consent for Core-only backup";
  const reopened = await api(adminPage,"POST",flowPath,{handler});
  assert(reopened.ok && reopened.data.type === "form", "could not start backup fixture consent");
  const saved = await api(adminPage,"POST",flowPath + "/" + reopened.data.flow_id,
    {entity:"sensor.fixture_temperature"});
  assert(saved.ok && saved.data.type === "create_entry", "could not save backup fixture consent");
  const savedId = saved.data.result.entry_id;
  assert(/^[A-Za-z0-9_-]{10,40}$/.test(savedId), "invalid fixture entry identity");

  let live = call;
  async function supervisor(endpoint, method = "get", data, ms = 20000) {
    return live({type:"supervisor/api", endpoint, method, ...data && {data}, timeout:null}, ms);
  }
  async function coreReady() {
    await until(() => json("/api/config",{token}),
      (data) => data?.state === "RUNNING" && data?.version === "2026.12.2", 40);
  }
  async function supervisorReady() {
    await until(() => supervisor("/supervisor/info"), (data) => data?.healthy === true, 16);
  }
  function nextClose() {
    const current = ws;
    return new Promise((resolve) => {
      const timer = setTimeout(() => resolve(false), 60000);
      current.addEventListener("close", () => { clearTimeout(timer); resolve(true); }, {once:true});
    });
  }
  async function reconnect(afterClose) {
    assert(await afterClose, "Core did not close its original session");
    await coreReady();
    live = await connect(token);
    await supervisorReady();
  }
  async function restart() {
    const closed = nextClose();
    // Core may end the proxy request during its successful restart. Verify the
    // existing session closes and a fresh authenticated session reaches RUNNING.
    void supervisor("/core/restart","post",{},12000).catch(()=>{});
    await reconnect(closed);
  }
  async function fixtureEntries() {
    const info = await json("/api/config/config_entries/entry",{token});
    assert(Array.isArray(info), "unexpected entry listing");
    return info.filter((entry)=>entry.domain === handler);
  }
  async function awaitJob(jobId) {
    assert(/^[a-f0-9-]{20,40}$/i.test(jobId ?? ""), "invalid Supervisor job id");
    const result = await until(() => supervisor("/jobs/" + jobId), (data) => data?.done === true, 28);
    const errors = (job) => (job.errors?.length ?? 0) +
      (job.child_jobs ?? []).reduce((sum,child)=>sum + errors(child),0);
    assert(errors(result) === 0, "Supervisor job returned errors");
  }

  phase = "verify saved consent survives a normal restart before backup";
  await coreReady();
  await supervisorReady();
  await restart();
  const persisted = await fixtureEntries();
  assert(persisted.length === 1 && persisted[0].entry_id === savedId, "saved consent not durable");
  console.log("PASS: the exact consent entry survived a normal restart before taking the backup.");

  phase = "create and verify a local Core-only backup without the database";
  const backup = await supervisor("/backups/new/partial","post",{
    name:"Synthetic consent rollback",homeassistant:true,addons:[],folders:[],
    homeassistant_exclude_database:true,location:".local",
  },120000);
  assert(/^[a-f0-9]{8}$/i.test(backup?.slug ?? ""), "backup slug missing");
  await awaitJob(backup.job_id);
  const meta = await supervisor("/backups/" + backup.slug + "/info");
  assert(meta.type === "partial" && meta.homeassistant === "2026.12.2" &&
    meta.homeassistant_exclude_database === true &&
    (meta.addons ?? meta.apps)?.length === 0 && meta.folders?.length === 0,
    "backup was not Core settings only");
  console.log("PASS: Supervisor completed and confirmed a local Core-only backup without history or Apps.");

  phase = "remove consent and check an ordinary restart remains empty";
  const cleanup = await request("/api/config/config_entries/entry/" + savedId,{token,method:"DELETE"});
  assert(cleanup.ok, "could not remove saved fixture entry");
  assert((await fixtureEntries()).length === 0, "entry remained after removal");
  await restart();
  assert((await fixtureEntries()).length === 0, "ordinary restart brought back removed consent");
  console.log("PASS: removing consent and restarting normally left zero fixture entries.");

  phase = "restore only Core settings and wait for both services";
  const closed = nextClose();
  const restore = await supervisor("/backups/" + backup.slug + "/restore/partial","post",{
    homeassistant:true,addons:[],folders:[],location:".local",background:true,
  },25000);
  assert(restore?.job_id, "restore job missing");
  await reconnect(closed);
  await awaitJob(restore.job_id);
  const fresh = await login(username,password,{width:1440,height:900},"restored-owner");
  phase = "observe persistence from a fresh authenticated session after restore";
  const entries = await api(fresh,"GET","/api/config/config_entries/entry");
  assert(entries.ok && Array.isArray(entries.data), "could not inspect restored settings");
  const restored = entries.data.filter((entry)=>entry.domain === handler);
  assert(restored.length <= 1 && restored.every((entry)=>entry.entry_id === savedId),
    "unexpected fixture identity after restore");
  console.log("OBSERVED: older Core backup " + (restored.length === 1 ?
    "restored the previously removed consent entry." : "did not restore the previously removed consent entry."));
  console.log("Not tested: lookup on restore, Marketplace installation, automatic reads or providers.");

} catch (error) {
  const msg = String(error?.message ?? "");
  console.error("FAIL [" + phase + "]: " + (/^(HTTP \d{3}|[a-z -]{6,60})$/.test(msg) ? msg : "operation failed"));
  process.exitCode = 1;
} finally {
  ws?.close();
  await browser?.close();
}
