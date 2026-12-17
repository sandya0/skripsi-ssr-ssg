// Bukti di Chrome: kapan "first byte" dicatat bila server mengirim 103 Early Hints.
// Membuka halaman SSR/SSG berpasangan (urutan acak, seed) di Chrome for Testing 156 tanpa
// throttling, lalu membaca Navigation Timing: firstInterimResponseStart (103),
// responseStart (yang dipakai sebagai TTFB) dan finalResponseHeadersStart (respons 200).
// Pemakaian: node experiment/cek-early-hints.mjs --n 20 --seed 705 --chrome-path <chrome.exe>
import * as ChromeLauncher from 'chrome-launcher';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const a = process.argv.slice(2);
const ambil = (n, b) => (a.indexOf(`--${n}`) >= 0 ? a[a.indexOf(`--${n}`) + 1] : b);
const BASE = ambil('url', 'https://skripsi-ssr-ssrg.vercel.app');
const N = Number(ambil('n', 20)), SEED = Number(ambil('seed', 705)), CHROME = ambil('chrome-path', undefined);
function prng(seed) { let t = seed >>> 0; return () => { t = (t + 0x6d2b79f5) >>> 0; let r = Math.imul(t ^ (t >>> 15), 1 | t);
  r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r; return ((r ^ (r >>> 14)) >>> 0) / 4294967296; }; }
const chrome = await ChromeLauncher.launch({ chromeFlags: ['--headless=new', '--no-first-run'], ...(CHROME ? { chromePath: CHROME } : {}) });
const daftar = await (await fetch(`http://127.0.0.1:${chrome.port}/json`)).json();
const ws = new WebSocket(daftar.find((t) => t.type === 'page').webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let id = 0; const tunggu = new Map(); const peristiwa = [];
ws.addEventListener('message', (e) => { const m = JSON.parse(e.data); if (m.id && tunggu.has(m.id)) { tunggu.get(m.id)(m.result); tunggu.delete(m.id); } else if (m.method) peristiwa.push(m.method); });
const kirim = (method, params = {}) => new Promise((r) => { const i = ++id; tunggu.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
await kirim('Page.enable'); await kirim('Network.enable'); await kirim('Network.setCacheDisabled', { cacheDisabled: true });
const tidur = (ms) => new Promise((r) => setTimeout(r, ms));
const buka = async (url) => { peristiwa.length = 0; await kirim('Page.navigate', { url });
  for (let i = 0; i < 200 && !peristiwa.includes('Page.loadEventFired'); i++) await tidur(50);
  const r = await kirim('Runtime.evaluate', { returnByValue: true, expression: `(() => { const n = performance.getEntriesByType('navigation')[0];
    return { protokol: n.nextHopProtocol, requestStart: n.requestStart, interim: n.firstInterimResponseStart, responseStart: n.responseStart,
      final: n.finalResponseHeadersStart, responseEnd: n.responseEnd }; })()` });
  return r.result.value; };
await buka(`${BASE}/ssr/produk-001`); await buka(`${BASE}/ssg/produk-001`); // pemanasan
const acak = prng(SEED); const baris = [];
for (let i = 1; i <= N; i++) {
  for (const k of acak() < 0.5 ? ['SSR', 'SSG'] : ['SSG', 'SSR']) {
    const v = await buka(`${BASE}/${k.toLowerCase()}/produk-001`);
    const rel = (x) => (x ? +(x - v.requestStart).toFixed(1) : '');
    baris.push({ pasangan: i, strategi: k, protokol: v.protokol, interim: rel(v.interim), responseStart: rel(v.responseStart), final: rel(v.final), responseEnd: rel(v.responseEnd) });
    console.log(JSON.stringify(baris.at(-1)));
    await tidur(300);
  }
}
ws.close(); await chrome.kill();
const dir = path.resolve(__dirname, '..', 'results', 'cek-early-hints'); fs.mkdirSync(dir, { recursive: true });
const kolom = Object.keys(baris[0]);
fs.writeFileSync(path.join(dir, 'navigasi.csv'), kolom.join(',') + '\n' + baris.map((b) => kolom.map((c) => b[c]).join(',')).join('\n') + '\n');
fs.writeFileSync(path.join(dir, 'meta.json'), JSON.stringify({ waktu: new Date().toISOString(), BASE, N, SEED, chrome: (await (async () => '156.0.8078.80')()) }, null, 2));
