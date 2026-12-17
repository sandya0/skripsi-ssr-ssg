// Waktu sampai respons 200 untuk setiap varian halaman (revisi pascasidang, 17 Desember 2026).
//
// Metode sama dengan baris pertama Tabel 4.14 (Node.js, HTTP/2 hangat): satu sesi HTTP/2
// yang sudah terbuka, request SSR dan SSG bergantian dengan urutan acak per pasangan,
// waktu diukur dari request dikirim sampai header respons akhir (200) diterima. Respons
// sela 103 Early Hints dicatat terpisah dan tidak dihitung. Tanpa throttling, sehingga
// lama kerja server tidak tertutup latensi tiruan Lighthouse.
//
// Contoh:
//   node experiment/cek-waktu-server.mjs --base-url https://skripsi-ssr-ssrg.vercel.app \
//        --pairs 30 --seed 801 --label awal
import http2 from 'node:http2';
import { parseArgs } from 'node:util';
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { setTimeout as tidur } from 'node:timers/promises';
import { mulberry32 } from './lib.mjs';

const { values: argumen } = parseArgs({
  options: {
    'base-url': { type: 'string' },
    slug: { type: 'string', default: 'produk-001' },
    varian: { type: 'string', default: 'dasar,api-dekat,api-jauh,sedang,berat' },
    pairs: { type: 'string', default: '30' },
    seed: { type: 'string', default: '801' },
    label: { type: 'string', default: 'awal' },
    'jeda-ms': { type: 'string', default: '500' },
    out: { type: 'string', default: 'results/waktu-server-variasi' },
  },
});
if (!argumen['base-url']) {
  console.error('Wajib: --base-url <url>');
  process.exit(1);
}
const BASE = argumen['base-url'].replace(/\/$/, '');
const DAFTAR = argumen.varian.split(',');
const PASANGAN = Number(argumen.pairs);
const JEDA = Number(argumen['jeda-ms']);
const acak = mulberry32(Number(argumen.seed));
const HEADER = {
  accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
  'accept-encoding': 'br, gzip',
  'user-agent': 'skripsi-cek-waktu-server/1.0 (penelitian SSR vs SSG)',
};

function minta(sesi, jalur) {
  return new Promise((selesai, gagal) => {
    const t0 = performance.now();
    const sela = [];
    const aliran = sesi.request({ ':path': jalur, ...HEADER });
    let header = null;
    let waktuHeader = null;
    const potongan = [];
    aliran.on('headers', (h) => sela.push({ status: h[':status'], t: +(performance.now() - t0).toFixed(1) }));
    aliran.on('response', (h) => {
      waktuHeader = performance.now() - t0;
      header = h;
    });
    aliran.on('data', (d) => potongan.push(d));
    aliran.on('end', () => {
      const tubuh = Buffer.concat(potongan);
      selesai({ header, waktuHeader, waktuSelesai: performance.now() - t0, sela, tubuh });
    });
    aliran.on('error', gagal);
    aliran.end();
  });
}

async function buka(tubuh, encoding) {
  const zlib = await import('node:zlib');
  if (encoding === 'br') return zlib.brotliDecompressSync(tubuh).toString('utf8');
  if (encoding === 'gzip') return zlib.gunzipSync(tubuh).toString('utf8');
  return tubuh.toString('utf8');
}

const sesi = http2.connect(BASE);
await new Promise((ok, gagal) => {
  sesi.once('connect', ok);
  sesi.once('error', gagal);
});

const mulai = new Date().toISOString();
const baris = [];
for (const varian of DAFTAR) {
  const jalur = { SSR: `/ssr-v/${varian}/${argumen.slug}`, SSG: `/ssg-v/${varian}/${argumen.slug}` };
  for (let i = 0; i < 3; i += 1) for (const j of Object.values(jalur)) await minta(sesi, j); // pemanasan
  for (let p = 1; p <= PASANGAN; p += 1) {
    const urutan = acak() < 0.5 ? ['SSR', 'SSG'] : ['SSG', 'SSR'];
    for (const [posisi, kondisi] of urutan.entries()) {
      const r = await minta(sesi, jalur[kondisi]);
      const html = await buka(r.tubuh, r.header['content-encoding']);
      baris.push({
        label: argumen.label,
        varian,
        pasangan: p,
        posisi: posisi + 1,
        kondisi,
        status: r.header[':status'],
        msSampai200: +r.waktuHeader.toFixed(1),
        msSelesai: +r.waktuSelesai.toFixed(1),
        sela: r.sela,
        xVercelCache: r.header['x-vercel-cache'] ?? '',
        xVercelId: r.header['x-vercel-id'] ?? '',
        byteTerkirim: r.tubuh.length,
        durasiData: html.match(/data-durasi-data="([^"]+)"/)?.[1] ?? '',
        sumberData: html.match(/data-sumber="([^"]+)"/)?.[1] ?? '',
        instans: html.match(/data-instance="([^"]+)"/)?.[1] ?? '',
        instansApi: html.match(/data-instans-api="([^"]+)"/)?.[1] ?? '',
      });
      await tidur(JEDA);
    }
  }
  const ssr = baris.filter((b) => b.varian === varian && b.kondisi === 'SSR').map((b) => b.msSampai200).sort((a, b) => a - b);
  const ssg = baris.filter((b) => b.varian === varian && b.kondisi === 'SSG').map((b) => b.msSampai200).sort((a, b) => a - b);
  const median = (x) => x[Math.floor((x.length - 1) / 2)];
  console.log(`${varian}: median sampai 200 SSR ${median(ssr)} ms, SSG ${median(ssg)} ms`);
}

// Lokasi kedua API: region function tercatat pada isi respons dan header x-vercel-id.
const api = [];
for (const jalur of [`/api/produk/${argumen.slug}`, `/api/jauh/produk/${argumen.slug}`]) {
  for (let i = 0; i < 5; i += 1) {
    const r = await minta(sesi, jalur);
    const isi = JSON.parse(await buka(r.tubuh, r.header['content-encoding']));
    api.push({ jalur, status: r.header[':status'], msSampai200: +r.waktuHeader.toFixed(1),
      region: isi.region, xVercelId: r.header['x-vercel-id'] ?? '', cacheControl: r.header['cache-control'] ?? '' });
    await tidur(JEDA);
  }
}
sesi.close();

const folder = path.join(argumen.out);
await mkdir(folder, { recursive: true });
const berkas = path.join(folder, `${argumen.label}-${mulai.replace(/[:.]/g, '-')}.json`);
await writeFile(berkas, JSON.stringify({ argumen, mulai, selesai: new Date().toISOString(), baris, api }, null, 1));
console.log(`Data: ${berkas}`);
