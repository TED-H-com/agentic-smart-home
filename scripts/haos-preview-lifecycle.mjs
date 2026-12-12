// This fixture touches only the throwaway GitHub runner's loopback HAOS guest.
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";

const base = "http://127.0.0.1:18123";
const source = "https://github.com/TED-H-com/agentic-smart-home";
const branch = "haos-native-ingress-preview";
const expected = "fe57bf8daac5a47598967f7e33cfbc2719f941ef";
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let phase = "preview revision check";
let ws;

function assert(ok, code) {
  if (!ok) throw new Error(code);
}
function verifyRevision() {
  const result = execFileSync("git", ["ls-remote", "--exit-code", source, "refs/heads/" + branch], {
    encoding: "utf8", timeout: 20000, stdio: ["ignore", "pipe", "ignore"],
  });
  assert(result.split(/\s/)[0] === expected, "preview head differs from pinned revision");
}
async function request(path, { token, data, fields, cookie, deadline = 20000 } = {}) {
  assert(path.startsWith("/") && !path.startsWith("//"), "refusing non-loopback path");
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (cookie) headers.Cookie = cookie;
  let body;
  if (fields) body = new URLSearchParams(fields);
  if (data) { body = JSON.stringify(data); headers["Content-Type"] = "application/json"; }
  return fetch(base + path, { headers, body, method: body !== undefined ? "POST" : "GET",
    redirect: "manual", signal: AbortSignal.timeout(deadline) });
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
  const stage = async (label, fn) => {
    phase = label;
    const start = performance.now();
    console.log("BEGIN [" + label + "]");
    try {
      const value = await fn();
      console.log("PASS [" + label + "] elapsed_ms=" + Math.round(performance.now() - start));
      return value;
    } catch (error) {
      console.error("STOP [" + label + "] elapsed_ms=" + Math.round(performance.now() - start));
      throw error;
    }
  };
  const steps = await stage("fresh stock onboarding status", async () => {
    const result = await json("/api/onboarding");
    assert(result.some((step) => step.step === "user" && step.done === false), "not a fresh guest");
    return result;
  });
  const client_id = base + "/";
  const owner = await stage("create synthetic owner once", async () => {
    try {
      return await json("/api/onboarding/users", { deadline:60000, data: {
        name: "Preview CI", username: "preview_ci", password: randomBytes(24).toString("hex"), language: "en", client_id,
      } });
    } catch (error) {
      if (error?.name === "TimeoutError") {
        let state = "unavailable";
        try {
          const next = await json("/api/onboarding", {deadline:10000});
          const user = next.find((row) => row.step === "user");
          state = user?.done === true ? "done" : user?.done === false ? "pending" : "unknown";
        } catch { /* No retry of the owner mutation. */ }
        console.error("Owner-write timeout; read-only state=" + state + "; no mutation replayed.");
      }
      throw error;
    }
  });
  const token = await stage("exchange one-time owner code", async () => {
    assert(typeof owner.auth_code === "string", "missing auth code");
    const response = await json("/auth/token", { deadline:60000, fields:{
      grant_type:"authorization_code",code:owner.auth_code,client_id,
    }});
    assert(typeof response.access_token === "string", "missing access token");
    return response.access_token;
  });
  await stage("complete Core configuration", () =>
    json("/api/onboarding/core_config", {token, data:{}, deadline:60000}));
  for (const [step,label] of [["analytics","complete analytics onboarding"],["integration","complete integration onboarding"]]) {
    if (!steps.some((s) => s.step === step && !s.done)) continue;
    await stage(label, () => json("/api/onboarding/" + step, {
      token, deadline:60000, data: step === "integration" ? {client_id,redirect_uri:base + "/"} : {},
    }));
  }
  console.log("PASS: synthetic owner completed onboarding in a fresh guest.");
  const call = await stage("open authenticated Core WebSocket", () => connect(token));
  const supervisor = async (endpoint, method = "get", data, wait = 30000) => {
    const response = await call({type:"supervisor/api",endpoint,method, ...data && {data}, timeout:null}, wait);
    assert(response?.result !== "error", "Supervisor returned error");
    return response?.data ?? response;
  };
  phase = "record actual stock guest versions";
  const envReceipt = {};
  for (const name of ["os", "core", "supervisor"]) {
    const info = await supervisor("/" + name + "/info");
    const version = info?.version;
    envReceipt[name] = typeof version === "string" && /^[A-Za-z0-9.-]{1,40}$/.test(version) ? version : "unavailable";
  }
  console.log("Guest version receipt:", {...envReceipt, preview:expected});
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
  phase = "enable administrator panel and check native ingress";
  await supervisor("/addons/" + slug + "/options", "post", {ingress_panel:true});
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
  phase = "restart and uninstall";
  await supervisor("/addons/" + slug + "/restart", "post", undefined, 90000);
  await until(checkPage, Boolean);
  await supervisor("/addons/" + slug + "/uninstall", "post", {remove_config:true}, 90000);
  await until(() => supervisor("/addons"), (row) => Array.isArray(row?.addons) && !row.addons.some((a) => a.slug === slug));
  verifyRevision();
  console.log("PASS: the status page recovered after restart, and Supervisor removed the app.");
  console.log("Not tested: rendered sidebar, non-admin account, existing automations, or aarch64.");
} catch (error) {
  const message = String(error?.message ?? "");
  // Errors may embed application data. Print only the narrow forms this fixture generates.
  const safe = /^(HTTP \d{3}|WebSocket [\w ]+|preview head differs from pinned revision|state did not converge|not a fresh guest|missing (auth code|access token)|Supervisor returned error|unexpected (store app slug|ingress path|ingress session format)|signed-out ingress did not deny access)$/.test(message) ? message : "see the named phase";
  console.error("FAIL [" + phase + "]: " + (error?.name === "TimeoutError" ? "operation timed out without replay" : safe));
  process.exitCode = 1;
} finally {
  ws?.close();
}
