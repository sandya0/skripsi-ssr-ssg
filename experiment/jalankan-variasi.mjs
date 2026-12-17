// Menjalankan seluruh pengujian variasi sumber data dan kompleksitas halaman
// (revisi pascasidang, 17 Desember 2026) terhadap satu deployment:
//   1. waktu sampai respons 200 per varian (cek-waktu-server.mjs, label "awal");
//   2. sepuluh sesi Lighthouse berpasangan: lima varian x dua profil jaringan
//      (bawaan = profil data utama, cepat = desktopDense4G), 13 pasangan per sesi,
//      urutan seimbang, Chrome for Testing 156; urutan kesepuluh sesi diacak (seed 800)
//      agar perubahan kondisi selama pengukuran tidak berimpit dengan satu varian;
//   3. waktu sampai respons 200 sekali lagi (label "akhir").
//
// Contoh:
//   CHROME_PATH="C:/chrome-for-testing-156/chrome-win64/chrome.exe" \
//     node experiment/jalankan-variasi.mjs --base-url https://skripsi-ssr-ssrg.vercel.app
import { spawnSync } from 'node:child_process';
import { parseArgs } from 'node:util';
import { mkdir, writeFile } from 'node:fs/promises';
import { mulberry32 } from './lib.mjs';

const { values: argumen } = parseArgs({
  options: {
    'base-url': { type: 'string' },
    pairs: { type: 'string', default: '13' },
    'hanya-sesi': { type: 'string', default: '' }, // untuk melanjutkan: daftar nama sesi dipisah koma
  },
});
const CHROME = process.env.CHROME_PATH;
if (!argumen['base-url'] || !CHROME) {
  console.error('Wajib: --base-url <url> dan variabel CHROME_PATH (Chrome for Testing 156.0.8078.80).');
  process.exit(1);
}
const BASE = argumen['base-url'];
const VARIAN = ['dasar', 'api-dekat', 'api-jauh', 'sedang', 'berat'];
const PROFIL = ['bawaan', 'cepat'];

// Seed sesi tetap per kombinasi (801-805 profil bawaan, 811-815 profil cepat).
const sesi = [];
PROFIL.forEach((profil, i) =>
  VARIAN.forEach((varian, j) => sesi.push({ nama: `variasi-${varian}-${profil}`, varian, profil, seed: 801 + 10 * i + j })),
);
// Fisher-Yates dengan seed 800.
const acak = mulberry32(800);
for (let i = sesi.length - 1; i > 0; i -= 1) {
  const j = Math.floor(acak() * (i + 1));
  [sesi[i], sesi[j]] = [sesi[j], sesi[i]];
}
const dipilih = argumen['hanya-sesi'] ? sesi.filter((s) => argumen['hanya-sesi'].split(',').includes(s.nama)) : sesi;

await mkdir('results', { recursive: true });
await writeFile('results/variasi-urutan-sesi.json', JSON.stringify({ dibuat: new Date().toISOString(), sesi }, null, 2));

function jalankan(args) {
  console.log(`\n$ node ${args.join(' ')}`);
  const hasil = spawnSync('node', args, { stdio: 'inherit' });
  if (hasil.status !== 0) {
    console.error(`Berhenti: perintah keluar dengan status ${hasil.status}.`);
    process.exit(hasil.status ?? 1);
  }
}

if (!argumen['hanya-sesi']) {
  jalankan(['experiment/cek-waktu-server.mjs', '--base-url', BASE, '--seed', '821', '--label', 'awal']);
}
for (const s of dipilih) {
  jalankan([
    'experiment/run-audits.mjs', '--base-url', BASE, '--mode', 'variasi', '--pairs', argumen.pairs,
    '--session', s.nama, '--seed', String(s.seed), '--order', 'seimbang', '--profil', s.profil,
    '--varian', s.varian, '--chrome-path', CHROME,
  ]);
}
jalankan(['experiment/cek-waktu-server.mjs', '--base-url', BASE, '--seed', '822', '--label', 'akhir']);
console.log('\nSelesai seluruh pengujian variasi.');
