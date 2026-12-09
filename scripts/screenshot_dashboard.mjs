// Capture README screenshots of the running Streamlit app via the Chrome DevTools Protocol.
// Usage: node scripts/screenshot_dashboard.mjs [baseUrl] [outDir]   (Node >= 22, Google Chrome installed)
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const base = process.argv[2] ?? "http://localhost:8501";
const outDir = process.argv[3] ?? "docs/images";
const pages = ["executive_overview", "customer_intelligence", "products_sellers", "logistics", "predictive", "quality_statistics"];
const chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const port = 9333;
const proc = spawn(chrome, ["--headless=new", `--remote-debugging-port=${port}`, "--hide-scrollbars",
  `--user-data-dir=${mkdtempSync(join(tmpdir(), "cq-chrome-"))}`, "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let target;
for (let i = 0; i < 50 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === "page"); } catch { await sleep(200); }
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let id = 0; const pending = new Map();
ws.addEventListener("message", (e) => { const m = JSON.parse(e.data); if (pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); } });
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const evaluate = async (expr) => (await send("Runtime.evaluate", { expression: expr, returnByValue: true })).result.value;

await send("Page.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
for (const p of pages) {
  await send("Page.navigate", { url: `${base}/${p}` });
  // wait until Streamlit has finished running the script and charts have drawn
  for (let i = 0; i < 120; i++) {
    await sleep(500);
    const done = await evaluate(`!document.querySelector('[data-testid="stStatusWidget"]') && document.querySelectorAll('.js-plotly-plot, [data-testid="stDataFrame"]').length > 0`);
    if (done && i > 6) break;
  }
  await sleep(2500);
  const { data } = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(outDir, `${p}.png`), Buffer.from(data, "base64"));
  console.log("saved", p);
}
ws.close(); proc.kill();
