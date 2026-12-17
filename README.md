# Aplikasi Uji SSR vs SSG pada Next.js App Router

Repositori ini berisi aplikasi uji, otomasi audit, dan skrip analisis untuk skripsi
**"Analisis Perbandingan Kinerja Rendering antara Server-Side Rendering (SSR) dan Static
Site Generation (SSG) pada Aplikasi Web Next.js"** (Sandya Pradayan Harijanto, Informatika UMN).
Setiap bagian dirujuk dari Bab 3 laporan.

## Struktur

| Folder/berkas | Isi | Bab 3 |
|---|---|---|
| `app/ssr/[slug]/page.tsx` | Kondisi SSR (`dynamic = 'force-dynamic'`) | Konfigurasi SSR dan SSG |
| `app/ssg/[slug]/page.tsx` | Kondisi SSG (`generateStaticParams`, `dynamicParams = false`) | Konfigurasi SSR dan SSG |
| `components/HalamanUji.tsx` | Satu komponen halaman untuk kedua kondisi, termasuk probe render | Arsitektur Aplikasi Uji; Verifikasi Kondisi Rendering |
| `lib/data.ts` | Membaca dan mem-parse snapshot pada setiap pemanggilan (tanpa cache) | Estimand Penelitian |
| `data/snapshot.json` | 60 produk, dibangkitkan deterministik (`scripts/generate-data.mjs`) | Lingkungan Pengujian |
| `public/img/` | 12 gambar produk 1200x675 (`scripts/generate-images.py`) | Lingkungan Pengujian |
| `next.config.ts`, `vercel.json` | Cache Components nonaktif; region fungsi `sin1` (Singapura), kecuali API jauh di `iad1` | Konfigurasi; Lingkungan Pengujian |
| `experiment/run-audits.mjs` | Audit Lighthouse berpasangan, urutan acak ber-seed, pemanasan, probe, eksklusi | Prosedur Pengumpulan Data |
| `experiment/check-equivalence.mjs` | Kesetaraan DOM, jaringan, elemen LCP; ekspor screenshot | Verifikasi Kesetaraan Konten |
| `analysis/analyze.py` | Uji berpasangan, ukuran efek, Bonferroni, interval, sensitivitas, perencanaan jumlah pasangan | Analisis Data |
| `analysis/compare_screenshots.py` | Perbandingan screenshot per piksel | Verifikasi Kesetaraan Konten |
| `analysis/laporan_bab4.py` | Analisis eksploratori (antarsesi, setara urutan, waktu jaringan) dan gambar Bab 4; ditulis setelah data terkumpul | Bab 4 |
| `results/pilot-devtools/`, `results/pilot-simulate/` | Data pilot dan perencanaan jumlah pasangan | Perhitungan Jumlah Pasangan |
| `results/main-1/`, `results/main-2/`, `results/main-3/` | Data utama: laporan JSON terkompresi (`raw/`), `runs.csv`, dan catatan lingkungan (`session-*.json`) per sesi | Penyimpanan dan Repositori |
| `results/analisis/` | Keluaran analisis konfirmatori (`hasil-analisis.json`), eksploratori (`laporan-bab4.json`), dan gambar Bab 4 | Bab 4 |
| `results/equivalence/`, `results/equivalence-akhir/` | Pemeriksaan kesetaraan pada deployment (pilot dan akhir pengumpulan data) | Verifikasi Kesetaraan Konten |
| `results/build/next-build.log` | Keluaran `next build` yang menunjukkan status route | Verifikasi Kondisi Rendering |
| `analysis/hitung_ulang_metrik.py`, `results/analisis/hitung-ulang-metrik.*` | Hitung ulang TTFB, FCP, dan LCP dari stempel waktu mentah Chrome pada 78 laporan data utama; hasilnya sama dengan nilai Lighthouse setelah dibulatkan | Variabel dan Faktor Kontrol |
| `analysis/statistik_tambahan.py`, `analysis/analisis_revisi.py`, `analysis/uji_normalitas.py` | Revisi pascasidang pada data utama yang sama: TOST, bootstrap BCa, uji tanda, p75, Spearman, sensitivitas Δ, waktu respons server, payload, urutan aset, dan pemeriksaan transformasi normalitas | Analisis Tambahan; Bab 4 |
| `experiment/load-test.mjs`, `analysis/analisis_beban.py`, `results/load-test/` | Uji beban 1-100 pengguna bersamaan (seed 401) | Rancangan Uji Beban; Hasil Uji Beban |
| `experiment/cold-start.mjs`, `analysis/analisis_coldstart.py`, `results/cold-start/` | Uji cold start setelah jeda 1-30 menit (seed 501) | Rancangan Uji Cold Start; Hasil Uji Cold Start |
| `experiment/jalankan-jaringan.sh`, `analysis/analisis_jaringan.py`, `results/jaringan-*/` | Audit berpasangan pada tiga profil jaringan (seed 601-603) | Rancangan Variasi Kondisi Jaringan |
| `experiment/cek-*.mjs`, `results/cek-*/` | Pemeriksaan waktu tiba dokumen dan respons 103 Early Hints (seed 701-706) | Pemeriksaan Waktu Tiba Dokumen |
| `app/ssr-v/`, `app/ssg-v/`, `components/HalamanVarian.tsx`, `lib/varian.ts` | Lima varian halaman: `dasar` (markup sama dengan `/ssr` dan `/ssg`), `api-dekat`, `api-jauh`, `sedang` (594 elemen), `berat` (1.716 elemen); route `/ssr` dan `/ssg` tidak diubah | Rancangan Variasi Sumber Data dan Kompleksitas Halaman |
| `app/api/produk/`, `app/api/jauh/produk/`, `lib/api-produk.ts` | API data produk di `sin1` dan `iad1` (region per fungsi pada `vercel.json`) | Rancangan Variasi Sumber Data dan Kompleksitas Halaman |
| `experiment/jalankan-variasi.mjs`, `experiment/cek-waktu-server.mjs`, `analysis/analisis_variasi.py`, `results/variasi-*/`, `results/waktu-server-variasi/` | Sepuluh sesi audit berpasangan (lima varian x dua profil, seed 800-815) dan waktu sampai respons 200 per varian (seed 821-822) | Hasil Variasi Sumber Data dan Kompleksitas Halaman |

