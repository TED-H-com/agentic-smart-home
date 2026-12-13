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

  async function account(label, group, send = call) {
    phase = "create synthetic role " + label;
    const name = "consent_ci_" + label;
    const secret = randomBytes(24).toString("hex");
    const result = await send({type:"config/auth/create",name,group_ids:[group]});
    assert(result?.user?.id, "account creation failed");
    await send({type:"config/auth_provider/homeassistant/create",user_id:result.user.id,username:name,password:secret});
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
  phase = "prepare one synthetic consent for the read display test";
  const reopened = await api(adminPage,"POST",flowPath,{handler});
  assert(reopened.ok && reopened.data.type === "form", "could not start read fixture consent");
  const saved = await api(adminPage,"POST",flowPath + "/" + reopened.data.flow_id,
    {entity:"sensor.fixture_temperature"});
  assert(saved.ok && saved.data.type === "create_entry", "could not save read fixture consent");
  const savedId = saved.data.result.entry_id;
  assert(/^[A-Za-z0-9_-]{10,40}$/.test(savedId), "invalid fixture entry identity");

  async function fixtureEntries() {
    const info = await json("/api/config/config_entries/entry",{token});
    assert(Array.isArray(info), "unexpected entry listing");
    return info.filter((entry)=>entry.domain === handler);
  }
  function counts() {
    const output = execFileSync("python3",["scripts/stage-haos-consent-fixture.py","--counts"],
      {encoding:"utf8",timeout:25000,stdio:["ignore","pipe","ignore"]}).trim();
    const match = /^([a-f0-9]{32}) (\d+) (\d+) (\d+) (\d+)$/.exec(output);
    assert(match, "fixture metric result missing");
    return {boot:match[1],loaded:Number(match[2]),selected:Number(match[3]),canary:Number(match[4]),replacement:Number(match[5])};
  }

  phase = "assert zero adapter source calls before opening the read form";
  const baseline = counts();
  assert(baseline.loaded >= 1 && baseline.selected === 0 && baseline.canary === 0,
    "invalid configured probe baseline");
  const fresh = await login(username,password,{width:1440,height:900},"read-owner");
  phase = "standard user cannot open the native Options flow";
  const freshStandard = await account("read_standard", "system-users");
  assert(denied(await api(freshStandard,"POST","/api/config/config_entries/options/flow",{handler:savedId})),
    "standard user could open read options");

  phase = "open the native Options form without reading";
  await fresh.goto(base + "/config/integrations/integration/" + handler,{waitUntil:"domcontentloaded"});
  const configure = fresh.locator("ha-config-entry-row").getByRole("button",{name:"Configure",exact:true});
  const readerDialog = fresh.locator("dialog-data-entry-flow");
  const read = readerDialog.getByText("Read once",{exact:true});
  const close = readerDialog.getByRole("button",{name:"Close",exact:true}).first();
  const promptText = "Confirm to read Hallway test thermometer once.";
  await configure.click();
  await readerDialog.getByText(promptText,{exact:true}).waitFor({state:"visible"});
  assert(counts().selected === 0 && counts().canary === 0,"opening Options caused a lookup");
  await close.click();
  await readerDialog.waitFor({state:"hidden"});
  assert(counts().selected === 0 && counts().canary === 0,"cancelling Options caused a lookup");

  phase = "read once using the actual named native button";
  await configure.click();
  await read.click();
  await readerDialog.getByText("Value in Home Assistant: 23 °C.",{exact:true}).waitFor({state:"visible"});
  const afterRead = counts();
  assert(afterRead.boot === baseline.boot && afterRead.selected === 1 && afterRead.canary === 0,
    "browser confirmation did not produce exactly one selected lookup");
  await close.click();
  await readerDialog.waitFor({state:"hidden"});
  console.log("PASS: loaded consent was idle; opening/cancelling was idle; the native Read once button looked up only the selected source.");

  phase = "show no-value copy instead of the unavailable sentinel";
  await json("/api/states/sensor.fixture_temperature",{token,data:{
    state:"unavailable",attributes:{friendly_name:"Hallway test thermometer",device_class:"temperature",unit_of_measurement:"°C"},
  }});
  const waiting = await json("/api/states/sensor.fixture_temperature",{token});
  assert(waiting.state === "unavailable" && waiting.attributes.device_class === "temperature" &&
    waiting.attributes.unit_of_measurement === "°C","unavailable baseline lost its temperature metadata");
  await configure.click();
  await read.click();
  await readerDialog.getByText("No value is available. Try again later.",{exact:true}).waitFor({state:"visible"});
  const afterUnavailable = counts();
  assert(afterUnavailable.boot === baseline.boot && afterUnavailable.selected === 2 &&
    afterUnavailable.canary === 0, "no-value read widened or retried the lookup");
  await close.click();
  const afterEntry = await fixtureEntries();
  assert(afterEntry.length === 1 && afterEntry[0].entry_id === savedId,"no-value result changed the grant");
  console.log("PASS: no-value copy displayed; there was no automatic retry, new grant, or canary lookup.");
  phase = "unavailable while starting, before any metadata";
  await readerDialog.waitFor({state:"hidden"});
  await json("/api/states/sensor.fixture_temperature",{token,data:{
    state:"unavailable",attributes:{friendly_name:"Hallway test thermometer"},
  }});
  const restoredPlaceholder = await json("/api/states/sensor.fixture_temperature",{token});
  assert(restoredPlaceholder.state === "unavailable" &&
    !restoredPlaceholder.attributes.device_class && !restoredPlaceholder.attributes.unit_of_measurement,
    "startup-style placeholder gained metadata");
  await configure.click();
  await read.click();
  await readerDialog.getByText("No value is available. Try again later.",{exact:true}).waitFor({state:"visible"});
  const afterPlaceholder = counts();
  assert(afterPlaceholder.selected === 3 && afterPlaceholder.canary === 0,
    "metadata-free unavailable state retried or widened the lookup");
  await close.click();
  await readerDialog.waitFor({state:"hidden"});
  console.log("PASS: a startup-style unavailable placeholder without class or unit still says try later.");

  phase = "prepare literal Traditional Chinese read with harmless punctuation";
  const name = "Hallway [north] *test* thermometer";
  const sample = "74.125";
  await call({type:"config/entity_registry/update",entity_id:"sensor.fixture_temperature",name});
  await json("/api/states/sensor.fixture_temperature",{token,data:{
    state:sample,attributes:{friendly_name:name,device_class:"temperature",unit_of_measurement:"°F"},
  }});
  const tracker = {phase:"setup",setup:0,idle:0,dialog:0};
  const narrow = await login(username,password,{width:390,height:844},"literal-owner","zh-TW",tracker);
  await narrow.waitForFunction(() =>
    document.querySelector("home-assistant")?.hass?.locale?.language === "zh-Hant");
  await narrow.goto(base + "/config/integrations/integration/" + handler,{waitUntil:"domcontentloaded"});
  const optionsButton = narrow.locator("ha-config-entry-row ha-icon-button").filter({
    has:narrow.locator("ha-svg-icon"),
  }).first();
  // The loaded fixture entry has one Configure cog before the entry menu.
  await optionsButton.waitFor({state:"visible"});
  tracker.phase = "idle";
  await pause(450);
  tracker.phase = "dialog";
  phase = "render the named narrow Traditional Chinese consent";
  await optionsButton.click();
  const dialog = narrow.locator("dialog-data-entry-flow");
  const prompt = dialog.getByText("確認後，只讀取「" + name + "」一次。",{exact:true});
  await prompt.waitFor({state:"visible"});
  const fields = dialog.locator("ha-markdown");
  await fields.first().waitFor({state:"visible"});
  assert(await fields.locator("a,img,video,audio,iframe,object,embed,em,strong").count() === 0,
    "confirmation did not render as literal text");
  const act = dialog.getByText("讀取一次",{exact:true});
  phase = "read and display literal text in the narrow result";
  await act.click();
  await dialog.getByText("Home Assistant 中的數值：" + sample + " °F。",{exact:true}).waitFor({state:"visible"});
  assert(await fields.locator("a,img,video,audio,iframe,object,embed,em,strong").count() === 0,
    "result did not render as literal text");
  await pause(450);
  console.log("Browser off-origin attempts: setup",tracker.setup,"idle",tracker.idle,"dialog",tracker.dialog);
  assert(tracker.dialog === 0, "read dialog attempted an off-origin request");
  const afterLiteral = counts();
  assert(afterLiteral.boot === baseline.boot && afterLiteral.selected === 4 && afterLiteral.canary === 0,
    "Traditional Chinese gesture did not produce exactly one selected lookup");
  console.log("PASS: 390px Traditional Chinese named confirmation and reported Fahrenheit value rendered literally with zero observed dialog off-origin attempts.");
  phase = "unsupported present unit offers a different next action";
  await dialog.getByRole("button",{name:"關閉",exact:true}).first().click();
  await dialog.waitFor({state:"hidden"});
  await json("/api/states/sensor.fixture_temperature",{token,data:{
    state:"23",attributes:{friendly_name:name,device_class:"temperature",unit_of_measurement:"unknown"},
  }});
  await optionsButton.click();
  await act.click();
  await dialog.getByText("不支援這個讀值，請用「重新設定」改選溫度感測器。",{exact:true}).waitFor({state:"visible"});
  await pause(450);
  assert(tracker.dialog === 0, "unsupported dialog attempted an off-origin request");
  const invalid = counts();
  assert(invalid.selected === 5 && invalid.canary === 0,
    "unsupported result retried or widened the lookup");
  const final = await fixtureEntries();
  assert(final.length === 1 && final[0].entry_id === savedId,
    "unsupported result changed the grant");
  console.log("PASS: present unsupported unit showed choose another sensor with one selected lookup and unchanged consent.");
  phase = "English unsupported result names the tested menu";
  await readerDialog.waitFor({state:"hidden"});
  await json("/api/states/sensor.fixture_temperature",{token,data:{
    state:"23",attributes:{friendly_name:"Hallway test thermometer",device_class:"temperature",unit_of_measurement:"unknown"},
  }});
  await configure.click();
  await read.click();
  await readerDialog.getByText("This reading isn’t supported. Use Reconfigure to choose another temperature sensor.",{exact:true}).waitFor({state:"visible"});
  await close.click();
  await readerDialog.waitFor({state:"hidden"});
  console.log("PASS: both recovery hints name the observed native menu in their own language.");

  phase = "prepare two readable named synthetic sensors for native replacement";
  await json("/api/states/sensor.fixture_temperature",{token,data:{
    state:"23",attributes:{friendly_name:name,device_class:"temperature",unit_of_measurement:"°C"},
  }});
  const optionsPath = "/api/config/config_entries/options/flow";
  const casesReplacement = [
    {width:1440, height:900, locale:"en-US",lang:"en",
      title:"Choose another test sensor",label:"Office test thermometer",
      button:"Read once",prompt:"Confirm to read Office test thermometer once.",
      result:"Value in Home Assistant: 67.25 °F.",metric:"replacement"},
    {width:390, height:844, locale:"zh-TW",lang:"zh-Hant",
      title:"改選測試感測器",label:name,button:"讀取一次",
      prompt:"確認後，只讀取「" + name + "」一次。",
      result:"Home Assistant 中的數值：23 °C。",metric:"selected"},
  ];
  for (const spec of casesReplacement) {
    const page = await login(username,password,{width:spec.width,height:spec.height},"replace-" + spec.lang,spec.locale);
    await page.waitForFunction(lang => document.querySelector("home-assistant")?.hass?.locale?.language === lang,spec.lang);
    const beforeChange = counts();
    phase = spec.lang + " open old Read once prompt without confirming";
    const old = await api(page,"POST",optionsPath,{handler:savedId});
    assert(old.ok && old.data.type === "form", "old read prompt failed to open");
    phase = spec.lang + " open the native Reconfigure entry menu";
    await page.goto(base + "/config/integrations/integration/" + handler,{waitUntil:"domcontentloaded"});
    const row = page.locator("ha-config-entry-row");
    const menu = row.locator("ha-dropdown ha-icon-button").first();
    await menu.click();
    const item = row.locator('ha-dropdown-item[value="reconfigure"]');
    await item.waitFor({state:"visible"});
    const menuLabel = (await item.innerText()).trim();
    assert(menuLabel.length > 0 && menuLabel.length < 32, "native menu label missing");
    await item.click();
    const box = page.locator("dialog-data-entry-flow");
    await box.getByText(spec.title,{exact:true}).waitFor({state:"visible"});
    const picker = box.locator("ha-entity-picker");
    await picker.locator("ha-picker-field").or(picker.getByRole("combobox")).first().click();
    await picker.locator("ha-picker-combo-box").getByText(spec.label,{exact:true}).first().click();
    phase = spec.lang + " save the replacement and observe a newly loaded probe";
    await box.locator("[slot=primaryAction]").first().click();
    const loaded = await until(async()=>counts(),
      m=>m.boot===beforeChange.boot && m.loaded===beforeChange.loaded+1,8);
    assert(loaded.selected===beforeChange.selected && loaded.replacement===beforeChange.replacement &&
      loaded.canary===beforeChange.canary, "replacement read a source");
    const currentEntries = await fixtureEntries();
    assert(currentEntries.length===1 && currentEntries[0].entry_id===savedId &&
      currentEntries[0].state==="loaded","replacement altered entry identity or failed to load");
    const oldResult = await api(page,"POST",optionsPath + "/" + old.data.flow_id,{});
    assert((oldResult.ok && oldResult.data.reason==="new_confirmation") ||
      (!oldResult.ok && oldResult.status===404), "old read prompt survived replacement");
    const idle = counts();
    assert(idle.selected===beforeChange.selected && idle.replacement===beforeChange.replacement &&
      idle.canary===beforeChange.canary, "old prompt read across replacement");

    phase = spec.lang + " confirm one read of the newly selected sensor";
    await page.goto(base + "/config/integrations/integration/" + handler,{waitUntil:"domcontentloaded"});
    await row.locator("ha-icon-button").first().click();
    await box.getByText(spec.prompt,{exact:true}).waitFor({state:"visible"});
    await box.getByText(spec.button,{exact:true}).click();
    await box.getByText(spec.result,{exact:true}).waitFor({state:"visible"});
    const finalRead = counts();
    assert(finalRead.canary===idle.canary &&
      finalRead.selected===idle.selected+(spec.metric==="selected"?1:0) &&
      finalRead.replacement===idle.replacement+(spec.metric==="replacement"?1:0),
      "replacement read did not stay within one selected source");
    console.log("PASS: native reconfigure menu", spec.lang, spec.width, JSON.stringify(menuLabel),
      "kept the same entry, rejected the old prompt, and read the replacement exactly once.");
    await page.context().close();
  }
  console.log("Not tested: Marketplace installation, real values, other browsers or providers.");

} catch (error) {
  const msg = String(error?.message ?? "");
  console.error("FAIL [" + phase + "]: " + (/^(HTTP \d{3}|[a-z -]{6,60})$/.test(msg) ? msg : "operation failed"));
  process.exitCode = 1;
} finally {
  ws?.close();
  await browser?.close();
}
