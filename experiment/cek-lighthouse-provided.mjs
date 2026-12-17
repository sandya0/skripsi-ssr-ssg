// Cek apakah throttling devtools menyembunyikan biaya render SSR pada TTFB Lighthouse.
// Audit Lighthouse berpasangan SSR/SSG dengan throttlingMethod 'provided' (tanpa throttling
// jaringan maupun CPU), Chrome for Testing 156 yang sama dengan data utama. Yang dicatat:
// TTFB dan audit server-response-time. Bandingkan dengan sesi jaringan-* (devtools throttling).
// Pemakaian: node experiment/cek-lighthouse-provided.mjs --n 15 --seed 704 --chrome-path <chrome.exe>
import lighthouse from 'lighthouse';
import * as ChromeLauncher from 'chrome-launcher';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const a = process.argv.slice(2);
const ambil = (n, b) => (a.indexOf(`--${n}`) >= 0 ? a[a.indexOf(`--${n}`) + 1] : b);
const BASE = ambil('url', 'https://skripsi-ssr-ssrg.vercel.app');
const N = Number(ambil('n', 15));
const SEED = Number(ambil('seed', 704));
const CHROME = ambil('chrome-path', undefined);
function prng(seed) {
  let t = seed >>> 0;
  return () => {
    t = (t + 0x6d2b79f5) >>> 0;
    let r = Math.imul(t ^ (t >>> 15), 1 | t);
    r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r;
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
  };
}
async function audit(url) {
  const chrome = await ChromeLauncher.launch({ chromeFlags: ['--headless=new', '--no-first-run'], ...(CHROME ? { chromePath: CHROME } : {}) });
  try {
    const { lhr } = await lighthouse(url, { port: chrome.port, output: 'json', logLevel: 'error',
      onlyCategories: ['performance'], throttlingMethod: 'provided' });
    const doc = lhr.audits['network-requests'].details.items[0];
    return { ttfb: lhr.audits['server-response-time'] ? lhr.audits.metrics.details.items[0].timeToFirstByte : null,
      srt: lhr.audits['server-response-time'].numericValue, fcp: lhr.audits['first-contentful-paint'].numericValue,
      lcp: lhr.audits['largest-contentful-paint'].numericValue, protokol: doc.protocol, chrome: lhr.environment.hostUserAgent };
  } finally { await chrome.kill(); }
}
const acak = prng(SEED);
const baris = [];
for (const s of ['ssr', 'ssg']) await fetch(`${BASE}/${s}/produk-001`).then((r) => r.text()); // pemanasan
for (let i = 1; i <= N; i++) {
  const urutan = acak() < 0.5 ? ['SSR', 'SSG'] : ['SSG', 'SSR'];
  for (const k of urutan) {
    const h = await audit(`${BASE}/${k.toLowerCase()}/produk-001`);
    baris.push({ pasangan: i, strategi: k, ...h });
    console.log(i, k, `TTFB ${h.ttfb?.toFixed(0)} srt ${h.srt} FCP ${h.fcp.toFixed(0)} LCP ${h.lcp.toFixed(0)} ${h.protokol}`);
  }
}
const dir = path.resolve(__dirname, '..', 'results', 'cek-lighthouse-provided');
fs.mkdirSync(dir, { recursive: true });
const kolom = ['pasangan', 'strategi', 'ttfb', 'srt', 'fcp', 'lcp', 'protokol'];
fs.writeFileSync(path.join(dir, 'audit.csv'), kolom.join(',') + '\n' + baris.map((b) => kolom.map((k) => b[k]).join(',')).join('\n') + '\n');
fs.writeFileSync(path.join(dir, 'meta.json'), JSON.stringify({ waktu: new Date().toISOString(), BASE, N, SEED, chrome: baris[0]?.chrome }, null, 2));
console.log('Tersimpan di', dir);
