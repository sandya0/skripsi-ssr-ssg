// Uji beban (load test) SSR vs SSG pada deployment yang sama dengan audit Lighthouse.
//
// Metode kedua penelitian (revisi pascasidang): Lighthouse mengukur satu pengguna
// pada satu waktu, sedangkan uji ini mengukur perilaku kedua strategi ketika banyak
// pengguna mengakses halaman secara bersamaan. Tidak ada perubahan atau deploy ulang
// pada aplikasi, sehingga deployment yang diuji sama dengan sesi main-1/2/3.
//
// Desain:
//   - Faktor: strategi (SSR, SSG) x tingkat konkurensi (mis. 1, 10, 25, 50, 100).
//   - Satu blok = satu strategi pada satu tingkat konkurensi, N request terukur.
//   - Setiap ronde menjalankan semua tingkat; urutan SSR/SSG di dalam tiap tingkat
//     diacak dengan seed (seed + ronde*100 + tingkat), sehingga dapat direproduksi.
//   - Sebelum blok: pemanasan c request (tidak dicatat) agar koneksi TLS sudah terbuka.
//   - Jeda antarblok agar fungsi dan jaringan kembali ke kondisi tenang.
//
// Per request dicatat: TTFB (waktu sampai header respons), waktu total, status,
// x-vercel-cache, x-vercel-id, serta atribut probe data-instance dan data-rendered-at
// dari HTML (membuktikan SSR dirender per request dan menghitung instans fungsi).
//
// Pemakaian:
//   node load-test.mjs --pilot
//   node load-test.mjs --levels 1,10,25,50,100 --n 600 --rounds 3 --seed 401
import https from 'node:https';
import zlib from 'node:zlib';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function argumen() {
  const a = process.argv.slice(2);
  const ambil = (nama, bawaan) => {
    const i = a.indexOf(`--${nama}`);
    return i >= 0 ? a[i + 1] : bawaan;
  };
  const pilot = a.includes('--pilot');
  return {
    base: ambil('url', 'https://skripsi-ssr-ssrg.vercel.app'),
    slug: ambil('slug', 'produk-001'),
    levels: ambil('levels', pilot ? '1,10' : '1,10,25,50,100').split(',').map(Number),
    n: Number(ambil('n', pilot ? 100 : 600)),
    rounds: Number(ambil('rounds', pilot ? 1 : 3)),
    seed: Number(ambil('seed', pilot ? 400 : 401)),
    jedaMs: Number(ambil('jeda', pilot ? 5 : 15)) * 1000,
    timeoutMs: 30000,
    label: ambil('label', pilot ? 'pilot' : 'utama'),
  };
}

// mulberry32: PRNG kecil yang deterministik, cukup untuk mengacak urutan.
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

function satuRequest(url, agent, timeoutMs) {
  return new Promise((selesai) => {
    const t0 = process.hrtime.bigint();
    const mulaiEpoch = Date.now();
    let ttfb = null;
    const req = https.get(
      url,
      {
        agent,
        headers: {
          'accept-encoding': 'br, gzip',
          accept: 'text/html',
          'user-agent': 'skripsi-loadtest/1.0 (penelitian SSR vs SSG)',
        },
      },
      (res) => {
        ttfb = Number(process.hrtime.bigint() - t0) / 1e6;
        const potongan = [];
        res.on('data', (c) => potongan.push(c));
        res.on('end', () => {
          const total = Number(process.hrtime.bigint() - t0) / 1e6;
          const mentah = Buffer.concat(potongan);
          let html = '';
          try {
            const enc = res.headers['content-encoding'];
            html = (enc === 'br' ? zlib.brotliDecompressSync(mentah)
              : enc === 'gzip' ? zlib.gunzipSync(mentah) : mentah).toString('utf8');
          } catch { /* badan respons tidak dapat didekompresi; probe kosong */ }
          selesai({
            mulaiEpoch, ttfb, total, status: res.statusCode, bytes: mentah.length,
            cache: res.headers['x-vercel-cache'] ?? '',
            vercelId: res.headers['x-vercel-id'] ?? '',
            instans: html.match(/data-instance="([^"]+)"/)?.[1] ?? '',
            renderedAt: html.match(/data-rendered-at="([^"]+)"/)?.[1] ?? '',
            galat: '',
          });
        });
        res.on('error', (e) => selesai({ mulaiEpoch, ttfb, total: null, status: res.statusCode, bytes: 0,
          cache: '', vercelId: '', instans: '', renderedAt: '', galat: e.code ?? e.message }));
      },
    );
    req.setTimeout(timeoutMs, () => req.destroy(new Error('TIMEOUT')));
    req.on('error', (e) => selesai({ mulaiEpoch, ttfb, total: null, status: 0, bytes: 0,
      cache: '', vercelId: '', instans: '', renderedAt: '', galat: e.code ?? e.message }));
  });
}

// Menjalankan n request dengan c pekerja paralel; mengembalikan hasil dan durasi dinding.
async function jalankanBlok(url, c, n, timeoutMs) {
  const agent = new https.Agent({ keepAlive: true, maxSockets: c });
  // Pemanasan: buka c koneksi, hasil tidak dicatat.
  await Promise.all(Array.from({ length: c }, () => satuRequest(url, agent, timeoutMs)));
  const hasil = new Array(n);
  let berikut = 0;
  const t0 = process.hrtime.bigint();
  const pekerja = async () => {
    for (;;) {
      const i = berikut++;
      if (i >= n) return;
      hasil[i] = { urutanRequest: i + 1, ...(await satuRequest(url, agent, timeoutMs)) };
    }
  };
  await Promise.all(Array.from({ length: c }, pekerja));
  const dindingMs = Number(process.hrtime.bigint() - t0) / 1e6;
  agent.destroy();
  return { hasil, dindingMs };
}

