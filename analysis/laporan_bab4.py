"""Tabel, gambar, dan analisis pelengkap untuk Bab 4.

Skrip ini TIDAK menggantikan analysis/analyze.py. Analisis konfirmatori tetap berasal dari
analyze.py, yang ditetapkan sebelum pengumpulan data dan tidak diubah. Skrip ini ditulis setelah
data utama terkumpul, sehingga semua hasil tambahannya bersifat eksploratori:
  - perbandingan antarsesi,
  - estimasi yang disesuaikan untuk urutan (karena urutan blok antarsesi tidak independen),
  - waktu jaringan dokumen, CSS, dan gambar utama dari laporan Lighthouse mentah.
Gambar yang dijanjikan Bab 3 (histogram, boxplot, Q-Q, selisih menurut urutan blok) juga dibuat di sini.

Pemakaian (dari akar repositori):
  python analysis/laporan_bab4.py --out results/analisis
"""
import argparse
import glob
import gzip
import json
import math
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter, MultipleLocator
from scipy import stats

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze as A  # noqa: E402

ELEMEN_LCP = "main.halaman > article > header.kepala > img.gambar-utama"
# Urutan kronologis pelaksanaan: main-3 dijalankan sebelum main-2.
SESI = [("main-1", "pagi", "2 Nov"), ("main-3", "malam", "3 Nov"), ("main-2", "siang", "6 Nov")]
NAMA = {"ttfb": "TTFB", "fcp": "FCP", "lcp": "LCP"}

WARNA_SSR, WARNA_SSG = "#2a78d6", "#eb6834"
TINTA, TINTA_2, GARIS, PITA = "#0b0b0b", "#52514e", "#deddd8", "#f3f2ee"


def angka(x, n=1):
    """Format Indonesia: koma desimal dan titik ribuan."""
    s = f"{abs(x):,.{n}f}".replace(",", "#").replace(".", ",").replace("#", ".")
    return ("−" if x < 0 and float(f"{abs(x):.{n}f}") != 0 else "") + s


def tex(x, n=1):
    """Format angka untuk mode matematika LaTeX."""
    return "$" + angka(x, n).replace("−", "-").replace(",", "{,}") + "$"


def t_selang(d, tingkat):
    return A.selang_t(pd.Series(d), tingkat)


def selisih(lebar, m):
    return (lebar[f"{m}_SSR"] - lebar[f"{m}_SSG"]).to_numpy(dtype=float)


def per_sesi(lebar):
    hasil = {}
    for sesi, label, _ in SESI:
        g = lebar[lebar["sesi"] == sesi]
        hasil[sesi] = {"waktu": label}
        for m in A.METRIK:
            d = selisih(g, m)
            cs = A.selang_hodges_lehmann(d, 1 - A.ALPHA_BINTANG)
            hasil[sesi][m] = {
                "n": int(len(d)),
                "median_selisih": float(np.median(d)),
                "rerata_selisih": float(d.mean()),
                "sd_selisih": float(d.std(ddof=1)),
                "hl": float(np.median(A.walsh(d))),
                "ci95": A.selang_hodges_lehmann(d, 0.95),
                "ci_simultan": cs,
                "negatif": int((d < 0).sum()),
                "relevansi": A.relevansi(cs[0], cs[1], 100.0),
            }
    return hasil


def antarsesi(lebar):
    hasil = {}
    for m in A.METRIK:
        kelompok = [selisih(lebar[lebar["sesi"] == s], m) for s, _, _ in SESI]
        rerata = np.array([k.mean() for k in kelompok])
        h = stats.kruskal(*kelompok)
        se = rerata.std(ddof=1) / math.sqrt(3)
        t = stats.t.ppf(0.975, 2)
        hasil[m] = {
            "kruskal_h": float(h.statistic),
            "kruskal_p": float(h.pvalue),
            "kruskal_p_bonferroni": min(1.0, float(h.pvalue) * 3),
            "rerata_per_sesi": {s: float(r) for (s, _, _), r in zip(SESI, rerata)},
            "ci95_tiga_sesi_sebagai_unit": [float(rerata.mean() - t * se), float(rerata.mean() + t * se)],
        }
    return hasil


