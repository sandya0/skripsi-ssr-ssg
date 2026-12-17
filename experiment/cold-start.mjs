// Uji cold start SSR vs SSG: pengunjung pertama setelah situs sepi.
//
// Skenario nyata: toko daring kecil yang jarang dikunjungi. Pada platform serverless,
// fungsi SSR yang lama tidak dipakai dimatikan, sehingga pengunjung berikutnya
// menunggu instans baru dinyalakan (cold start). Halaman SSG disajikan dari cache CDN.
//
// Desain: jeda diam g menit (g dari daftar, tiap nilai diulang r kali, urutan diacak
// dengan seed). Setelah jeda, untuk tiap strategi (urutan acak) dikirim request
// "pertama" lalu request "kedua" 1 detik kemudian, masing-masing dengan koneksi baru
// (tanpa keep-alive) agar biaya TLS sama. Selisih pertama - kedua adalah penalti
// cold start berpasangan. Instans SSR dicatat dari atribut data-instance.
//
// Pemakaian:
//   node cold-start.mjs --gaps 1,5,10,15,30 --reps 3 --seed 501
import https from 'node:https';
import zlib from 'node:zlib';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const a = process.argv.slice(2);
const ambil = (n, b) => (a.indexOf(`--${n}`) >= 0 ? a[a.indexOf(`--${n}`) + 1] : b);
const cfg = {
  base: ambil('url', 'https://skripsi-ssr-ssrg.vercel.app'),
  slug: ambil('slug', 'produk-001'),
  gaps: ambil('gaps', '1,5,10,15,30').split(',').map(Number),
  reps: Number(ambil('reps', 3)),
  seed: Number(ambil('seed', 501)),
  // Melanjutkan jadwal yang terhenti: mulai dari probe ke-N (1-based) dengan jadwal dan
  // urutan strategi yang sama seperti run asli (seed yang sama). Hasil ditulis ke folder baru.
  mulai: Number(ambil('mulai', 1)),
  lanjutan: ambil('lanjutan', ''),
};

function prng(seed) {
  let t = seed >>> 0;
  return () => {
    t = (t + 0x6d2b79f5) >>> 0;
    let r = Math.imul(t ^ (t >>> 15), 1 | t);
    r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r;
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
  };
}
const tidur = (ms) => new Promise((r) => setTimeout(r, ms));

