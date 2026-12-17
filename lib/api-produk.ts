import { ambilProduk } from '@/lib/data';
import { PENGENAL_INSTANS } from '@/lib/instance';

// API data produk untuk varian sumber data (revisi pascasidang). Isinya sama dengan
// berkas lokal; yang berbeda hanya lokasi pengambilannya. Respons memuat region tempat
// function API dijalankan (VERCEL_REGION) sebagai bukti lokasi, serta pengenal instansnya
// untuk mendeteksi cold start API.
export async function layaniProduk(slug: string): Promise<Response> {
  const data = await ambilProduk(slug);
  if (!data) return Response.json({ galat: 'produk tidak ditemukan' }, { status: 404 });
  return Response.json(
    {
      produk: data.produk,
      terkait: data.terkait.map(({ slug: s, nama, harga }) => ({ slug: s, nama, harga })),
      region: process.env.VERCEL_REGION ?? 'lokal',
      instans: PENGENAL_INSTANS,
    },
    { headers: { 'cache-control': 'no-store' } },
  );
}
