// Cek perbedaan TTFB SSR vs SSG menurut protokol dan jenis koneksi.
// Tujuan: menjelaskan mengapa Lighthouse (Chrome, HTTP/2, satu koneksi hangat) mengukur
// selisih TTFB ~0 ms, sedangkan klien Node pada uji beban (HTTP/1.1) mengukur SSR lebih lambat.
//
// Tiga kondisi, masing-masing n pasang SSR/SSG berselang-seling (urutan pasangan diacak, seed):
//   h2-hangat  : satu sesi HTTP/2 dipakai ulang (seperti Chrome dalam satu audit)
//   h1-hangat  : satu koneksi HTTP/1.1 keep-alive dipakai ulang
//   h1-baru    : koneksi HTTP/1.1 baru tiap request (seperti klien uji cold start)
// Pemakaian: node cek-http2.mjs --n 30 --seed 701
//           node cek-http2.mjs --n 30 --seed 702 --kondisi h2-hangat --header chrome --out cek-http2-header
import http2 from 'node:http2';
import https from 'node:https';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const a = process.argv.slice(2);
const ambil = (n, b) => (a.indexOf(`--${n}`) >= 0 ? a[a.indexOf(`--${n}`) + 1] : b);
const BASE = ambil('url', 'https://skripsi-ssr-ssrg.vercel.app');
const N = Number(ambil('n', 30));
const SEED = Number(ambil('seed', 701));
const SLUG = 'produk-001';
const tidur = (ms) => new Promise((r) => setTimeout(r, ms));
function prng(seed) {
  let t = seed >>> 0;
  return () => {
    t = (t + 0x6d2b79f5) >>> 0;
    let r = Math.imul(t ^ (t >>> 15), 1 | t);
    r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r;
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
  };
}
const HDR_POLOS = { 'accept-encoding': 'br, gzip', 'user-agent': 'skripsi-cek-http2/1.0 (penelitian SSR vs SSG)' };
// --header chrome: header navigasi seperti yang dikirim Chrome saat Lighthouse membuka halaman.
const HDR_CHROME = {
  accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
  'accept-encoding': 'gzip, deflate, br, zstd', 'accept-language': 'en-US,en;q=0.9',
  'sec-fetch-dest': 'document', 'sec-fetch-mode': 'navigate', 'sec-fetch-site': 'none', 'sec-fetch-user': '?1',
  'upgrade-insecure-requests': '1',
  'user-agent': 'Mozilla/5.0 (Linux; Android 11; moto g power (2022)) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Mobile Safari/537.36 skripsi-cek-http2/1.0',
};
const HDR = ambil('header', 'polos') === 'chrome' ? HDR_CHROME : HDR_POLOS;
const KONDISI = ambil('kondisi', 'h2-hangat,h1-hangat,h1-baru').split(',');
const OUT = ambil('out', 'cek-http2');

function h2Ambil(sesi, p) {
  return new Promise((ok) => {
    const t0 = process.hrtime.bigint();
    const s = sesi.request({ ':path': p, ...HDR });
    let ttfb = null, cache = '';
    s.on('response', (h) => { ttfb = Number(process.hrtime.bigint() - t0) / 1e6; cache = h['x-vercel-cache'] ?? ''; });
    s.on('data', () => {});
    s.on('end', () => ok({ ttfb, cache }));
    s.on('error', (e) => ok({ ttfb: null, cache: e.message }));
  });
}
function h1Ambil(agent, p) {
  return new Promise((ok) => {
    const t0 = process.hrtime.bigint();
    const req = https.get(BASE + p, { agent, headers: HDR }, (res) => {
      const ttfb = Number(process.hrtime.bigint() - t0) / 1e6;
      res.on('data', () => {});
      res.on('end', () => ok({ ttfb, cache: res.headers['x-vercel-cache'] ?? '' }));
    });
    req.on('error', (e) => ok({ ttfb: null, cache: e.message }));
  });
}

const acak = prng(SEED);
const baris = [];
async function jalankan(kondisi, ambilFn) {
  await ambilFn('/ssr/' + SLUG); await ambilFn('/ssg/' + SLUG); // pemanasan, tidak dicatat
  for (let i = 1; i <= N; i++) {
    const urutan = acak() < 0.5 ? ['ssr', 'ssg'] : ['ssg', 'ssr'];
    for (const s of urutan) {
      const h = await ambilFn(`/${s}/${SLUG}`);
      baris.push({ kondisi, pasangan: i, strategi: s.toUpperCase(), pertama: urutan[0] === s ? 1 : 0, ...h });
      await tidur(300);
    }
  }
}

if (KONDISI.includes('h2-hangat')) {
  const sesi = http2.connect(BASE);
  await jalankan('h2-hangat', (p) => h2Ambil(sesi, p));
  sesi.close();
}
if (KONDISI.includes('h1-hangat')) {
  const keep = new https.Agent({ keepAlive: true, maxSockets: 1 });
  await jalankan('h1-hangat', (p) => h1Ambil(keep, p));
  keep.destroy();
}
if (KONDISI.includes('h1-baru')) await jalankan('h1-baru', (p) => h1Ambil(false, p));

const dir = path.resolve(__dirname, '..', 'results', OUT);
fs.mkdirSync(dir, { recursive: true });
const kolom = ['kondisi', 'pasangan', 'strategi', 'pertama', 'ttfb', 'cache'];
fs.writeFileSync(path.join(dir, 'ttfb.csv'), kolom.join(',') + '\n' +
  baris.map((b) => kolom.map((k) => (typeof b[k] === 'number' && k === 'ttfb' ? b[k].toFixed(2) : b[k])).join(',')).join('\n') + '\n');
fs.writeFileSync(path.join(dir, 'meta.json'), JSON.stringify({ waktu: new Date().toISOString(), BASE, N, SEED, KONDISI, header: HDR, node: process.version }, null, 2));
console.log('Tersimpan di', dir);
