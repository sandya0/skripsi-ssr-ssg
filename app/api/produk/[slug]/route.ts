import { layaniProduk } from '@/lib/api-produk';

// API pada region yang sama dengan halaman (sin1, Singapura).
export const dynamic = 'force-dynamic';

export async function GET(_request: Request, { params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return layaniProduk(slug);
}
