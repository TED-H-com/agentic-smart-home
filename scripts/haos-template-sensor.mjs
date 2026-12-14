// This fixture touches only the throwaway GitHub runner's loopback HAOS guest.
import { execFileSync } from "node:child_process";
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
  assert(process.env.GITHUB_ACTIONS === "true" &&
    process.env.GITHUB_REPOSITORY === "TED-H-com/agentic-smart-home" &&
    process.env.GITHUB_REF === "refs/heads/ci-haos-native-labels", "not the isolated Template runner");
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
  async function login(user, pass, viewport, role, locale = "en-US", tracker = null) {
    phase = role + " browser: open stock Home Assistant";
    const context = await browser.newContext({viewport, locale, serviceWorkers:"block"});
    if (tracker) {
      await context.route("**/*", async (route) => {
        if (new URL(route.request().url()).origin !== base) {
          // Track attempted requests rather than treating an abort as no attempt.
          tracker[tracker.phase] += 1;
          await route.abort();
        } else {
          await route.continue();
        }
      });
    }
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


  phase = "create one stock Template helper with a constant synthetic value";
  const named = "CI Native Hallway Temperature";
  const helper = "sensor.ci_native_hallway_temperature";
  const sibling = "sensor.ci_native_office_temperature";
  const hallway = "CI Label Hallway";
  const office = "CI Label Office";
  const shortName = "Temperature";
  const noIdentity = "sensor.ci_unregistered_temperature";
  const rejected = "CI Unregistered Temperature";
  async function createHelper(entityId, name, areaName, sample) {
    const menu = await json(flowPath,{token,data:{handler:"template"}});
    assert(menu.type === "menu" && menu.menu_options.includes("sensor"), "missing Template sensor menu");
    const helperPath = flowPath + "/" + menu.flow_id;
    const form = await json(helperPath,{token,data:{next_step_id:"sensor"}});
    assert(form.type === "form" && form.step_id === "sensor", "missing Template sensor form");
    const created = await json(helperPath,{token,data:{
      name,state:"{{ " + sample + " }}",device_class:"temperature",unit_of_measurement:"°C",
    }});
    assert(created.type === "create_entry", "could not create native helper");
    const real = await until(() => json("/api/states/" + entityId,{token}),
      state => state?.attributes?.friendly_name === name && state?.attributes?.device_class === "temperature");
    assert(real.state === sample && real.attributes.unit_of_measurement === "°C", "wrong native sensor value");
    const area = await call({type:"config/area_registry/create",name:areaName});
    assert(typeof area.area_id === "string", "native area not created");
    await call({type:"config/entity_registry/update",entity_id:entityId,area_id:area.area_id,name:shortName});
    const registered = await call({type:"config/entity_registry/get",entity_id:entityId});
    assert(registered.platform === "template" && registered.config_entry_id === created.result.entry_id &&
      registered.area_id === area.area_id && registered.name === shortName, "wrong helper identity or area label");
    return registered;
  }
  const chosen = await createHelper(helper,named,hallway,"23.5");
  const other = await createHelper(sibling,"CI Native Office Temperature",office,"19.5");
  assert(chosen.id !== other.id,"two helper identities are not distinct");
  phase = "verify an unregistered state remains excluded";
  await json("/api/states/" + noIdentity,{token,data:{state:"26",attributes:{
    friendly_name:rejected,device_class:"temperature",unit_of_measurement:"°C",
  }}});
  const control = await json("/api/states/" + noIdentity,{token});
  assert(control.attributes.friendly_name === rejected, "missing visible control");
  let absent = false;
  try {
    await call({type:"config/entity_registry/get",entity_id:noIdentity});
  } catch (error) {
    absent = error.message === "WebSocket command rejected not_found";
  }
  assert(absent, "control unexpectedly has registry identity");

  function counts() {
    const raw = execFileSync("python3",["scripts/stage-haos-consent-fixture.py","--counts"],
      {encoding:"utf8",timeout:25000,stdio:["ignore","pipe","ignore"]}).trim();
    const m = /^([a-f0-9]{32}) (\d+) (\d+) (\d+) (\d+) (\d+)$/.exec(raw);
    assert(m, "missing source counter");
    return {boot:m[1],loaded:+m[2],selected:+m[3],canary:+m[4],replacement:+m[5],native:+m[6]};
  }
  const boot = counts().boot;
  function scoped(loaded,native) {
    const c = counts();
    assert(c.boot === boot && c.loaded === loaded && c.native === native &&
      c.selected === 0 && c.canary === 0 && c.replacement === 0,"unexpected source lookup");
  }
  scoped(0,0);
  phase = "check native selector allows only registered test choices";
  const eligibility = await json(flowPath,{token,data:{handler}});
  const allowed = eligibility.data_schema?.find(field=>field.name==="entity")?.selector?.entity?.include_entities;
  assert(Array.isArray(allowed) && allowed.includes(helper) && allowed.includes(sibling) && !allowed.includes(noIdentity),
    "candidate registry filter missing");
  assert((await request(flowPath + "/" + eligibility.flow_id,{token,method:"DELETE"})).ok,
    "eligibility dialog did not close");
  scoped(0,0);
  const page = await login(username,password,{width:390,height:844},"template-owner");
  phase = "choose stock helper by name in native picker";
  await page.goto(base + "/config/integrations/dashboard/add?domain=" + handler,{waitUntil:"domcontentloaded"});
  await page.locator("dialog-box [slot=primaryAction]").first().click();
  const box = page.locator("dialog-data-entry-flow");
  const picker = box.locator("ha-entity-picker");
  await picker.locator("ha-picker-field").or(picker.getByRole("combobox")).first().click();
  const combo = picker.locator("ha-picker-combo-box");
  const rows = combo.locator("ha-combo-box-item");
  const option = rows.filter({hasText:hallway});
  const alternative = rows.filter({hasText:office});
  for (const row of [option,alternative]) {
    await row.waitFor({state:"visible"});
    assert(await row.getByText(shortName,{exact:true}).count() === 1,"picker did not preserve the short name");
  }
  assert(await page.evaluate(id => Boolean(document.querySelector("home-assistant")?.hass?.states?.[id]),noIdentity),
    "frontend did not receive unregistered control");
  assert(await combo.getByText(rejected,{exact:true}).count() === 0,"unregistered control was offered");
  scoped(0,0);
  await option.click();
  await picker.getByText(shortName,{exact:true}).first().waitFor({state:"visible"});
  await box.locator("[slot=primaryAction]").first().click();
  const saved = await until(async ()=> (await json("/api/config/config_entries/entry",{token})).find(e=>e.domain===handler),
    e=>e?.state==="loaded");
  scoped(1,0);
  phase = "confirm one read from stock helper";
  await page.goto(base + "/config/integrations/integration/" + handler,{waitUntil:"domcontentloaded"});
  const configure = page.locator("ha-config-entry-row").getByRole("button",{name:"Configure",exact:true});
  const prompt = box.getByText("Confirm to read " + hallway + " / " + shortName + " once.",{exact:true});
  await configure.click();
  await prompt.waitFor({state:"visible"});
  assert(await box.getByText("Confirm to read " + office + " / " + shortName + " once.",{exact:true}).count() === 0,
    "selected confirmation shows the other room");
  scoped(1,0);
  await box.getByRole("button",{name:"Close",exact:true}).first().click();
  await box.waitFor({state:"hidden"});
  scoped(1,0);
  await configure.click();
  await prompt.waitFor({state:"visible"});
  await box.getByText("Read once",{exact:true}).click();
  await box.getByText("Value in Home Assistant: 23.5 °C.",{exact:true}).waitFor({state:"visible"});
  scoped(1,1);
  console.log("PASS: both short names were distinguished by native picker area; visible unregistered state excluded.");
  console.log("PASS: narrow confirmation retained the selected area; zero reads before confirmation, one Hallway lookup, zero Office or other fixture lookups.");
  phase = "invalidate an already-open confirmation after an area rename";
  const close = box.getByRole("button",{name:"Close",exact:true}).first();
  const read = box.getByText("Read once",{exact:true});
  await close.click();
  await box.waitFor({state:"hidden"});
  await configure.click();
  await prompt.waitFor({state:"visible"});
  scoped(1,1);
  const renamed = "CI Label Corridor";
  await call({type:"config/area_registry/update",area_id:chosen.area_id,name:renamed});
  const unchanged = await call({type:"config/entity_registry/get",entity_id:helper});
  assert(unchanged.id === chosen.id && unchanged.area_id === chosen.area_id,"rename affected registry identity");
  scoped(1,1);
  await read.click();
  await box.getByText("The selection changed. Open the read prompt again.",{exact:true}).waitFor({state:"visible"});
  scoped(1,1);

  phase = "reopen native confirmation with the current area";
  await close.click();
  await box.waitFor({state:"hidden"});
  await configure.click();
  await box.getByText("Confirm to read " + renamed + " / " + shortName + " once.",{exact:true}).waitFor({state:"visible"});
  scoped(1,1);
  await read.click();
  await box.getByText("Value in Home Assistant: 23.5 °C.",{exact:true}).waitFor({state:"visible"});
  scoped(1,2);
  const same = (await json("/api/config/config_entries/entry",{token})).find(e=>e.domain===handler);
  assert(same?.entry_id === saved.entry_id,"area rename replaced the saved selection");
  console.log("PASS: area rename rejected the old visible prompt without reading; fresh confirmation used the new area label and read the same selected source once.");
  console.log("Not tested: physical devices, arbitrary template logic, broader compatibility, or distribution.");
} catch (error) {
  const msg = String(error?.message ?? "");
  console.error("FAIL [" + phase + "]: " + (/^(HTTP \d{3}|[a-z -]{6,65})$/.test(msg) ? msg : "operation failed"));
  process.exitCode = 1;
} finally {
  ws?.close();
  await browser?.close();
}