def regresi_urutan(d, o):
    """Intersep dan koefisien regresi D = tau + gamma * O beserta interval untuk tau."""
    X = np.column_stack([np.ones_like(o), o])
    b, *_ = np.linalg.lstsq(X, d, rcond=None)
    sisa = d - X @ b
    dof = len(d) - 2
    se = math.sqrt((np.linalg.inv(X.T @ X) * (sisa @ sisa) / dof)[0, 0])
    a = lambda tk: stats.t.ppf(1 - (1 - tk) / 2, dof)
    return b, [float(b[0] - a(0.95) * se), float(b[0] + a(0.95) * se)],         [float(b[0] - a(1 - A.ALPHA_BINTANG) * se), float(b[0] + a(1 - A.ALPHA_BINTANG) * se)]


def urutan(lebar):
    """Estimasi setara urutan: intersep regresi D = tau + gamma * O, dengan O = +1 (SSR dahulu) atau -1."""
    hasil = {}
    o = np.where(lebar["urutan"] == "SSR>SSG", 1.0, -1.0)
    for m in A.METRIK:
        d = selisih(lebar, m)
        b, ci95, cisim = regresi_urutan(d, o)
        q1, q3 = np.percentile(d, [25, 75])
        dalam = (d >= q1 - 3 * (q3 - q1)) & (d <= q3 + 3 * (q3 - q1))
        b2, _, cisim2 = regresi_urutan(d[dalam], o[dalam])
        ssr, ssg = d[o > 0], d[o < 0]
        hasil[m] = {
            "n_ssr_dahulu": int(len(ssr)),
            "n_ssg_dahulu": int(len(ssg)),
            "median_ssr_dahulu": float(np.median(ssr)),
            "median_ssg_dahulu": float(np.median(ssg)),
            "rerata_ssr_dahulu": float(ssr.mean()),
            "rerata_ssg_dahulu": float(ssg.mean()),
            "mann_whitney_p": float(stats.mannwhitneyu(ssr, ssg).pvalue),
            "tau_setara_urutan": float(b[0]),
            "gamma_efek_urutan": float(b[1]),
            "ci95_tau": ci95,
            "ci_simultan_tau": cisim,
            "tau_tanpa_far_out": float(b2[0]),
            "ci_simultan_tau_tanpa_far_out": cisim2,
            "spearman_blok_vs_selisih": float(stats.spearmanr(lebar["blok"], d).statistic),
        }
    return hasil


def jaringan(folder_hasil):
    """Waktu jaringan dokumen, CSS, dan gambar utama dari audit network-requests (deskriptif)."""
    baris = []
    for sesi, _, _ in SESI:
        for berkas in sorted(glob.glob(os.path.join(folder_hasil, sesi, "raw", "*.json.gz"))):
            cocok = re.search(r"b(\d+)-(SSR|SSG)", berkas)
            with gzip.open(berkas) as f:
                butir = json.load(f)["audits"]["network-requests"]["details"]["items"]
            dok = next(i for i in butir if i.get("resourceType") == "Document")
            css = next(i for i in butir if i.get("resourceType") == "Stylesheet")
            gbr = next(i for i in butir if i.get("resourceType") == "Image")
            baris.append({
                "sesi": sesi, "blok": int(cocok[1]), "kondisi": cocok[2],
                "dokumen_selesai": dok["networkEndTime"],
                "css_selesai": css["networkEndTime"],
                "gambar_mulai": gbr["networkRequestTime"],
                "gambar_durasi": gbr["networkEndTime"] - gbr["networkRequestTime"],
                "gambar_selesai": gbr["networkEndTime"],
                "gambar_byte": gbr["transferSize"],
                "total_byte": sum(i["transferSize"] for i in butir),
            })
    df = pd.DataFrame(baris)
    lebar = df.pivot_table(index=["sesi", "blok"], columns="kondisi",
                           values=[c for c in df.columns if c not in ("sesi", "blok", "kondisi")])
    hasil = {}
    for kolom in lebar.columns.levels[0]:
        d = lebar[kolom]["SSR"] - lebar[kolom]["SSG"]
        hasil[kolom] = {
            "median_ssr": float(lebar[kolom]["SSR"].median()),
            "median_ssg": float(lebar[kolom]["SSG"].median()),
            "median_selisih": float(d.median()),
            "rerata_selisih": float(d.mean()),
            "per_sesi_median": {s: float(d.loc[s].median()) for s, _, _ in SESI},
        }
    return hasil