## Prasyarat

- Node.js 22.x (>= 22.19 untuk Lighthouse 13), npm
- Google Chrome
- Python 3.12 dengan paket pada `requirements.txt` (versi yang dipakai pada skripsi): `pip install -r requirements.txt`

```bash
npm install
npm run setup:experiment      # memasang lighthouse dan chrome-launcher di experiment/
```

## Menjalankan secara lokal

```bash
npm run build                 # keluaran build harus menunjukkan /ssr/[slug] = ƒ (Dynamic)
npm run start                 # dan /ssg/produk-xxx = ● (SSG)
```

Lalu buka `http://localhost:3000/ssr/produk-001` dan `http://localhost:3000/ssg/produk-001`.

## Deployment ke Vercel

1. Buka <https://vercel.com/new>, impor repositori ini dari GitHub, biarkan pengaturan bawaan Next.js.
2. Region fungsi otomatis `sin1` dari `vercel.json`; versi Node mengikuti `engines` (22.x).
3. Catat URL produksi, misalnya `https://skripsi-ssr-ssg.vercel.app`.

Alternatif CLI: `npx vercel login` lalu `npx vercel --prod`.

## Prosedur eksperimen (Bab 3)

Ganti `BASE` dengan URL produksi. Jalankan dari PC uji dengan koneksi kabel, aplikasi lain ditutup.

```bash
# 1. Verifikasi kesetaraan konten dan kondisi rendering
node experiment/check-equivalence.mjs --base-url BASE --out results/equivalence

# 2. Pilot: 12 pasangan (devtools) + 6 pasangan (simulate) untuk memeriksa peredaman
node experiment/run-audits.mjs --base-url BASE --mode pilot --pairs 12 --session pilot-devtools --seed 101
node experiment/run-audits.mjs --base-url BASE --mode pilot --pairs 6 --session pilot-simulate --seed 102 --throttling simulate

# 3. Kesetaraan jaringan, elemen LCP, dan screenshot dari satu pasangan pilot
node experiment/check-equivalence.mjs --base-url BASE --out results/equivalence \
     --lhr-ssr results/pilot-devtools/raw/pilot-devtools-b001-SSR.json.gz \
     --lhr-ssg results/pilot-devtools/raw/pilot-devtools-b001-SSG.json.gz
python analysis/compare_screenshots.py results/equivalence

# 4. Perencanaan jumlah pasangan dari pilot (Persamaan 3.4)
python analysis/analyze.py results/pilot-devtools/runs.csv --plan --out results/rencana

# 5. Pengumpulan utama: hasil perencanaan pilot = 39 pasangan, 13 per sesi, pada hari dan waktu
#    berbeda (pagi 08.00-10.00, siang 13.00-15.00, malam 20.00-22.00 WIB)
node experiment/run-audits.mjs --base-url BASE --mode main --pairs 13 --session main-1 --seed 201
node experiment/run-audits.mjs --base-url BASE --mode main --pairs 13 --session main-2 --seed 202
node experiment/run-audits.mjs --base-url BASE --mode main --pairs 13 --session main-3 --seed 203

# 6. Analisis konfirmatori
python analysis/analyze.py results/main-1/runs.csv results/main-2/runs.csv results/main-3/runs.csv \
       --mode main --expected-lcp "main.halaman > article > header.kepala > img.gambar-utama" \
       --out results/analisis

# 7. Pemeriksaan kesetaraan akhir dengan pasangan blok pertama sesi terakhir (main-2)
node experiment/check-equivalence.mjs --base-url BASE --out results/equivalence-akhir \
     --lhr-ssr results/main-2/raw/main-2-b001-SSR.json.gz \
     --lhr-ssg results/main-2/raw/main-2-b001-SSG.json.gz
python analysis/compare_screenshots.py results/equivalence-akhir

# 8. Analisis eksploratori dan gambar Bab 4 (membaca results/analisis/hasil-analisis.json)
python analysis/laporan_bab4.py --out results/analisis
```

