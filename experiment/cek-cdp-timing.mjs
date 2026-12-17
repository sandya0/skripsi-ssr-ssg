// Bukti langsung atas field yang dipakai Lighthouse. Lighthouse 13.6.0 menghitung TTFB dari
// timing.receiveHeadersStart dan server-response-time dari receiveHeadersStart - sendEnd
// (trace_engine: calculateDocFirstByteTs dan NetworkRequestsHandler). Skrip ini membuka
// halaman SSR/SSG di Chrome for Testing 156 tanpa throttling dan mencatat, untuk dokumen:
// receiveHeadersStart dan sendEnd dari Network.responseReceived, waktu tiba respons 103
// (Network.responseReceivedEarlyHints), dan finalResponseHeadersStart dari Navigation Timing.
// Pemakaian: node experiment/cek-cdp-timing.mjs --n 10 --seed 706 --chrome-path <chrome.exe>
import * as ChromeLauncher from 'chrome-launcher';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const a = process.argv.slice(2);
const ambil = (n, b) => (a.indexOf(`--${n}`) >= 0 ? a[a.indexOf(`--${n}`) + 1] : b);
const BASE = ambil('url', 'https://skripsi-ssr-ssrg.vercel.app');
const N = Number(ambil('n', 10)), SEED = Number(ambil('seed', 706)), CHROME = ambil('chrome-path', undefined);
function prng(seed) { let t = seed >>> 0; return () => { t = (t + 0x6d2b79f5) >>> 0; let r = Math.imul(t ^ (t >>> 15), 1 | t);
  r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r; return ((r ^ (r >>> 14)) >>> 0) / 4294967296; }; }
const chrome = await ChromeLauncher.launch({ chromeFlags: ['--headless=new', '--no-first-run'], ...(CHROME ? { chromePath: CHROME } : {}) });
const versi = (await (await fetch(`http://127.0.0.1:${chrome.port}/json/version`)).json()).Browser;
const daftar = await (await fetch(`http://127.0.0.1:${chrome.port}/json`)).json();
const ws = new WebSocket(daftar.find((t) => t.type === 'page').webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let id = 0; const tunggu = new Map(); let ev = [];
ws.addEventListener('message', (e) => { const m = JSON.parse(e.data); if (m.id && tunggu.has(m.id)) { tunggu.get(m.id)(m.result); tunggu.delete(m.id); } else if (m.method) ev.push(m); });
const kirim = (method, params = {}) => new Promise((r) => { const i = ++id; tunggu.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
await kirim('Page.enable'); await kirim('Network.enable'); await kirim('Network.setCacheDisabled', { cacheDisabled: true });
const tidur = (ms) => new Promise((r) => setTimeout(r, ms));
async function buka(url) {
  ev = []; await kirim('Page.navigate', { url });
  for (let i = 0; i < 200 && !ev.some((m) => m.method === 'Page.loadEventFired'); i++) await tidur(50);
  const resp = ev.find((m) => m.method === 'Network.responseReceived' && m.params.type === 'Document');
  const hint = ev.find((m) => m.method === 'Network.responseReceivedEarlyHints');
  const reqWill = ev.find((m) => m.method === 'Network.requestWillBeSent' && m.params.type === 'Document');
  const t = resp.params.response.timing;
  const nav = (await kirim('Runtime.evaluate', { returnByValue: true, expression:
    `(() => { const n = performance.getEntriesByType('navigation')[0]; return { rs: n.requestStart, i: n.firstInterimResponseStart, f: n.finalResponseHeadersStart }; })()` })).result.value;
  return {
    status: resp.params.response.status, protokol: resp.params.response.protocol,
    cache: resp.params.response.headers['x-vercel-cache'] ?? '',
    ada103: hint ? 1 : 0,
    // Semua dalam ms relatif terhadap sendEnd (titik nol server-response-time Lighthouse).
    receiveHeadersStart: +(t.receiveHeadersStart - t.sendEnd).toFixed(1),
    receiveHeadersEnd: +(t.receiveHeadersEnd - t.sendEnd).toFixed(1),
    tiba103_navTiming: nav.i ? +(nav.i - nav.rs).toFixed(1) : '',
    tiba200_navTiming: +(nav.f - nav.rs).toFixed(1),
  };
}
await buka(`${BASE}/ssr/produk-001`); await buka(`${BASE}/ssg/produk-001`); // pemanasan
const acak = prng(SEED); const baris = [];
for (let i = 1; i <= N; i++) for (const k of acak() < 0.5 ? ['SSR', 'SSG'] : ['SSG', 'SSR']) {
  const v = await buka(`${BASE}/${k.toLowerCase()}/produk-001`); baris.push({ pasangan: i, strategi: k, ...v });
  console.log(JSON.stringify(baris.at(-1))); await tidur(300);
}
ws.close(); await chrome.kill();
const dir = path.resolve(__dirname, '..', 'results', 'cek-cdp-timing'); fs.mkdirSync(dir, { recursive: true });
const kolom = Object.keys(baris[0]);
fs.writeFileSync(path.join(dir, 'timing.csv'), kolom.join(',') + '\n' + baris.map((b) => kolom.map((c) => b[c]).join(',')).join('\n') + '\n');
fs.writeFileSync(path.join(dir, 'meta.json'), JSON.stringify({ waktu: new Date().toISOString(), BASE, N, SEED, chrome: versi }, null, 2));
console.log(versi);
