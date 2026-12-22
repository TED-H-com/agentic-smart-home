// This fixture touches only the throwaway GitHub runner's loopback HAOS guest.
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { pathToFileURL } from "node:url";

const base = "http://127.0.0.1:18123";
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let phase = "preview revision check";
let recoveryPhaseStarted;
function recoveryPhase(label) {
  phase = "restart recovery: " + label;
  recoveryPhaseStarted = Date.now();
}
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
    (process.env.HAOS_TEST_VERSION_RESTART === "1"
      ? ["refs/heads/candidate/haos-stock-version-restart", "refs/heads/candidate/haos-stock-keyboard"].includes(process.env.GITHUB_REF)
      : ["refs/heads/candidate/haos-native-temperature",
          "refs/heads/candidate/haos-native-delete-confirmation"].includes(process.env.GITHUB_REF)),
    "not the isolated candidate runner");
  const version = process.env.HAOS_EXPECTED_CORE;
  assert(/^\d{4}\.\d+\.\d+$/.test(version ?? ""), "missing or invalid Core fixture pin");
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
  let call = await connect(token);

  phase = "launch Chromium";
  const {chromium} = await import(pathToFileURL(process.env.HAOS_PLAYWRIGHT).href);
  browser = await chromium.launch({headless:true});
  async function login(user, pass, viewport, role, locale = "en-US", tracker = null, persist = false) {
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

    if (persist) {
      phase = role + " browser: enable Keep me logged in";
      const remember = authFlow.locator("ha-checkbox").filter({hasText:"Keep me logged in"});
      await remember.waitFor({state:"visible"});
      if (!(await remember.evaluate(element=>element.checked))) await remember.click();
      assert(await remember.evaluate(element=>element.checked),"native sign in persistence not selected");
    }
    phase = role + " browser: submit Home Assistant login";
    const submit = authFlow.locator("form .action ha-button").first();
    await submit.click();

    phase = role + " browser: wait for the authenticated shell";
    await page.locator("ha-sidebar").waitFor({state:"attached",timeout:30000});
    await page.waitForFunction(() => Boolean(document.querySelector("home-assistant")?.hass?.user));
    return page;
  }



  phase = "load the separate synthetic source package";
  const candidate = "agentic_smart_home";
  const fixture = "agentic_candidate_lab";
  const flowPath = "/api/config/config_entries/flow";
  const entriesPath = "/api/config/config_entries/entry";
  const optionsPath = "/api/config/config_entries/options/flow";
  const config = await json("/api/config",{token});
  assert(config.version === version,"unexpected Core version");
  const setup = await json(flowPath,{token,data:{handler:fixture}});
  assert(setup.type === "form","lab setup missing");
  assert((await json(flowPath + "/" + setup.flow_id,{token,data:{}})).type === "create_entry","lab setup failed");
  const sources = [
    ["sensor.candidate_hallway","Candidate Hallway","23.5"],
    ["sensor.candidate_office","Candidate Office","19.5"],
  ];
  for (const [entity,,sample] of sources) {
    const state = await until(()=>json("/api/states/" + entity,{token}),
      value=> value?.attributes?.friendly_name === "Temperature");
    const record = await call({type:"config/entity_registry/get",entity_id:entity});
    assert(state.state === sample && state.attributes.device_class === "temperature","unexpected fixture state");
    assert(record.device_id && record.area_id === null,"fixture should inherit its device area");
  }

  const verifyVersionRestart = process.env.HAOS_TEST_VERSION_RESTART === "1";
  const page = await login(username,password,{width:390,height:844},"candidate-owner","en-US",null,verifyVersionRestart);
  phase = "choose the intended source by inherited area at phone width";
  await page.goto(base + "/config/integrations/dashboard/add?domain=" + candidate,{waitUntil:"domcontentloaded"});
  await page.locator("dialog-box [slot=primaryAction]").first().click();
  const box = page.locator("dialog-data-entry-flow");
  await box.getByText("Choose a temperature sensor",{exact:true}).waitFor({state:"visible"});
  const picker = box.locator("ha-entity-picker");
  await picker.locator("ha-picker-field").or(picker.getByRole("combobox")).first().click();
  const rows = picker.locator("ha-picker-combo-box ha-combo-box-item");
  const hallway = rows.filter({hasText:"Candidate Hallway"});
  const office = rows.filter({hasText:"Candidate Office"});
  await hallway.waitFor({state:"visible"});
  await office.waitFor({state:"visible"});
  for (const row of [hallway,office]) {
    assert(await row.getByText("Temperature",{exact:true}).count() === 1,"short name missing from option");
  }
  const mainProbe = rows.filter({hasText:"Candidate Workshop"});
  await mainProbe.getByText("Workshop thermostat",{exact:true}).waitFor({state:"visible"});
  console.log("PASS: native picker offered a primary temperature entity named only by its associated device.");
  await hallway.click();
  await box.locator("[slot=primaryAction]").first().click();
  const entry = await until(async()=> (await json(entriesPath,{token})).find(e=>e.domain===candidate),
    e=>e?.state==="loaded");

  phase = "confirm an explicit read with inherited room and device";
  await page.goto(base + "/config/integrations/integration/" + candidate,{waitUntil:"domcontentloaded"});
  const configure = page.locator("ha-config-entry-row").getByRole("button",{name:"Configure",exact:true});
  await configure.click();
  await box.getByText("Confirm to read Candidate Hallway / Wall probe / Temperature once.",{exact:true})
    .waitFor({state:"visible"});
  assert(await box.locator("ha-dialog").evaluate(el=>{
    const rect=el.getBoundingClientRect();
    return rect.left >= -2 && rect.right <= innerWidth + 2;
  }),"native prompt outside viewport");
  await box.getByText("Read once",{exact:true}).click();
  await box.getByText("Value in Home Assistant: 23.5 °C.",{exact:true}).waitFor({state:"visible"});

  phase = "delete the native configuration and invalidate a pending prompt";
  const pending = await json(optionsPath,{token,data:{handler:entry.entry_id}});
  assert(pending.type==="form","could not start old confirmation");
  await json(entriesPath + "/" + entry.entry_id,{token,method:"DELETE"});
  const stale = await request(optionsPath + "/" + pending.flow_id,{token,data:{}});
  if (stale.ok) assert((await stale.json()).reason==="selection_removed","removed selection was not reported");
  else assert(stale.status===404,"unexpected stale confirmation result");
  const listing = await json(entriesPath,{token});
  assert(!listing.some(e=>e.domain===candidate) && listing.some(e=>e.domain===fixture),
    "native deletion did not remove just the candidate");
  function pageApi(session, method, path, body) {
    return session.evaluate(async ({method,path,body}) => {
      const hass = document.querySelector("home-assistant").hass;
      const response = await hass.callApiRaw(method,path.slice(5),body);
      const parse = response.headers.get("content-type")?.includes("application/json");
      return {ok:response.ok,status:response.status,data:response.ok && parse ? await response.json() : null};
    },{method,path,body});
  }
  async function signInRole(name, group, locale, tracker = null) {
    const password = randomBytes(24).toString("hex");
    const response = await call({type:"config/auth/create",name,group_ids:[group]});
    assert(response?.user?.id,"missing synthetic role");
    await call({type:"config/auth_provider/homeassistant/create",user_id:response.user.id,username:name,password});
    return login(name,password,{width:390,height:844},name,locale,tracker);
  }
  const tracker = {phase:"setup",setup:0,idle:0,dialog:0};
  const delegated = await signInRole("candidate_ci_admin","system-admin","zh-TW",tracker);
  const standard = await signInRole("candidate_ci_standard","system-users","en-US");
  phase = "verify both stock roles are authenticated and delegated admin is not owner";
  await delegated.waitForFunction(()=>document.querySelector("home-assistant")?.hass?.locale?.language==="zh-Hant");
  async function role(session) {
    return session.evaluate(()=>{
      const user = document.querySelector("home-assistant").hass.user;
      return {admin:user.is_admin,owner:user.is_owner};
    });
  }
  const adminRole = await role(delegated);
  const standardRole = await role(standard);
  assert(adminRole.admin===true && adminRole.owner===false && standardRole.admin===false,
    "candidate role setup is not distinct");
  for (const session of [delegated,standard]) {
    assert((await pageApi(session,"GET","/api/")).ok,"authenticated control API failed");
  }

  phase = "configure the exact candidate as the Traditional Chinese delegated admin";
  const delegateSetup = await pageApi(delegated,"POST",flowPath,{handler:candidate});
  assert(delegateSetup.ok && delegateSetup.data.type==="form","delegated admin setup did not open");
  const delegateEntry = await pageApi(delegated,"POST",flowPath + "/" + delegateSetup.data.flow_id,
    {entity:sources[0][0]});
  assert(delegateEntry.ok && delegateEntry.data.type==="create_entry","delegated admin could not save");
  const delegateId = delegateEntry.data.result.entry_id;
  const delegatePrompt = await pageApi(delegated,"POST",optionsPath,{handler:delegateId});
  assert(delegatePrompt.ok && delegatePrompt.data.type==="form","delegated admin cannot open read");
  const activeFlowPath = optionsPath + "/" + delegatePrompt.data.flow_id;

  phase = "verify standard role cannot initiate or submit candidate Options";
  for (const [method,path,body] of [
    ["POST",optionsPath,{handler:delegateId}],
    ["GET",activeFlowPath,undefined],
    ["POST",activeFlowPath,{}],
  ]) {
    const denied = await pageApi(standard,method,path,body);
    assert(!denied.ok && [401,403].includes(denied.status) && denied.data===null,
      "standard role could access the candidate read workflow");
  }
  console.log("PASS: authenticated standard role denied opening, fetching or submitting native candidate Options.");

  phase = "zh-Hant delegated admin confirms one visible contextual read";
  tracker.phase = "idle";
  await delegated.goto(base + "/config/integrations/integration/" + candidate,{waitUntil:"domcontentloaded"});
  const zhBox = delegated.locator("dialog-data-entry-flow");
  const zhConfigure = delegated.locator("ha-config-entry-row ha-icon-button").first();
  await zhConfigure.waitFor({state:"visible"});
  await pause(300);
  tracker.phase = "dialog";
  const label = (area)=>zhBox.getByText("確認後，只讀取「" + area + " / Wall probe / Temperature」一次。",{exact:true});
  const readZh = zhBox.getByText("讀取一次",{exact:true});
  const closeZh = zhBox.getByRole("button",{name:"關閉",exact:true}).first();
  await zhConfigure.click();
  await label("Candidate Hallway").waitFor({state:"visible"});
  await readZh.click();
  const valueZh = zhBox.getByText("Home Assistant 中的數值：23.5 °C。",{exact:true});
  await valueZh.waitFor({state:"visible"});
  await closeZh.click();
  await zhBox.waitFor({state:"hidden"});

  phase = "zh-Hant stale confirmation displays one short recovery instruction";
  await zhConfigure.click();
  await label("Candidate Hallway").waitFor({state:"visible"});
  const fixtureAreas = await call({type:"config/area_registry/list"});
  const hallwayId = fixtureAreas.find(area=>area.name==="Candidate Hallway")?.area_id;
  assert(typeof hallwayId==="string","synthetic hallway area not found");
  await call({type:"config/area_registry/update",area_id:hallwayId,name:"Candidate Corridor"});
  await readZh.click();
  const recovery = zhBox.getByText("感測器或顯示名稱已變更，請重新開啟讀取畫面。",{exact:true});
  await recovery.waitFor({state:"visible"});
  assert(await recovery.count()===1 && await valueZh.count()===0 &&
    await zhBox.getByText(/new_confirmation|Traceback/).count()===0,
    "stale prompt showed duplicate instructions, a value, or raw error text");
  await closeZh.click();
  await zhBox.waitFor({state:"hidden"});
  await zhConfigure.click();
  await label("Candidate Corridor").waitFor({state:"visible"});
  await readZh.click();
  await valueZh.waitFor({state:"visible"});
  await pause(400);
  assert(tracker.dialog===0,"candidate dialog attempted an off-origin HTTP request");
  console.log("PASS: 390 px zh-Hant delegated admin saw one contextual read action, the selected value, and a short stale-prompt recovery message.");
  console.log("Tracked zh-Hant browser off-origin attempts: setup",tracker.setup,"idle",tracker.idle,"dialog",tracker.dialog);

  // Restore the synthetic lab area so its own restart setup stays idempotent.
  await call({type:"config/area_registry/update",area_id:hallwayId,name:"Candidate Hallway"});
  // Park the verified non-owner session across Core restarts without a live WebSocket.
  tracker.phase = "idle";
  await delegated.goto("about:blank");
  let ownerId;
  if (verifyVersionRestart) {
    recoveryPhase("verify the original owner session is persistent");
    await page.waitForFunction(() => {
      const user = document.querySelector("home-assistant")?.hass?.user;
      return user?.is_owner === true && user.is_admin === true && localStorage.getItem("hassTokens") !== null;
    });
    ownerId = await page.evaluate(() => document.querySelector("home-assistant").hass.user.id);
    await page.goto("about:blank");
    recoveryPhaseStarted = undefined;
  } else {
    await page.context().close();
  }
  await standard.context().close();
  const stage = flag => execFileSync("python3",["candidates/haos_integration/acceptance/stage.py",flag],
    {timeout:185000,encoding:"utf8",stdio:["ignore","pipe","ignore"]}).trim();
  const listCandidate = async () => (await json(entriesPath,{token})).filter(entry=>entry.domain===candidate);
  const labSensorHealthy = async () => await until(()=>json("/api/states/" + sources[1][0],{token}),
    sample=>sample?.state===sources[1][2] && sample.attributes?.device_class==="temperature");
  async function waitForRestart(before) {
    assert(/^[1-9]\d+ \d\S+$/.test(before),"no initial Core process marker");
    const after=await until(()=>stage("--core-process"),value=>value!==before && /^[1-9]\d+ \d\S+$/.test(value),15);
    assert(after!==before,"Core process did not change");
    return until(()=>json("/api/config",{token}),cfg=>cfg.state==="RUNNING" && cfg.version===version,20);
  }
  async function restartCore() {
    const before=stage("--core-process");
    stage("--restart");
    return waitForRestart(before);
  }
  async function deliberateRead(id, label = "Candidate Hallway", sample = "23&#46;5 &#176;C") {
    const form=await json(optionsPath,{token,data:{handler:id}});
    assert(form.type==="form" && form.description_placeholders?.sensor?.includes(label),
      "saved contextual selection did not survive");
    const read=await json(optionsPath+"/"+form.flow_id,{token,data:{}});
    const reason = read.reason;
    if (reason !== "read_complete") {
      const known = ["read_unavailable","read_unsupported","new_confirmation","selection_unavailable"];
      console.error("Candidate explicit read outcome:",known.includes(reason) ? reason : "unexpected");
    }
    assert(reason==="read_complete","confirmed candidate read did not complete");
    // This is the raw Options API field. The browser test above checks rendered punctuation.
    assert(read.description_placeholders?.sample===sample,
      "confirmed candidate API sample does not match the selected fixture");
  }

  phase = "same-byte restart preserves the active registry-bound selection";
  await restartCore();
  const kept=await listCandidate();
  assert(kept.length===1 && kept[0].entry_id===delegateId && kept[0].state==="loaded",
    "active configured selection did not survive restart");
  await labSensorHealthy();
  await deliberateRead(delegateId);
  console.log("PASS: same-byte Core restart preserved the selected entry and the separate source.");

  phase = "removed selection stays absent across an ordinary Core restart";
  await json(entriesPath + "/" + delegateId,{token,method:"DELETE"});
  assert((await listCandidate()).length===0,"native entry removal not reflected");
  await restartCore();
  assert((await listCandidate()).length===0,"ordinary restart restored removed consent");
  await labSensorHealthy();
  console.log("PASS: restarting with candidate files present did not revive removed consent.");

  phase = "remove exact source files and restart without affecting the separate source";
  stage("--remove");
  const readyWithout = await restartCore();
  stage("--absent");
  assert(!readyWithout.components.includes(candidate) && (await listCandidate()).length===0,
    "removed candidate still loaded or configured");
  await labSensorHealthy();

  phase = "hash exact reinstalled bytes and require a fresh choice";
  stage("--reinstall");
  phase = "restart with the reinstalled exact source";
  await restartCore();
  phase = "verify reinstalled source did not restore a selection";
  assert((await listCandidate()).length===0,"reinstall restored removed consent");
  await labSensorHealthy();
  // The entry list is the supported inventory. A removed entry has no flow to open.
  // Revocation of an actually opened prompt is covered before the restart.
  phase = "open fresh native setup after candidate reinstall";
  const freshForm = await json(flowPath,{token,data:{handler:candidate}});
  assert(freshForm.type==="form","reinstall did not require native setup");
  const freshChoice = await json(flowPath + "/" + freshForm.flow_id,{token,data:{entity:sources[0][0]}});
  assert(freshChoice.type==="create_entry" && freshChoice.result.entry_id!==delegateId,
    "fresh setup did not create a new entry");
  phase = "confirm a new explicit read after reinstall";
  await until(()=>json("/api/states/" + sources[0][0],{token}),
    state=>state?.state===sources[0][2] && state.attributes?.device_class==="temperature" &&
      state.attributes?.unit_of_measurement==="°C");
  await deliberateRead(freshChoice.result.entry_id);
  phase = "verify final exact source hashes";
  const hashes = stage("--verify");
  assert(hashes.split("\n").length===5,"missing guest candidate hash check");
  console.log(hashes);
  console.log("PASS: same-byte clean reinstall required fresh selection and confirmation; separate lab sensor survived file removal and restarts.");
  phase = "resume the existing delegated session after Core restart";
  call = await connect(token);
  const recoveryAdmin = delegated;
  await recoveryAdmin.goto(base + "/config/integrations/integration/" + candidate,{waitUntil:"domcontentloaded"});
  await recoveryAdmin.waitForFunction(()=>{
    const hass=document.querySelector("home-assistant")?.hass;
    return hass?.locale?.language==="zh-Hant" && hass.user?.is_admin===true && hass.user.is_owner===false;
  });
  assert((await pageApi(recoveryAdmin,"GET","/api/")).ok,"delegated session lost after restart");
  phase = "zh-Hant recover from an ineligible source using the native menu";
  const recoverRow = recoveryAdmin.locator("ha-config-entry-row");
  const recoverBox = recoveryAdmin.locator("dialog-data-entry-flow");
  const prior = await pageApi(recoveryAdmin,"POST",optionsPath,{handler:freshChoice.result.entry_id});
  assert(prior.ok && prior.data.type==="form","could not start a prompt before source eligibility changed");
  await call({type:"config/entity_registry/update",entity_id:sources[0][0],device_class:"temperature_delta"});
  await recoverRow.locator("ha-icon-button").first().click();
  await recoverBox.getByText("已儲存的感測器不再符合條件，請用「重新設定」改選溫度感測器。",{exact:true})
    .waitFor({state:"visible"});
  await recoverBox.getByRole("button",{name:"關閉",exact:true}).first().click();
  await recoverBox.waitFor({state:"hidden"});
  await recoverRow.locator("ha-dropdown ha-icon-button").first().click();
  const reconfigure = recoverRow.locator('ha-dropdown-item[value="reconfigure"]');
  assert((await reconfigure.innerText()).trim()==="重新設定","native reconfigure label differed from the hint");
  await reconfigure.click();
  await recoverBox.getByText("改選溫度感測器",{exact:true}).waitFor({state:"visible"});
  const recoverPicker = recoverBox.locator("ha-entity-picker");
  await recoverPicker.locator("ha-picker-field").or(recoverPicker.getByRole("combobox")).first().click();
  await recoverPicker.locator("ha-picker-combo-box ha-combo-box-item").filter({hasText:"Candidate Office"}).click();
  await recoverBox.locator("[slot=primaryAction]").first().click();

  phase = "read replacement on the original integration entry";
  const existing = await until(listCandidate,items=>items.length===1 &&
    items[0].entry_id===freshChoice.result.entry_id && items[0].state==="loaded");
  assert(existing.length===1,"replacement did not keep one candidate entry");
  const older = await pageApi(recoveryAdmin,"POST",optionsPath+"/"+prior.data.flow_id,{});
  assert((older.ok && older.data.reason==="new_confirmation") || (!older.ok && older.status===404),
    "old prompt could still produce a result after replacement");
  await recoveryAdmin.goto(base + "/config/integrations/integration/" + candidate,{waitUntil:"domcontentloaded"});
  await recoverRow.locator("ha-icon-button").first().click();
  await recoverBox.getByText("確認後，只讀取「Candidate Office / Portable probe / Temperature」一次。",{exact:true})
    .waitFor({state:"visible"});
  await recoverBox.getByText("讀取一次",{exact:true}).click();
  await recoverBox.getByText("Home Assistant 中的數值：19.5 °C。",{exact:true}).waitFor({state:"visible"});
  console.log("PASS: exact candidate showed the localized recovery hint; native reconfigure kept the entry, rejected the old prompt and explicitly read Office.");

  if (verifyVersionRestart) {
    await recoveryAdmin.context().close();
    recoveryPhase("verify old code still executes with synthetic B files on disk");
    const firstProcess = stage("--core-process");
    const receipt = stage("--stage-version-b");
    assert((receipt.match(/Candidate SHA-256 /g) || []).length===10, "missing A or B file hash receipts");
    console.log("Verified A then B hashes:\n" + receipt);
    assert(stage("--core-process")===firstProcess,"staging unexpectedly restarted Core");
    await deliberateRead(freshChoice.result.entry_id,"Candidate Office","19&#46;5 &#176;C");
    console.log("PASS: hash verified staged synthetic B, but explicit read still executed A.");

    recoveryPhase("seed the native fixable repair");
    await json("/api/services/" + fixture + "/create_restart_fixture",{token,data:{}});
    recoveryPhase("reopen a tab in the existing owner browser");
    const repairs = await page.context().newPage();
    repairs.setDefaultTimeout(18000);
    await page.close();
    // Establish the exact native control and load its route bundle before
    // restart. Neither history depth nor the current translation selects it.
    const integrationPath = "/config/integrations/integration/" + candidate;
    const row = repairs.locator(`ha-config-entry-row[data-entry-id="${freshChoice.result.entry_id}"]`);
    const optionsButton = row.locator('ha-icon-button[slot="end"]').first();
    async function route(path) {
      await repairs.evaluate(destination => {
        history.pushState({from:location.pathname}, "", destination);
        window.dispatchEvent(new CustomEvent("location-changed", {detail:{replace:false}}));
      }, path);
      await repairs.waitForURL(url => url.pathname === path);
    }
    await repairs.goto(base + integrationPath,{waitUntil:"domcontentloaded"});
    await optionsButton.waitFor({state:"visible"});
    assert(await row.evaluate(el=>el.data.entry.supports_options),"options unavailable");
    await route("/config/dashboard");
    recoveryPhase("confirm the reopened tab has the same authenticated owner");
    await repairs.waitForFunction((id) => {
      const user = document.querySelector("home-assistant")?.hass?.user;
      return user?.id === id && user?.is_owner === true && user.is_admin === true;
    },ownerId);
    recoveryPhase("confirm the reopened tab has a live Home Assistant connection");
    await repairs.waitForFunction(() => document.querySelector("home-assistant")?.hass?.connection?.connected);
    assert((await pageApi(repairs,"GET","/api/")).ok,"fresh tab authenticated API unavailable");
    const issueId = "restart_required_agentic_fixture_tags/fixture-b";
    recoveryPhase("verify the stock Repairs API lists the seeded issue");
    const list = await call({type:"repairs/list_issues"});
    const issue = list.issues.find(item=>item.domain==="marketplace" && item.issue_id===issueId);
    assert(issue?.is_fixable===true && issue.ignored===false &&
      issue.translation_key==="restart_required" &&
      issue.translation_placeholders?.name==="Agentic Smart Home","seeded fixable repair absent from native registry");
    recoveryPhase("verify the stock Core provides the native repair localization");
    const translations = await call({type:"frontend/get_translations",language:"en",category:"issues",integration:["marketplace"]});
    const titleKey = "component.marketplace.issues.restart_required.title";
    assert(translations.resources?.[titleKey]?.includes("{name}"),"native Marketplace title translation unavailable");

    recoveryPhase("open the native Repairs link in Settings");
    const settings = repairs.locator("ha-config-dashboard");
    await settings.waitFor({state:"attached"});
    await settings.locator('a[href="/config/repairs?historyBack=1"]').click();
    recoveryPhase("wait for native routing to the Repairs page");
    await repairs.waitForURL(url=>url.pathname==="/config/repairs");
    await repairs.locator("ha-config-repairs-dashboard").waitFor({state:"attached"});
    recoveryPhase("wait for Repairs to render its native subpage");
    await repairs.locator("ha-config-repairs-dashboard hass-subpage").waitFor({state:"visible"});
    recoveryPhase("wait for the native Repairs dashboard to render the registered item");
    const itemSelector = "ha-config-repairs ha-list-item-button";
    // Identify the native row by its bound issue, independently of translation.
    const issueIndex = await until(
      ()=>repairs.locator(itemSelector).evaluateAll((rows,id)=>rows.findIndex(
        row=>row.issue?.domain==="marketplace" && row.issue.issue_id===id),issueId),
      index=>index>=0,6);
    const item = repairs.locator(itemSelector).nth(issueIndex);
    recoveryPhase("verify and open the localized native Repairs list item");
    await item.getByText("Restart required for Agentic Smart Home",{exact:true}).waitFor({state:"visible"});
    recoveryPhase("open the selected repair using its native button");
    const creation = repairs.waitForResponse(response=>{
      const url = new URL(response.url());
      return url.origin===base && url.pathname==="/api/repairs/issues/fix" &&
        response.request().method()==="POST";
    }).catch(()=>null);
    await item.locator("button").click();
    recoveryPhase("verify the browser initiated the stock repair flow");
    const response = await creation;
    assert(response!==null,"no fix flow response after native repair click");
    assert(response.ok(),"stock repair flow HTTP " + response.status());
    const step = await response.json().catch(()=>null);
    assert(step?.type==="form","stock repair flow did not return a form");
    assert(step.step_id==="confirm_restart","stock repair flow did not request restart confirmation");
    assert(step.description_placeholders?.name==="Agentic Smart Home","stock repair form did not name the integration");
    assert(stage("--core-process")===firstProcess,"opening the repair restarted Core before confirmation");
    console.log("PASS: browser opened the native repair and Core returned a confirmation form before any restart.");

    recoveryPhase("wait for the native repair dialog to attach");
    const repairDialog = repairs.locator("dialog-data-entry-flow");
    await repairDialog.waitFor({state:"attached"});
    recoveryPhase("verify the rendered Restart control");
    const restart = repairDialog.getByRole("button",{name:"Restart",exact:true});
    await restart.waitFor({state:"visible"});
    recoveryPhase("verify the Restart dialog names the integration");
    // The native dialog title and button identify the action. Markdown body copy can
    // differ between the frontend source and the installed translation bundle.
    await repairDialog.getByText("Restart required for Agentic Smart Home",
      {exact:true}).waitFor({state:"visible"});
    console.log("Native repair dialog has a visible Markdown body:",
      (await repairDialog.locator("ha-markdown:visible").count()) > 0);
    const documentBeforeRestart = await repairs.evaluate(()=>performance.timeOrigin);
    recoveryPhase("confirm the native repair exactly once");
    await restart.click();

    recoveryPhase("wait for a different stock Core process after confirmation");
    await waitForRestart(firstProcess);
    await until(listCandidate, entries=>entries.length===1 &&
      entries[0].entry_id===freshChoice.result.entry_id && entries[0].state==="loaded",20);
    await labSensorHealthy();
    recoveryPhase("verify the same tab reconnected without login or manual refresh");
    await repairs.waitForFunction((id) => {
      const hass = document.querySelector("home-assistant")?.hass;
      return hass?.connection?.connected && hass.user?.id === id;
    },ownerId);
    await until(()=>pageApi(repairs,"GET","/api/"),result=>result.ok,8);
    console.log("PASS: actual Core process changed; original loaded entry and same owner tab reconnected.");
    recoveryPhase("close the finished Repairs dialog after the verified restart");
    // The outer dialog-data-entry-flow has no layout box even when its
    // nested modal traps focus. Close the real modal, never submit again.
    const repairModal = repairDialog.locator("ha-dialog[open]");
    // Both the shadow fallback and the slotted icon carry data-dialog.
    // Only the flow's own header control is actionable.
    const repairClose = repairModal.locator(
      'ha-icon-button[slot="headerNavigationIcon"][data-dialog="close"]'
    );
    console.log("Repair modal and slotted close controls", await repairModal.count(), await repairClose.count());
    if (await repairModal.count()) {
      recoveryPhase("dismiss the slotted native repair header");
      await repairClose.click();
      await repairModal.waitFor({state:"detached"});
      await repairDialog.locator('ha-icon-button[slot="headerNavigationIcon"]').waitFor({state:"hidden"});
      console.log("Closed the lingering native repair via its header control.");
    }
    recoveryPhase("verify reconnect did not reload the browser document");
    assert(await repairs.evaluate(()=>performance.timeOrigin)===documentBeforeRestart,
      "browser document changed during Core reconnect");
    recoveryPhase("route the recovered document to the saved integration");
    // Dialog history may consume Back. Use the pinned frontend's same-document
    // route event after dismissal, without reloading or configuring via API.
    await route(integrationPath);
    recoveryPhase("wait for the preserved row to reattach");
    await row.waitFor({state:"attached"});
    assert(await row.evaluate(el=>el.data.entry.supports_options),"saved entry lost options");
    recoveryPhase("wait for the native options control");
    await optionsButton.waitFor({state:"visible"});
    const readDialog = repairs.locator("dialog-data-entry-flow");
    // Observe the real control in the same document. Record only element
    // names, never page contents, tokens, user names or network payloads.
    const configure = optionsButton.locator("button");
    recoveryPhase("observe native Configure after reconnect");
    await configure.waitFor({state:"visible"});
    await configure.scrollIntoViewIfNeeded();
    const observed = await configure.evaluate(button => {
      const rect = button.getBoundingClientRect();
      const x = rect.x + rect.width / 2, y = rect.y + rect.height / 2;
      const path = [];
      let node = document.elementFromPoint(x,y);
      while (node && path.length < 32) {
        path.push(node.localName);
        const child = node.shadowRoot?.elementFromPoint(x,y);
        if (!child || child === node) break;
        node = child;
      }
      return {path, disabled:button.disabled, width:rect.width, height:rect.height};
    });
    console.log("Native Configure hit test", JSON.stringify(observed));
    assert(!observed.disabled, "native Configure disabled after restart");
    recoveryPhase("focus the saved entry Configure button");
    await configure.focus();
    assert(await configure.evaluate(el=>el.matches(":focus")), "Configure focus blocked");
    recoveryPhase("open saved entry options from the keyboard");
    await repairs.keyboard.press("Enter");
    recoveryPhase("verify the same familiar sensor in the reopened prompt");
    await readDialog.getByText("Confirm to read Candidate Office / Portable probe / Temperature once.",
      {exact:true}).waitFor({state:"visible"});
    assert(await readDialog.getByText(/fixture B/).count()===0,"fixture B visible before explicit read");
    recoveryPhase("confirm once and render synthetic B");
    await readDialog.getByText("Read once",{exact:true}).click();
    await readDialog.getByText("Value in Home Assistant: 19.5 °C fixture B.",{exact:true}).waitFor({state:"visible"});
    assert(await repairs.evaluate(()=>performance.timeOrigin)===documentBeforeRestart,
      "browser document changed during restart recovery");
    console.log("PASS: fresh admin tab confirmed the seeded native Repairs restart once; the same tab recovered and rendered synthetic B only after explicit confirmation.");
    console.log("Not tested here: Marketplace transport, generation of the repair by a Marketplace update, or sensor accessor call counts.");
  } else if (process.env.GITHUB_REF === "refs/heads/candidate/haos-native-delete-confirmation") {
    const removalStarted = performance.now();
    phase = "open another native Read once prompt on the saved sensor";
    await recoverBox.getByRole("button",{name:"關閉",exact:true}).first().click();
    await recoverBox.waitFor({state:"hidden"});
    await recoverRow.locator("ha-icon-button").first().click();
    const originalPrompt = recoverBox.getByText(
      "確認後，只讀取「Candidate Office / Portable probe / Temperature」一次。",{exact:true});
    await originalPrompt.waitFor({state:"visible"});
    const originalDocument = await recoveryAdmin.evaluate(()=>performance.timeOrigin);

    console.log("Removal fixture prompt ready: " + Math.round(performance.now() - removalStarted) + " ms.");
    const deletionStarted = performance.now();
    phase = "remove the saved setting from a second authenticated tab";
    const remover = await recoveryAdmin.context().newPage();
    await remover.goto(base + "/config/integrations/integration/" + candidate,{waitUntil:"domcontentloaded"});
    await remover.waitForFunction(()=>{
      const hass = document.querySelector("home-assistant")?.hass;
      return hass?.user?.is_admin === true && hass?.connection?.connected;
    });
    const entryId = freshChoice.result.entry_id;
    const removalUrl = base + entriesPath + "/" + entryId;
    const isEntryDelete = request => request.method()==="DELETE" && request.url()===removalUrl;
    let deletes = 0;
    remover.on("request", request => { if (isEntryDelete(request)) deletes++; });
    const removalRow = remover.locator("ha-config-entry-row");
    const menu = removalRow.locator("ha-dropdown ha-icon-button").first();
    const removeItem = removalRow.locator('ha-dropdown-item[value="delete"]');
    const dialog = remover.locator("dialog-box ha-dialog");
    const cancel = dialog.locator("[slot=secondaryAction]");
    const confirm = dialog.locator("[slot=primaryAction]");
    async function openDelete() {
      await menu.click();
      await removeItem.click();
      await cancel.waitFor({state:"visible"});
      await confirm.waitFor({state:"visible"});
    }

    phase = "cancel the native Delete confirmation";
    await openDelete();
    await cancel.click();
    await dialog.waitFor({state:"hidden"});
    const kept = await listCandidate();
    assert(kept.length===1 && kept[0].entry_id===entryId && deletes===0,
      "cancel did not preserve the same entry");
    assert(stage("--verify").split("\n").length===5,"candidate files changed after cancel");
    await originalPrompt.waitFor({state:"visible"});
    assert(await recoveryAdmin.evaluate(()=>performance.timeOrigin)===originalDocument,
      "read tab reloaded after cancellation");
    console.log("PASS: native Delete cancellation preserved the original entry, package, and open read prompt.");

    phase = "confirm the native Delete action once";
    await openDelete();
    const [removed] = await Promise.all([
      remover.waitForResponse(response=>isEntryDelete(response.request()),{timeout:20000}),
      confirm.click(),
    ]);
    assert(removed.ok() && deletes===1,"native Delete did not complete exactly once");
    await until(listCandidate,entries=>entries.length===0,5);
    assert(stage("--verify").split("\n").length===5,"candidate files changed during selection deletion");

    console.log("Removal fixture deletion confirmed: " + Math.round(performance.now() - deletionStarted) + " ms.");
    const resultStarted = performance.now();
    phase = "submit the original visible prompt without reloading";
    await recoverBox.getByRole("button",{name:"讀取一次",exact:true}).click();
    const message = recoverBox.getByText("這項選擇已移除，未讀取任何數值。",{exact:true});
    await message.waitFor({state:"visible"});
    assert(await message.count()===1 &&
      await recoverBox.getByText(/Home Assistant 中的數值|selection_removed|Traceback/).count()===0,
      "deleted selection showed a duplicate, reading, or internal error");
    const close = recoverBox.getByRole("button",{name:"關閉",exact:true}).first();
    await close.waitFor({state:"visible"});
    assert(await recoverBox.getByRole("button",{name:"讀取一次",exact:true}).count()===0,
      "removed selection still offers a read");
    assert(await recoveryAdmin.evaluate(()=>performance.timeOrigin)===originalDocument,
      "read tab reloaded after the selection was removed");
    await close.click();
    await recoverBox.waitFor({state:"hidden"});
    console.log("Removal fixture visible result closed: " + Math.round(performance.now() - resultStarted) + " ms.");
    console.log("PASS: old zh-Hant browser prompt reports selection removed with no displayed value; entry is absent and files remain.");
    console.log("Not tested here: Marketplace uninstall offer, read-call counts, two-version update, published installer or physical devices.");
  } else {
    console.log("Not tested here: read-call counts, two-version update, published installer or physical devices.");
  }
} catch (error) {
  const msg = String(error?.message ?? "");
  const elapsed = recoveryPhaseStarted === undefined ? "" : " after " + (Date.now()-recoveryPhaseStarted) + " ms";
  console.error("FAIL [" + phase + elapsed + "]: " + (/^((?:stock repair flow )?HTTP \d{3}|[a-zA-Z .-]{6,95})$/.test(msg) ? msg : "operation failed"));
  process.exitCode = 1;
} finally {
  ws?.close();
  await browser?.close();
}