Parameter bawaan runner: pemanasan 3 request per route per blok, jeda 10 detik antaraudit,
penghentian bila proporsi pasangan keluar melebihi 10% setelah 10 blok.

## Hasil pilot (2 November 2026, 00.54-01.13 WIB)

`BASE` = `https://skripsi-ssr-ssrg.vercel.app`. 12 pasangan `devtools` + 6 pasangan `simulate`, semua valid,
satu instans fungsi SSR (tanpa cold start), `benchmarkIndex` 2003-2058. Perencanaan
(`results/pilot-devtools/analisis/rencana-jumlah-pasangan.json`): deteksi Δ = 100 ms butuh 13 pasangan;
presisi untuk kesimpulan "dapat diabaikan" (selisih asumsi 50 ms) butuh 39 pasangan. **n = 39 (13 per sesi).**
Pada deployment, dokumen SSR dan SSG hanya berbeda 14 byte setelah kompresi; seluruh 11 request identik URL-nya.

## Data utama (2, 3, dan 6 November 2026)

| Sesi | Jendela | Waktu (WIB) | Seed | Pasangan valid |
|---|---|---|---|---|
| `main-1` | Pagi | 2 Nov, 09.01-09.16 | 201 | 13/13 |
| `main-3` | Malam | 3 Nov, 20.21-20.36 | 203 | 13/13 |
| `main-2` | Siang | 6 Nov, 14.20-14.35 | 202 | 13/13 |

Chrome 156.0.8078.80 dan Lighthouse 13.6.0 tidak berubah selama pengumpulan data. Seluruh audit SSR bernilai
`MISS` dan seluruh audit SSG bernilai `HIT` dengan stempel waktu build `2026-11-01T18:17:42.910Z`.

**Deployment.** Vercel membangun ulang aplikasi setiap kali komit diunggah. Pilot diukur pada deployment komit
`d80ece3`, sedangkan unggahan komit `417e5e6` memicu build baru yang diukur pada ketiga sesi utama. Kode aplikasi
kedua komit identik. Komit-komit setelah `417e5e6` hanya menambah data, skrip analisis, dan dokumentasi; folder
tersebut dikecualikan dari deployment melalui `.vercelignore`.

**Hasil konfirmatori** (Wilcoxon signed-rank, estimasi Hodges-Lehmann SSR - SSG, interval simultan 98,33%):
TTFB -2,5 ms [-9,5; 3,0], p_adj = 0,644; FCP -25,5 ms [-43,5; -11,0], p_adj = 0,0003;
LCP -33,5 ms [-71,5; -14,5], p_adj = 0,0001. Ketiganya dapat diabaikan secara praktis terhadap batas ±100 ms.

**Keluaran build.** `results/build/next-build.log` dibangkitkan ulang secara lokal dari kode yang identik dengan
`417e5e6`, karena keluaran build deployment tidak disimpan saat itu.

## Catatan temuan uji coba lokal

- **TTFB pada throttling `devtools`.** Latensi tiruan (`requestLatencyMs` 562,5 ms pada preset
  mobile) diterapkan Chrome 156 setelah header respons diterima (perilaku ini dapat berbeda pada
  versi Chrome lain), sehingga `timeToFirstByte` tidak memuat latensi tiruan, sedangkan FCP dan
  LCP terkena throttling. Nilai TTFB absolut karena itu tidak dibandingkan dengan ambang Core Web
  Vitals.
- **Koreksi 16 Desember 2026 (103 Early Hints).** Melalui HTTP/2, edge Vercel mengirim respons sela
  103 sekitar 30 ms setelah request, sebelum dokumen tersedia. Lighthouse 13.6.0 menghitung TTFB dan
  `server-response-time` dari `receiveHeadersStart`, yang pada Chrome 156 sama dengan waktu tiba
  respons 103. Karena itu kedua nilai tersebut **tidak** memuat waktu kerja server SSR. Waktu tiba
  dokumen 200 diukur terpisah dengan `experiment/cek-*.mjs`: SSR lebih lambat 20-40 ms.