def gaya():
    plt.rcParams.update({
        "font.size": 8.5, "axes.titlesize": 9.5, "axes.titleweight": "bold", "axes.labelsize": 8.5,
        "axes.edgecolor": "#9b9a95", "axes.linewidth": 0.6, "axes.grid": True, "grid.color": GARIS,
        "grid.linewidth": 0.5, "axes.axisbelow": True, "axes.spines.top": False, "axes.spines.right": False,
        "xtick.color": TINTA_2, "ytick.color": TINTA_2, "xtick.major.size": 0, "ytick.major.size": 0,
        "axes.labelcolor": TINTA_2, "text.color": TINTA, "figure.dpi": 100, "savefig.dpi": 300,
        "axes.titlecolor": TINTA, "legend.frameon": False, "savefig.facecolor": "white",
    })


FMT = FuncFormatter(lambda v, _: angka(v, 0))


def batas_praktis(ax, sumbu="y", z=1):
    garis = ax.axhline if sumbu == "y" else ax.axvline
    garis(0, color=TINTA, lw=0.8, zorder=z)
    for v in (-100, 100):
        garis(v, color=TINTA, lw=0.8, ls=(0, (4, 3)), zorder=z)


def gambar_boxplot(lebar, keluar):
    fig, sumbu = plt.subplots(1, 3, figsize=(6.5, 3.1))
    rng = np.random.default_rng(20261106)
    for ax, m in zip(sumbu, A.METRIK):
        for pos, k, warna in ((1, "SSR", WARNA_SSR), (2.3, "SSG", WARNA_SSG)):
            x = lebar[f"{m}_{k}"].to_numpy(dtype=float)
            ax.boxplot(x, positions=[pos], widths=0.56, showfliers=False, whis=1.5,
                       medianprops=dict(color=warna, lw=2), boxprops=dict(color=warna, lw=0.9),
                       whiskerprops=dict(color=warna, lw=0.9), capprops=dict(color=warna, lw=0.9))
            ax.scatter(pos + rng.uniform(-0.17, 0.17, len(x)), x, s=9, color=warna, alpha=0.55,
                       edgecolors="white", linewidths=0.25, zorder=3)
            ax.annotate(angka(np.median(x), 0), (pos + 0.31, np.median(x)), va="center", fontsize=7.5,
                        color=TINTA, xytext=(2, 0), textcoords="offset points")
        ax.set_title(NAMA[m])
        ax.set_xticks([1, 2.3], ["SSR", "SSG"])
        ax.set_xlim(0.5, 3.3)
        ax.grid(axis="x", visible=False)
        ax.yaxis.set_major_formatter(FMT)
        ax.set_ylabel("Waktu (ms)")
    fig.tight_layout(w_pad=1.2)
    fig.savefig(os.path.join(keluar, "bab4-boxplot.png"))
    plt.close(fig)


def gambar_histogram(lebar, keluar):
    fig, sumbu = plt.subplots(1, 3, figsize=(6.5, 2.5), sharey=True, sharex=True)
    tepi = np.arange(-300, 301, 20)
    for ax, m in zip(sumbu, A.METRIK):
        ax.hist(selisih(lebar, m), bins=tepi, color=TINTA_2, edgecolor="white", linewidth=0.6, zorder=2)
        batas_praktis(ax, "x", z=3)
        ax.set_title(NAMA[m])
        ax.set_xlabel("SSR − SSG (ms)")
        ax.set_xticks([-100, 0, 100])
        ax.set_xlim(-300, 300)
        ax.xaxis.set_major_formatter(FMT)
        ax.grid(axis="x", visible=False)
    sumbu[0].set_ylabel("Jumlah pasangan")
    sumbu[0].yaxis.set_major_locator(MultipleLocator(5))
    fig.tight_layout(w_pad=1.0)
    fig.savefig(os.path.join(keluar, "bab4-histogram.png"))
    plt.close(fig)


