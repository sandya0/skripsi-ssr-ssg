import { layaniProduk } from '@/lib/api-produk';

// API yang sama, dijalankan pada iad1 (Washington, D.C.) melalui pengaturan "functions"
// di vercel.json. iad1 adalah region bawaan Vercel untuk project baru.
export const dynamic = 'force-dynamic';

export async function GET(_request: Request, { params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return layaniProduk(slug);
}