const KOLOM = ['ronde', 'konkurensi', 'strategi', 'urutanBlok', 'urutanRequest', 'mulaiEpoch',
  'ttfb', 'total', 'status', 'bytes', 'cache', 'vercelId', 'instans', 'renderedAt', 'galat'];

function keCsv(baris) {
  return KOLOM.map((k) => {
    const v = baris[k];
    if (v === null || v === undefined) return '';
    const s = typeof v === 'number' ? (Number.isInteger(v) ? String(v) : v.toFixed(3)) : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  }).join(',');
}

function persentil(arr, p) {
  const s = arr.filter((x) => x != null).sort((a, b) => a - b);
  if (!s.length) return NaN;
  const h = (s.length - 1) * p;
  const lo = Math.floor(h);
  return s[lo] + (s[Math.min(lo + 1, s.length - 1)] - s[lo]) * (h - lo);
}

async function main() {
  const cfg = argumen();
  const idRun = `${cfg.label}-${new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)}`;
  const dirOut = path.resolve(__dirname, '..', 'results', 'load-test', idRun);
  fs.mkdirSync(dirOut, { recursive: true });
  const fileCsv = path.join(dirOut, 'requests.csv');
  fs.writeFileSync(fileCsv, KOLOM.join(',') + '\n');

  const meta = {
    idRun, mulai: new Date().toISOString(), konfigurasi: cfg,
    lingkungan: { node: process.version, platform: `${os.type()} ${os.release()}`, cpu: os.cpus()[0]?.model,
      jumlahCpu: os.cpus().length, memoriGB: +(os.totalmem() / 2 ** 30).toFixed(1) },
    protokol: 'HTTP/1.1 keep-alive (node:https), satu agent per blok, maxSockets = konkurensi',
    blok: [],
  };

  const url = { SSR: `${cfg.base}/ssr/${cfg.slug}`, SSG: `${cfg.base}/ssg/${cfg.slug}` };
  let urutanBlok = 0;
  for (let ronde = 1; ronde <= cfg.rounds; ronde++) {
    for (const c of cfg.levels) {
      const acak = prng(cfg.seed + ronde * 100 + c);
      const urutan = acak() < 0.5 ? ['SSR', 'SSG'] : ['SSG', 'SSR'];
      for (const strategi of urutan) {
        urutanBlok++;
        const mulai = new Date().toISOString();
        const { hasil, dindingMs } = await jalankanBlok(url[strategi], c, cfg.n, cfg.timeoutMs);
        const baris = hasil.map((h) => ({ ronde, konkurensi: c, strategi, urutanBlok, ...h }));
        fs.appendFileSync(fileCsv, baris.map(keCsv).join('\n') + '\n');
        const ok = hasil.filter((h) => h.status === 200 && !h.galat);
        const ttfb = ok.map((h) => h.ttfb);
        const ringkas = {
          ronde, konkurensi: c, strategi, urutanBlok, mulai, dindingMs: +dindingMs.toFixed(1),
          n: hasil.length, berhasil: ok.length,
          throughputRps: +(hasil.length / (dindingMs / 1000)).toFixed(2),
          ttfbP50: +persentil(ttfb, 0.5).toFixed(1), ttfbP95: +persentil(ttfb, 0.95).toFixed(1),
          ttfbP99: +persentil(ttfb, 0.99).toFixed(1),
          cache: [...new Set(hasil.map((h) => h.cache))].join('|'),
          instansUnik: new Set(hasil.map((h) => h.instans).filter(Boolean)).size,
          statusLain: hasil.filter((h) => h.status !== 200).length,
        };
        meta.blok.push(ringkas);
        console.log(`[r${ronde} c=${String(c).padStart(3)} ${strategi}] ` +
          `${ringkas.berhasil}/${ringkas.n} ok, ${ringkas.throughputRps} req/s, ` +
          `TTFB p50 ${ringkas.ttfbP50} p95 ${ringkas.ttfbP95} p99 ${ringkas.ttfbP99} ms, ` +
          `cache ${ringkas.cache}, instans ${ringkas.instansUnik}, non-200 ${ringkas.statusLain}`);
        fs.writeFileSync(path.join(dirOut, 'meta.json'), JSON.stringify(meta, null, 2));
        // Berhenti bila deployment menolak (mis. proteksi DDoS / rate limit).
        if (ringkas.statusLain > 0.2 * ringkas.n) {
          console.error('Lebih dari 20% respons bukan 200; uji dihentikan agar tidak membebani deployment.');
          meta.dihentikan = `blok ${urutanBlok}: ${ringkas.statusLain} respons non-200`;
          fs.writeFileSync(path.join(dirOut, 'meta.json'), JSON.stringify(meta, null, 2));
          return;
        }
        await tidur(cfg.jedaMs);
      }
    }
  }
  meta.selesai = new Date().toISOString();
  fs.writeFileSync(path.join(dirOut, 'meta.json'), JSON.stringify(meta, null, 2));
  console.log(`Selesai: ${dirOut}`);
}

main().catch((e) => { console.error(e); process.exit(1); });