def gambar_qq(lebar, keluar):
    fig, sumbu = plt.subplots(1, 3, figsize=(6.5, 2.6))
    for ax, m in zip(sumbu, A.METRIK):
        d = selisih(lebar, m)
        (osm, osr), (kemiringan, potong, _) = stats.probplot(d, dist="norm")
        ax.plot(osm, kemiringan * osm + potong, color=TINTA_2, lw=1)
        ax.scatter(osm, osr, s=13, color=TINTA, alpha=0.75, edgecolors="white", linewidths=0.3, zorder=3)
        p = stats.shapiro(d).pvalue
        ax.set_title(NAMA[m])
        ax.text(0.04, 0.95, "Shapiro–Wilk p < 0,001", transform=ax.transAxes, va="top", fontsize=7.5, color=TINTA_2)
        assert p < 0.001
        ax.set_xlabel("Kuantil teoretis")
        ax.yaxis.set_major_formatter(FMT)
    sumbu[0].set_ylabel("Selisih SSR − SSG (ms)")
    fig.tight_layout(w_pad=1.0)
    fig.savefig(os.path.join(keluar, "bab4-qq.png"))
    plt.close(fig)


def gambar_urutan(lebar, keluar):
    fig, sumbu = plt.subplots(3, 1, figsize=(6.5, 5.1), sharex=True, sharey=True)
    data = pd.concat([lebar[lebar["sesi"] == s].sort_values("blok") for s, _, _ in SESI], ignore_index=True)
    x = np.arange(1, len(data) + 1)
    for ax, m in zip(sumbu, A.METRIK):
        d = selisih(data, m)
        for i, (s, label, tgl) in enumerate(SESI):
            kiri, kanan = 13 * i + 0.5, 13 * (i + 1) + 0.5
            if i % 2 == 0:
                ax.axvspan(kiri, kanan, color=PITA, zorder=0, lw=0)
            if ax is sumbu[0]:
                ax.text((kiri + kanan) / 2, 312, f"{s} ({label}, {tgl})", ha="center", va="bottom",
                        fontsize=7.8, color=TINTA)
        batas_praktis(ax)
        dahulu = (data["urutan"] == "SSR>SSG").to_numpy()
        ax.plot(x, d, color=GARIS, lw=0.7, zorder=2)
        ax.scatter(x[dahulu], d[dahulu], s=20, marker="o", color=TINTA, edgecolors="white", linewidths=0.4,
                   zorder=3, label="SSR lebih dahulu")
        ax.scatter(x[~dahulu], d[~dahulu], s=26, marker="^", facecolors="white", edgecolors=TINTA, linewidths=0.9,
                   zorder=3, label="SSG lebih dahulu")
        ax.set_ylim(-300, 300)
        ax.set_yticks([-200, -100, 0, 100, 200])
        ax.yaxis.set_major_formatter(FMT)
        ax.set_ylabel(f"{NAMA[m]}: SSR − SSG (ms)")
        ax.set_xlim(0.5, 39.5)
        ax.set_xticks([1, 7, 13, 20, 26, 33, 39])
        ax.grid(axis="x", visible=False)
    sumbu[2].set_xlabel("Pasangan ke- (kronologis)")
    pegangan, label = sumbu[2].get_legend_handles_labels()
    fig.legend(pegangan, label, loc="lower center", ncol=2, fontsize=8, handletextpad=0.2, columnspacing=1.6)
    fig.tight_layout(h_pad=0.6, rect=(0, 0.035, 1, 1))
    fig.savefig(os.path.join(keluar, "bab4-selisih-urutan.png"))
    plt.close(fig)