- **Perbedaan bawaan dokumen.** DOM yang tampil identik dan screenshot identik per piksel, tetapi
  dokumen SSR membawa payload RSC dalam 11 tag `<script>` dan SSG dalam 13 tag (selisih 124 byte
  sebelum kompresi). Byte transfer dokumen SSR lebih besar (5.166 vs 4.303 byte secara lokal)
  karena dikirim secara streaming dengan header berbeda. Seluruh 10 subresource identik.
  Perbedaan ini merupakan bagian dari perlakuan, bukan perbedaan isi.
- **Mode tamu Chrome tidak dapat dipakai.** Dengan `--guest`, Lighthouse gagal dengan
  `Protocol error (Target.createTarget): Failed to open a new tab`, baik headless maupun tidak,
  karena profil tamu menolak pembuatan tab melalui DevTools Protocol. Runner memakai profil
  sementara baru yang kosong untuk setiap audit (bawaan chrome-launcher, dengan ekstensi, sinkronisasi,
  dan jaringan latar dinonaktifkan), yang memberikan keadaan bersih setara atau lebih ketat.
- Data uji coba lokal (`results/smoke-*`) bukan data penelitian dan tidak disertakan di Git.

## Revisi pascasidang (15-17 Desember 2026)

Semua pengujian di bawah memakai URL yang sama. Pengujian 15-16 Desember memakai deployment dari
komit `17786b9`; variasi sumber data dan kompleksitas halaman (17 Desember) memakai deployment dari
komit `5c88687`, yang menambah route varian dan API tanpa mengubah route `/ssr` dan `/ssg`. Skrip `experiment/` mengirim request ke
situs live; skrip `analysis/` hanya membaca berkas di `results/` sehingga dapat dijalankan tanpa
internet.

```bash
# Pengujian (mengirim request ke situs; jangan dijalankan bersamaan)
node experiment/load-test.mjs --levels 1,10,25,50,100 --n 600 --rounds 3 --seed 401
node experiment/cold-start.mjs --gaps 1,5,10,15,30 --reps 3 --seed 501
#   dilanjutkan setelah terhenti pada probe 9 (jadwal dan urutan sama, seed sama):
node experiment/cold-start.mjs --gaps 1,5,10,15,30 --reps 3 --seed 501 --mulai 10 \
     --lanjutan coldstart-2026-12-15T11-30-58
CHROME_PATH=<chrome.exe Chrome for Testing 156> bash experiment/jalankan-jaringan.sh
node experiment/cek-http2.mjs --n 30 --seed 701
node experiment/cek-http2.mjs --n 30 --seed 702 --kondisi h2-hangat --header chrome --out cek-http2-header
node experiment/cek-http2.mjs --n 30 --seed 703 --kondisi h2-hangat --out cek-http2-polos
node experiment/cek-lighthouse-provided.mjs --n 15 --seed 704 --chrome-path <chrome.exe>
node experiment/cek-early-hints.mjs --n 20 --seed 705 --chrome-path <chrome.exe>
node experiment/cek-cdp-timing.mjs --n 10 --seed 706 --chrome-path <chrome.exe>
node experiment/cek-103.mjs            # menampilkan isi respons sela 103 melalui HTTP/1.1 dan HTTP/2
# Variasi sumber data dan kompleksitas: waktu sampai respons 200, sepuluh sesi Lighthouse, lalu
# waktu sampai respons 200 lagi (sekitar 3 jam; urutan sesi di results/variasi-urutan-sesi.json)
CHROME_PATH=<chrome.exe Chrome for Testing 156> node experiment/jalankan-variasi.mjs \
     --base-url https://skripsi-ssr-ssrg.vercel.app

# Analisis (dapat diulang tanpa internet; hasilnya identik dengan berkas di results/)
pip install -r requirements.txt
python analysis/hitung_ulang_metrik.py
python analysis/statistik_tambahan.py
python analysis/analisis_revisi.py
python analysis/uji_normalitas.py
python analysis/analisis_beban.py results/load-test/utama-2026-12-15T11-19-22
python analysis/analisis_coldstart.py results/cold-start/coldstart-2026-12-15T11-30-58 \
       results/cold-start/coldstart-2026-12-16T04-54-04
python analysis/analisis_jaringan.py results/jaringan-cepat results/jaringan-bawaan results/jaringan-lambat
python analysis/analisis_variasi.py
```

Hasil gabungan 15 probe cold start disimpan pada
`results/cold-start/coldstart-2026-12-16T04-54-04/analisis/`. Folder `results/load-test/pilot-*`
berisi uji coba alat sebelum uji beban utama. Keaslian berkas dapat diperiksa dengan
`sha256sum <berkas>` (atau `Get-FileHash <berkas>` di PowerShell) terhadap hash pada lampiran skripsi.
