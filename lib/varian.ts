import { ambilProduk, type Produk, type Ulasan } from '@/lib/data';

// Variasi sumber data dan kompleksitas halaman (revisi pascasidang, 17 Desember 2026).
// Setiap varian mengubah satu faktor terhadap varian "dasar", yang isinya sama dengan
// halaman data utama (/ssr/produk-001 dan /ssg/produk-001):
//   sumber data : dasar (berkas lokal di dalam function), api-dekat (API pada region
//                 yang sama, sin1 Singapura), api-jauh (API pada iad1 Washington, D.C.,
//                 region bawaan Vercel untuk project baru)
//   kompleksitas: dasar (112 elemen DOM), sedang (594 elemen, median halaman mobile),
//                 berat (1.716 elemen, persentil ke-90 halaman mobile) menurut
//                 HTTP Archive Web Almanac 2024, bab Markup.
export const DAFTAR_VARIAN = ['dasar', 'api-dekat', 'api-jauh', 'sedang', 'berat'] as const;
export type Varian = (typeof DAFTAR_VARIAN)[number];

export function varianSah(nilai: string): nilai is Varian {
  return (DAFTAR_VARIAN as readonly string[]).includes(nilai);
}

// Jumlah ulasan dan kartu produk terkait yang ditampilkan. Satu ulasan menambah 3 elemen
// (li, strong, p) dan satu kartu menambah 4 elemen (li, a, span, span), sehingga jumlah
// elemen hanya bertambah pada dua daftar tersebut; struktur halaman lainnya tetap.
const UKURAN: Record<Varian, { ulasan: number; terkait: number }> = {
  dasar: { ulasan: 6, terkait: 8 },
  'api-dekat': { ulasan: 6, terkait: 8 },
  'api-jauh': { ulasan: 6, terkait: 8 },
  sedang: { ulasan: 99, terkait: 59 },
  berat: { ulasan: 473, terkait: 59 },
};

const JALUR_API: Partial<Record<Varian, string>> = {
  'api-dekat': '/api/produk',
  'api-jauh': '/api/jauh/produk',
};

// Ulasan tambahan dibangkitkan dengan generator dan daftar kata yang sama seperti
// scripts/generate-data.mjs, dengan seed sendiri, sehingga selalu identik.
const SEED_KOMPLEKSITAS = 20261217;
const NAMA = ['Andi', 'Bunga', 'Citra', 'Dimas', 'Eka', 'Fajar', 'Gita', 'Hendra', 'Indah', 'Joko', 'Kirana', 'Lukas'];
const ISI_ULASAN = [
  'Kualitasnya sesuai deskripsi dan pengiriman cepat.',
  'Bahannya terasa kokoh, sepadan dengan harganya.',
  'Warnanya sedikit berbeda dari foto, tetapi tetap bagus.',
  'Mudah dirakit dan petunjuknya jelas.',
  'Sudah dipakai dua bulan dan masih seperti baru.',
  'Ukurannya pas untuk ruangan saya yang tidak terlalu besar.',
  'Pelayanan penjual ramah dan responsif.',
  'Akan membeli lagi untuk kebutuhan kantor.',
];

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export type KartuTerkait = { slug: string; nama: string; harga: number };

export type DataVarian = {
  produk: Produk;
  ulasan: Ulasan[];
  terkait: KartuTerkait[];
  // Lama pengambilan data di server dalam milidetik: membaca berkas lokal, atau request
  // ke API. Pada SSR diukur setiap request; pada SSG hanya sekali saat build.
  durasiData: string;
  // Asal data: "lokal", atau region tempat API dijalankan (VERCEL_REGION milik API).
  sumber: string;
  // Pengenal instans function API (36 karakter), atau "-" bila data dibaca dari berkas lokal.
  instansApi: string;
};

function alamatApi(): string {
  const dariEnv = process.env.API_BASE_URL;
  if (dariEnv) return dariEnv.replace(/\/$/, '');
  const produksi = process.env.VERCEL_PROJECT_PRODUCTION_URL;
  if (produksi) return `https://${produksi}`;
  throw new Error('API_BASE_URL atau VERCEL_PROJECT_PRODUCTION_URL wajib ada untuk varian API.');
}

function perluasUlasan(produk: Produk, jumlah: number): Ulasan[] {
  if (jumlah <= produk.ulasan.length) return produk.ulasan.slice(0, jumlah);
  const acak = mulberry32(SEED_KOMPLEKSITAS + Number(produk.slug.slice(-3)));
  const tambahan = Array.from({ length: jumlah - produk.ulasan.length }, () => ({
    nama: NAMA[Math.floor(acak() * NAMA.length)],
    bintang: 3 + Math.floor(acak() * 3),
    isi: ISI_ULASAN[Math.floor(acak() * ISI_ULASAN.length)],
  }));
  return [...produk.ulasan, ...tambahan];
}

export async function ambilDataVarian(
  varian: Varian,
  slug: string,
  mode: 'ssr' | 'ssg',
): Promise<DataVarian | null> {
  const ukuran = UKURAN[varian];
  const jalur = JALUR_API[varian];
  const mulai = performance.now();

  let produk: Produk;
  let terkait: KartuTerkait[];
  let sumber = 'lokal';
  let instansApi = '-';
  if (jalur) {
    // SSR mengambil data pada setiap request; SSG hanya saat build.
    const respons = await fetch(`${alamatApi()}${jalur}/${slug}`, {
      cache: mode === 'ssr' ? 'no-store' : 'force-cache',
    });
    if (respons.status === 404) return null;
    if (!respons.ok) throw new Error(`API ${jalur}/${slug} mengembalikan status ${respons.status}`);
    const isi = (await respons.json()) as {
      produk: Produk;
      terkait: KartuTerkait[];
      region: string;
      instans: string;
    };
    produk = isi.produk;
    terkait = isi.terkait;
    sumber = isi.region;
    instansApi = isi.instans;
  } else {
    const data = await ambilProduk(slug);
    if (!data) return null;
    produk = data.produk;
    terkait = data.terkait.map(({ slug: s, nama, harga }) => ({ slug: s, nama, harga }));
    if (ukuran.terkait > terkait.length) {
      // Kartu tambahan: produk lain dalam urutan slug, tanpa duplikasi.
      const semua = await ambilSemuaKartu();
      const sudah = new Set([produk.slug, ...terkait.map((t) => t.slug)]);
      for (const kartu of semua) {
        if (terkait.length >= ukuran.terkait) break;
        if (!sudah.has(kartu.slug)) terkait.push(kartu);
      }
    }
  }
  const durasiData = (performance.now() - mulai).toFixed(1).padStart(7, '0');

  return {
    produk,
    ulasan: perluasUlasan(produk, ukuran.ulasan),
    terkait: terkait.slice(0, ukuran.terkait),
    durasiData,
    sumber,
    instansApi,
  };
}

async function ambilSemuaKartu(): Promise<KartuTerkait[]> {
  const { readFile } = await import('node:fs/promises');
  const path = await import('node:path');
  const isi = await readFile(path.join(process.cwd(), 'data', 'snapshot.json'), 'utf8');
  const snapshot = JSON.parse(isi) as { produk: Produk[] };
  return snapshot.produk.map(({ slug, nama, harga }) => ({ slug, nama, harga }));
}