def gambar_interval(konfirmatori, sesi, keluar):
    fig, sumbu = plt.subplots(1, 3, figsize=(6.5, 2.75), sharey=True, sharex=True)
    baris = [("Gabungan (n = 39)", None)] + [(f"{s} ({lbl})", s) for s, lbl, _ in SESI]
    y = np.arange(len(baris))[::-1]
    for ax, m in zip(sumbu, A.METRIK):
        ax.axvspan(-100, 100, color=PITA, zorder=0, lw=0)
        batas_praktis(ax, "x")
        for yi, (_, s) in zip(y, baris):
            if s is None:
                u = konfirmatori["uji"][m]
                est, c95, csim = u["estimasi_selisih_ms"], u["ci95"], u["ci_simultan_98.33"]
                warna, tebal = TINTA, 2.4
            else:
                u = sesi[s][m]
                est, c95, csim = u["hl"], u["ci95"], u["ci_simultan"]
                warna, tebal = TINTA_2, 1.7
            ax.plot(csim, [yi, yi], color=warna, lw=0.9, zorder=3, solid_capstyle="butt")
            ax.plot(c95, [yi, yi], color=warna, lw=tebal, zorder=4, solid_capstyle="butt")
            ax.scatter([est], [yi], s=30 if s is None else 20, color=warna, edgecolors="white", linewidths=0.6, zorder=5)
            if s is None:
                ax.annotate(angka(est, 1), (est, yi), xytext=(0, 6), textcoords="offset points", ha="center",
                            fontsize=7.5, color=TINTA, zorder=6,
                            bbox=dict(facecolor=PITA, edgecolor="none", pad=0.6))
        ax.set_title(NAMA[m])
        ax.set_xlim(-160, 140)
        ax.set_xticks([-100, 0, 100])
        ax.xaxis.set_major_formatter(FMT)
        ax.set_xlabel("SSR − SSG (ms)")
        ax.grid(visible=False)
        ax.set_ylim(-0.6, len(baris) - 0.35)
    sumbu[0].set_yticks(y, [b[0] for b in baris])
    sumbu[0].tick_params(axis="y", colors=TINTA)
    fig.tight_layout(w_pad=0.8)
    fig.savefig(os.path.join(keluar, "bab4-interval.png"))
    plt.close(fig)


