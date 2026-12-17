import Link from 'next/link';
import { notFound } from 'next/navigation';
import { PENGENAL_INSTANS } from '@/lib/instance';
import { ambilDataVarian, type Varian } from '@/lib/varian';
import TombolSimpan from './TombolSimpan';

const rupiah = new Intl.NumberFormat('id-ID', {
  style: 'currency',
  currency: 'IDR',
  maximumFractionDigits: 0,
});

type Props = {
  varian: Varian;
  slug: string;
  // Panjang '/ssr-v' dan '/ssg-v' sama sehingga ukuran HTML kedua kondisi tetap setara.
  awalan: '/ssr-v' | '/ssg-v';
};

// Markup sama dengan components/HalamanUji.tsx (halaman data utama). Yang berbeda hanya
// asal data, jumlah ulasan dan kartu produk terkait (menurut varian), serta tiga atribut
// probe tambahan: lama pengambilan data, asal data, dan instans function API.
export default async function HalamanVarian({ varian, slug, awalan }: Props) {
  const data = await ambilDataVarian(varian, slug, awalan === '/ssr-v' ? 'ssr' : 'ssg');
  if (!data) notFound();
  const { produk, ulasan, terkait } = data;

  const waktuRender = new Date().toISOString();
  console.log(
    JSON.stringify({
      event: 'render',
      route: `${awalan}/${varian}/${slug}`,
      waktuRender,
      instans: PENGENAL_INSTANS,
      durasiData: data.durasiData,
      sumber: data.sumber,
    }),
  );

  return (
    <main className="halaman">
      <nav className="remah" aria-label="Navigasi">
        <a href="/">Katalog</a> / <span>{produk.kategori}</span>
      </nav>

      <article>
        <header className="kepala">
          <img
            className="gambar-utama"
            src={produk.gambar}
            alt={produk.nama}
            width={1200}
            height={675}
            fetchPriority="high"
          />
          <div className="ringkasan">
            <p className="kategori">{produk.kategori}</p>
            <h1>{produk.nama}</h1>
            <p className="harga">{rupiah.format(produk.harga)}</p>
            <p className="rating">
              Rating {produk.rating.toFixed(1)} dari 5 ({produk.jumlahUlasan} ulasan)
            </p>
            <TombolSimpan />
          </div>
        </header>

        <section>
          <h2>Deskripsi</h2>
          {produk.deskripsi.map((paragraf, i) => (
            <p key={i}>{paragraf}</p>
          ))}
        </section>

        <section>
          <h2>Spesifikasi</h2>
          <table className="spesifikasi">
            <tbody>
              {produk.spesifikasi.map(([kunci, nilai]) => (
                <tr key={kunci}>
                  <th scope="row">{kunci}</th>
                  <td>{nilai}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section>
          <h2>Ulasan Pembeli</h2>
          <ul className="ulasan">
            {ulasan.map((u, i) => (
              <li key={i}>
                <strong>{u.nama}</strong> &middot; {u.bintang}/5
                <p>{u.isi}</p>
              </li>
            ))}
          </ul>
        </section>
      </article>

      <section className="terkait">
        <h2>Produk Terkait</h2>
        <ul className="kartu">
          {terkait.map((t) => (
            <li key={t.slug}>
              {/* prefetch dimatikan agar tidak ada request tambahan setelah halaman dimuat. */}
              <Link href={`${awalan}/${varian}/${t.slug}`} prefetch={false}>
                <span className="nama-kartu">{t.nama}</span>
                <span className="harga-kartu">{rupiah.format(t.harga)}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <div
        hidden
        data-rendered-at={waktuRender}
        data-instance={PENGENAL_INSTANS}
        data-durasi-data={data.durasiData}
        data-sumber={data.sumber}
        data-instans-api={data.instansApi}
      />
    </main>
  );
}