function ambilHalaman(url) {
  return new Promise((selesai) => {
    const t0 = process.hrtime.bigint();
    const req = https.get(url, { agent: false, headers: { 'accept-encoding': 'br, gzip',
      'user-agent': 'skripsi-coldstart/1.0 (penelitian SSR vs SSG)' } }, (res) => {
      const ttfb = Number(process.hrtime.bigint() - t0) / 1e6;
      const pot = [];
      res.on('data', (c) => pot.push(c));
      res.on('end', () => {
        const total = Number(process.hrtime.bigint() - t0) / 1e6;
        let html = '';
        try {
          const b = Buffer.concat(pot);
          html = (res.headers['content-encoding'] === 'br' ? zlib.brotliDecompressSync(b) : b).toString();
        } catch { /* abaikan */ }
        selesai({ ttfb, total, status: res.statusCode, cache: res.headers['x-vercel-cache'] ?? '',
          instans: html.match(/data-instance="([^"]+)"/)?.[1] ?? '', galat: '' });
      });
    });
    req.setTimeout(30000, () => req.destroy(new Error('TIMEOUT')));
    req.on('error', (e) => selesai({ ttfb: null, total: null, status: 0, cache: '', instans: '', galat: e.message }));
  });
}

async function main() {
  const acak = prng(cfg.seed);
  const jadwal = cfg.gaps.flatMap((g) => Array(cfg.reps).fill(g));
  for (let i = jadwal.length - 1; i > 0; i--) {
    const j = Math.floor(acak() * (i + 1));
    [jadwal[i], jadwal[j]] = [jadwal[j], jadwal[i]];
  }
  // Habiskan bilangan acak urutan strategi untuk probe yang dilewati, agar probe
  // berikutnya memakai urutan yang sama seperti pada run asli.
  for (let p = 0; p < cfg.mulai - 1; p++) acak();
  const id = `coldstart-${new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)}`;
  const dir = path.resolve(__dirname, '..', 'results', 'cold-start', id);
  fs.mkdirSync(dir, { recursive: true });
  const csv = path.join(dir, 'probe.csv');
  const kolom = ['probe', 'jedaMenit', 'strategi', 'urutanStrategi', 'request', 'waktu', 'ttfb', 'total',
    'status', 'cache', 'instans', 'instansBaru', 'galat'];
  fs.writeFileSync(csv, kolom.join(',') + '\n');
  fs.writeFileSync(path.join(dir, 'meta.json'), JSON.stringify({ id, mulai: new Date().toISOString(),
    cfg, jadwal, node: process.version }, null, 2));
  const totalMenit = jadwal.reduce((s, g) => s + g, 0);
  console.log(`Jadwal ${jadwal.length} probe, jeda total ~${totalMenit} menit: ${jadwal.join(', ')}`);

  const instansDikenal = new Set();
  // Saat melanjutkan, instans yang sudah terlihat di run asli tetap dianggap dikenal.
  if (cfg.lanjutan) {
    const lama = fs.readFileSync(path.resolve(__dirname, '..', 'results', 'cold-start', cfg.lanjutan, 'probe.csv'), 'utf8')
      .trim().split('\n');
    const iInstans = lama[0].split(',').indexOf('instans');
    for (const b of lama.slice(1)) { const v = b.split(',')[iInstans]; if (v) instansDikenal.add(v); }
    console.log(`Lanjutan dari ${cfg.lanjutan}: ${instansDikenal.size} instans dikenal`);
  }
  // Request awal agar ada titik nol yang diketahui sebelum jeda pertama.
  await ambilHalaman(`${cfg.base}/ssr/${cfg.slug}`).then((h) => h.instans && instansDikenal.add(h.instans));
  for (let p = cfg.mulai - 1; p < jadwal.length; p++) {
    const g = jadwal[p];
    console.log(`[probe ${p + 1}/${jadwal.length}] diam ${g} menit...`);
    await tidur(g * 60_000);
    const urutan = acak() < 0.5 ? ['SSR', 'SSG'] : ['SSG', 'SSR'];
    for (const [k, s] of urutan.entries()) {
      for (const req of ['pertama', 'kedua']) {
        const h = await ambilHalaman(`${cfg.base}/${s.toLowerCase()}/${cfg.slug}`);
        const baru = s === 'SSR' && h.instans ? !instansDikenal.has(h.instans) : '';
        if (h.instans) instansDikenal.add(h.instans);
        const baris = { probe: p + 1, jedaMenit: g, strategi: s, urutanStrategi: k + 1, request: req,
          waktu: new Date().toISOString(), ...h, instansBaru: baru };
        fs.appendFileSync(csv, kolom.map((c) => (baris[c] ?? '')).map((v) =>
          (typeof v === 'number' ? v.toFixed(2) : String(v))).join(',') + '\n');
        console.log(`  ${s} ${req}: TTFB ${h.ttfb?.toFixed(1)} ms, ${h.cache}, instans ${h.instans || '-'}${baru === true ? ' (BARU)' : ''}`);
        await tidur(1000);
      }
    }
  }
  const meta = JSON.parse(fs.readFileSync(path.join(dir, 'meta.json'), 'utf8'));
  meta.selesai = new Date().toISOString();
  fs.writeFileSync(path.join(dir, 'meta.json'), JSON.stringify(meta, null, 2));
  console.log(`Selesai: ${dir}`);
}

main().catch((e) => { console.error(e); process.exit(1); });