def cetak_tabel(konfirmatori, sesi, jar):
    print("\n% --- deskriptif")
    for m in A.METRIK:
        for k in ("SSR", "SSG"):
            x = konfirmatori["deskriptif"][m][k]
            print(f"{NAMA[m]} & {k} & {tex(x['median'],0)} & {tex(x['iqr'],1)} & {tex(x['rerata'],1)} & "
                  f"{tex(x['sd'],1)} & {tex(x['cv_persen'],1)} \\\\")
    print("\n% --- uji")
    for m in A.METRIK:
        u = konfirmatori["uji"][m]
        print(f"{NAMA[m]} & {u['shapiro_p']:.2e} & p={u['p']:.5f} padj={u['p_bonferroni']:.5f} & {tex(u['estimasi_selisih_ms'],1)} & "
              f"{tex(u['selisih_relatif_persen'],1)} & r={u['ukuran_efek']['rank_biserial']:.3f} & "
              f"[{tex(u['ci95'][0],1)}; {tex(u['ci95'][1],1)}] & [{tex(u['ci_simultan_98.33'][0],1)}; {tex(u['ci_simultan_98.33'][1],1)}] & {u['relevansi_praktis']} \\\\")
    print("\n% --- per sesi")
    for s, lbl, _ in SESI:
        for m in A.METRIK:
            u = sesi[s][m]
            print(f"{s} & {NAMA[m]} & {tex(u['median_selisih'],1)} & {tex(u['hl'],1)} & "
                  f"[{tex(u['ci_simultan'][0],1)}; {tex(u['ci_simultan'][1],1)}] & {u['negatif']}/13 & {u['relevansi']} \\\\")
    print("\n% --- jaringan")
    for kolom, v in jar.items():
        print(kolom, {k: (round(x, 1) if isinstance(x, float) else {a: round(b, 1) for a, b in x.items()}) for k, x in v.items()})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hasil", default="results")
    parser.add_argument("--out", default="results/analisis")
    args = parser.parse_args()

    berkas = [os.path.join(args.hasil, s, "runs.csv") for s in ("main-1", "main-2", "main-3")]
    df = A.muat(berkas, "main")
    lebar = A.pasangkan(df, ELEMEN_LCP)
    if len(lebar) != 39:
        raise SystemExit(f"Diharapkan 39 pasangan, ditemukan {len(lebar)}.")
    with open(os.path.join(args.out, "hasil-analisis.json"), encoding="utf-8") as f:
        konfirmatori = json.load(f)

    os.makedirs(args.out, exist_ok=True)
    gambar_keluar = os.path.join(args.out, "gambar")
    os.makedirs(gambar_keluar, exist_ok=True)

    sesi = per_sesi(lebar)
    tidak_pencilan_cv = {}
    for m in A.METRIK:
        d = selisih(lebar, m)
        q1, q3 = np.percentile(d, [25, 75])
        dalam = (d >= q1 - 3 * (q3 - q1)) & (d <= q3 + 3 * (q3 - q1))
        tidak_pencilan_cv[m] = {
            k: float(lebar.loc[dalam, f"{m}_{k}"].std(ddof=1) / lebar.loc[dalam, f"{m}_{k}"].mean() * 100)
            for k in ("SSR", "SSG")
        }
    pencilan = {}
    for m in A.METRIK:
        d = selisih(lebar, m)
        q1, q3 = np.percentile(d, [25, 75])
        luar = lebar[(d < q1 - 3 * (q3 - q1)) | (d > q3 + 3 * (q3 - q1))]
        pencilan[m] = [{"sesi": r["sesi"], "blok": int(r["blok"]), "urutan": r["urutan"],
                        **{f"{c}_{k}": float(r[f"{c}_{k}"]) for c in A.METRIK for k in ("SSR", "SSG")}}
                       for _, r in luar.iterrows()]
    hasil = {
        "catatan": "Pelengkap eksploratori; analisis konfirmatori ada pada hasil-analisis.json.",
        "per_sesi": sesi,
        "antarsesi": antarsesi(lebar),
        "urutan": urutan(lebar),
        "jaringan": jaringan(args.hasil),
        "pencilan": pencilan,
        "cv_tanpa_pencilan": tidak_pencilan_cv,
        "selisih_negatif": {m: {"negatif": int((selisih(lebar, m) < 0).sum()), "nol": int((selisih(lebar, m) == 0).sum()),
                                "positif": int((selisih(lebar, m) > 0).sum())} for m in A.METRIK},
        "benchmark_index": {"min": float(df["benchmarkIndex"].min()), "maks": float(df["benchmarkIndex"].max())},
    }
    with open(os.path.join(args.out, "laporan-bab4.json"), "w", encoding="utf-8") as f:
        json.dump(hasil, f, indent=2, ensure_ascii=False)

    gaya()
    gambar_boxplot(lebar, gambar_keluar)
    gambar_histogram(lebar, gambar_keluar)
    gambar_qq(lebar, gambar_keluar)
    gambar_urutan(lebar, gambar_keluar)
    gambar_interval(konfirmatori, sesi, gambar_keluar)

    cetak_tabel(konfirmatori, sesi, hasil["jaringan"])
    print("\nurutan", json.dumps(hasil["urutan"], indent=1))
    print("antarsesi", json.dumps(hasil["antarsesi"], indent=1))
    print("pencilan", json.dumps(hasil["pencilan"], indent=1))
    print("cv tanpa pencilan", json.dumps(tidak_pencilan_cv, indent=1))
    print("selisih negatif", hasil["selisih_negatif"], "benchmark", hasil["benchmark_index"])


if __name__ == "__main__":
    main()
