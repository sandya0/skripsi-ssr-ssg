import { notFound } from 'next/navigation';
import HalamanVarian from '@/components/HalamanVarian';
import { ambilDaftarSlug } from '@/lib/data';
import { DAFTAR_VARIAN, varianSah } from '@/lib/varian';

// Varian kondisi SSG (revisi pascasidang): seluruh varian dan slug diprarender saat build.
export const dynamic = 'force-static';
export const dynamicParams = false;

export async function generateStaticParams() {
  const daftarSlug = await ambilDaftarSlug();
  return DAFTAR_VARIAN.flatMap((varian) => daftarSlug.map((slug) => ({ varian, slug })));
}

export default async function Page({ params }: { params: Promise<{ varian: string; slug: string }> }) {
  const { varian, slug } = await params;
  if (!varianSah(varian)) notFound();
  return <HalamanVarian varian={varian} slug={slug} awalan="/ssg-v" />;
}
