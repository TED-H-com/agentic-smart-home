// This fixture touches only the throwaway GitHub runner's loopback HAOS guest.
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";

const base = "http://127.0.0.1:18123";
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let phase = "disposable lifecycle guard";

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


function stage(flag) {
  assert(process.env.GITHUB_ACTIONS === "true" &&
    process.env.GITHUB_REPOSITORY === "TED-H-com/agentic-smart-home" &&
    process.env.GITHUB_REF === "refs/heads/ci-haos-native-lifecycle", "not the lifecycle runner");
  return execFileSync("python3", ["scripts/stage-haos-consent-fixture.py", flag],
    {encoding:"utf8",timeout:190000,stdio:["ignore","pipe","ignore"]}).trim();
}
function metrics() {
  const match = /^([a-f0-9]{32}) (0\.0\.(?:1|10)) (\d+) (\d+) (\d+) (\d+)$/.exec(stage("--counts"));
  assert(match, "invalid runtime markers");
  return {boot:match[1],version:match[2],loaded:+match[3],selected:+match[4],canary:+match[5],replacement:+match[6]};
}
function checkCounts(observation, selected, loaded) {
  assert(observation.selected === selected && observation.canary === 0 && observation.replacement === 0,
    "unexpected source lookup");
  assert(observation.loaded === loaded, "unexpected grant reload or load");
}
async function waitFor(get, valid) {
  const deadline = Date.now() + 90000;
  do {
    let observation;
    try { observation = await get(); } catch { /* bounded retry during restart */ }
    if (observation !== undefined && valid(observation)) return observation;
    await pause(2500);
  } while (Date.now() < deadline);
  throw new Error("condition did not converge");
}

try {
  assert(stage("--disk") === "0.0.1", "wrong initial installed version");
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

  const domain = "agentic_read_fixture";
  const entries = "/api/config/config_entries/entry";
  const flow = "/api/config/config_entries/flow";
  const options = "/api/config/config_entries/options/flow";
  const selection = "sensor.fixture_temperature";
  const list = async () => (await json(entries,{token})).filter(item => item.domain === domain);
  const ready = () => waitFor(() => json("/api/config",{token}),
    config => config.version === "2026.12.2" && config.state === "RUNNING");
  function assertSameEntry(items, id) {
    assert(items.length === 1 && items[0].entry_id === id && items[0].state === "loaded", "entry not loaded");
  }
  async function choose() {
    const form = await json(flow,{token,data:{handler:domain}});
    assert(form.type === "form", "native setup form missing");
    const created = await json(flow + "/" + form.flow_id,{token,data:{entity:selection}});
    assert(created.type === "create_entry" && /^[A-Za-z0-9_-]{10,40}$/.test(created.result?.entry_id ?? ""),
      "native setup did not return an entry");
    return created.result.entry_id;
  }
  async function prompt(id) {
    const form = await json(options,{token,data:{handler:id}});
    assert(form.type === "form" && form.description_placeholders?.sensor === "Hallway test thermometer",
      "native options did not name the selected sensor");
    return options + "/" + form.flow_id;
  }
  async function confirm(path) {
    const result = await json(path,{token,data:{}});
    assert(result.type === "abort" && result.reason === "read_complete", "native read did not complete");
    assert(result.description_placeholders?.sample === "23 &#176;C", "wrong fixture reading");
  }

  phase = "load v1 with one saved sensor";
  await ready();
  const oldBoot = metrics();
  assert(oldBoot.version === "0.0.1" && (await list()).length === 0, "not a clean v1");
  checkCounts(oldBoot,0,0);
  const id = await choose();
  assertSameEntry(await list(),id);
  checkCounts(metrics(),0,1);

  phase = "stage v2 files without claiming runtime update";
  stage("--v2");
  assert(stage("--disk") === "0.0.10", "v2 files not installed");
  const oldPrompt = await prompt(id);
  const refreshed = await json(oldPrompt,{token});
  assert(refreshed.type === "form", "prompt did not refresh");
  checkCounts(metrics(),0,1);
  await confirm(oldPrompt);
  const beforeRestart = metrics();
  assert(beforeRestart.boot === oldBoot.boot && beforeRestart.version === "0.0.1", "v1 no longer serving");
  checkCounts(beforeRestart,1,1);
  console.log("PASS: v2 on disk; explicit read still served by loaded v1.");

  phase = "restart Core and retain the original v2 selection";
  stage("--restart");
  await ready();
  await waitFor(list, items => items.length === 1 && items[0].entry_id === id && items[0].state === "loaded");
  const newBoot = metrics();
  assert(newBoot.boot !== oldBoot.boot && newBoot.version === "0.0.10", "v2 did not load after restart");
  checkCounts(newBoot,0,1);
  const firstV2 = await prompt(id);
  checkCounts(metrics(),0,1);
  await confirm(firstV2);
  const readV2 = metrics();
  assert(readV2.boot === newBoot.boot && readV2.version === "0.0.10", "first v2 read used wrong runtime");
  checkCounts(readV2,1,1);
  console.log("PASS: restart loaded v2, kept the entry and selection, and performed only one explicitly confirmed lookup.");

  phase = "delete native entry before removing fixture files";
  const stale = await prompt(id);
  await json(entries + "/" + id,{token,method:"DELETE"});
  assert((await list()).length === 0 && stage("--disk") === "0.0.10", "delete did not precede file cleanup");
  const rejected = await request(stale,{token,data:{}});
  if (rejected.ok) {
    const result = await rejected.json();
    assert(result.type === "abort" && result.reason === "new_confirmation", "old prompt was not revoked");
  } else {
    assert(rejected.status === 404, "old prompt did not end cleanly");
  }
  const postDelete = metrics();
  assert(postDelete.boot === newBoot.boot, "deletion was not checked before restart");
  checkCounts(postDelete,1,1);
  console.log("PASS: native deletion revoked the pending read while v2 files remained installed.");

  phase = "remove fixture files and verify absent after restart";
  stage("--remove");
  stage("--restart");
  await ready();
  stage("--absent");
  const cleanConfig = await json("/api/config",{token});
  assert(!cleanConfig.components.includes(domain) && (await list()).length === 0,
    "fixture remains installed or loaded after removal");

  phase = "stage v2 again and require a new choice";
  stage("--reinstall");
  await ready();
  const cleanBoot = metrics();
  assert(cleanBoot.boot !== newBoot.boot && cleanBoot.version === "0.0.10" &&
    stage("--disk") === "0.0.10" && (await list()).length === 0, "reinstall restored former settings");
  checkCounts(cleanBoot,0,0);
  const newId = await choose();
  assert(newId !== id, "reinstall did not create a new entry");
  assertSameEntry(await list(),newId);
  const fresh = await prompt(newId);
  checkCounts(metrics(),0,1);
  await confirm(fresh);
  checkCounts(metrics(),1,1);
  console.log("PASS: clean reinstall restored no selection and needed fresh choice and confirmation.");
  console.log("Not tested: Marketplace UI or publication, browser install/update/remove, older backup restore, or household data.");
} catch (error) {
  const msg = String(error?.message ?? "");
  console.error("FAIL [" + phase + "]: " + (/^(HTTP \d{3}|[a-z0-9 .-]{6,65})$/i.test(msg) ? msg : "operation failed"));
  process.exitCode = 1;
}
