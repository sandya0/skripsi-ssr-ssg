import { notFound } from 'next/navigation';
import HalamanVarian from '@/components/HalamanVarian';
import { varianSah } from '@/lib/varian';

// Varian kondisi SSR (revisi pascasidang): dirender pada setiap request.
export const dynamic = 'force-dynamic';

export default async function Page({ params }: { params: Promise<{ varian: string; slug: string }> }) {
  const { varian, slug } = await params;
  if (!varianSah(varian)) notFound();
  return <HalamanVarian varian={varian} slug={slug} awalan="/ssr-v" />;
}
