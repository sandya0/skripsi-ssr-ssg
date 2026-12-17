"""Analisis variasi sumber data dan kompleksitas halaman (revisi pascasidang, 17 Desember 2026).

Lima varian halaman diukur dengan Lighthouse pada dua profil jaringan, masing-masing satu
sesi berpasangan 13 pasangan (experiment/jalankan-variasi.mjs):
  sumber data : dasar (berkas lokal), api-dekat (API sin1), api-jauh (API iad1)
  kompleksitas: dasar (112 elemen DOM), sedang (594), berat (1.716)
  profil      : bawaan (sama dengan data utama) dan cepat (desktopDense4G)
Selisih D = SSR - SSG per sesi dianalisis seperti variasi jaringan (analisis_jaringan.py):
Hodges-Lehmann dengan interval 95%, uji Wilcoxon signed-rank, uji tanda, dan TOST pada
batas +-100 ms. Analisis ini eksploratori: tidak ada koreksi pengujian jamak. Perubahan
selisih antartingkat setiap faktor diuji dengan Kruskal-Wallis pada D, per profil.

Waktu sampai respons 200 (experiment/cek-waktu-server.mjs, label "awal" dan "akhir")
diringkas per varian: median SSR dan SSG, selisih berpasangan, dan median lama
pengambilan data yang dicatat halaman SSR.

Untuk memeriksa apakah latensi tiruan Lighthouse menutupi keterlambatan respons 200, setiap
sesi juga mencatat jarak dari byte pertama (TTFB) sampai dokumen selesai diterima
(networkEndTime dokumen) per strategi.

Pemakaian:
  python analysis/analisis_variasi.py
"""
import argparse
import glob
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
from analisis_jaringan import ringkas  # noqa: E402
from analyze import muat, pasangkan  # noqa: E402

METRIK = ["ttfb", "fcp", "lcp"]
ELEMEN_LCP = "main.halaman > article > header.kepala > img.gambar-utama"
VARIAN = ["dasar", "api-dekat", "api-jauh", "sedang", "berat"]
PROFIL = ["bawaan", "cepat"]
FAKTOR = {"sumber_data": ["dasar", "api-dekat", "api-jauh"], "kompleksitas": ["dasar", "sedang", "berat"]}
WARNA = {"bawaan": "#257de0", "cepat": "#f47230"}  # lolos validate_palette.js (mode terang)
PENANDA = {"bawaan": "o", "cepat": "s"}


def median_per_kondisi(df, kolom):
    nilai = pd.to_numeric(df[kolom], errors="coerce")
    return {k: float(nilai[df["kondisi"] == k].median()) for k in ("SSR", "SSG")}


def selisih_kolom(mentah, lebar, kolom):
    """D = SSR - SSG untuk kolom CSV di luar metrik utama, pada pasangan valid yang sama."""
    sah = mentah[mentah["pasanganValid"]]
    pivot = sah.pivot_table(index="blok", columns="kondisi", values=kolom, aggfunc="first")
    pivot = pivot.loc[pivot.index.isin(lebar["blok"])].apply(pd.to_numeric, errors="coerce").dropna()
    return (pivot["SSR"] - pivot["SSG"]).to_numpy(float)


def analisis_sesi(folder):
    mentah = muat([os.path.join(folder, "runs.csv")], None)
    lebar = pasangkan(mentah, ELEMEN_LCP)
    sah = mentah[mentah["pasanganValid"]]
    keluar = mentah[~mentah["pasanganValid"]]
    info = {
        "pasangan_valid": int(len(lebar)),
        "blok_dijalankan": int(mentah["blok"].nunique()),
        "alasan_keluar": sorted({a for a in keluar["alasanEksklusi"].dropna().astype(str) if a}),
        "ssr_lebih_dahulu": int(lebar["urutan"].str.startswith("SSR").sum()),
        "versi_chrome": sorted(mentah["versiChrome"].dropna().astype(str).unique().tolist()),
        "throttling": sah[["requestLatencyMs", "downloadKbps", "cpuSlowdown"]].drop_duplicates().to_dict(orient="records"),
        "waktu": [str(mentah["waktuAudit"].min()), str(mentah["waktuAudit"].max())],
        "x_vercel_cache": {k: sorted(g["xVercelCache"].dropna().astype(str).unique().tolist())
                           for k, g in sah.groupby("kondisi")},
        "elemen_lcp_lain": int((sah["elemenLcp"] != ELEMEN_LCP).sum()),
        "median_per_kondisi": {m: {k: float(lebar[f"{m}_{k}"].median()) for k in ("SSR", "SSG")} for m in METRIK},
        "elemen_dom": median_per_kondisi(sah, "elemenDom"),
        "byte_dokumen": median_per_kondisi(sah, "byteDokumen"),
        "dokumen_selesai": median_per_kondisi(sah, "dokumenSelesai"),
        "durasi_data_ms": median_per_kondisi(sah, "durasiDataSebelum"),
        "sumber_data": sorted(sah["sumberData"].dropna().astype(str).unique().tolist()),
        # Jarak dari byte pertama (TTFB, respons 103) sampai dokumen selesai diterima, per audit.
        "jeda_ttfb_ke_dokumen": {
            k: {"median": float(j.median()), "min": float(j.min()), "max": float(j.max())}
            for k in ("SSR", "SSG")
            for j in [pd.to_numeric(sah.loc[sah["kondisi"] == k, "dokumenSelesai"])
                      - pd.to_numeric(sah.loc[sah["kondisi"] == k, "ttfb"])]
        },
    }
    for m in METRIK:
        info[m] = ringkas((lebar[f"{m}_SSR"] - lebar[f"{m}_SSG"]).to_numpy(float))
    info["dokumen_selesai_selisih"] = ringkas(selisih_kolom(mentah, lebar, "dokumenSelesai"))
    return info, {m: (lebar[f"{m}_SSR"] - lebar[f"{m}_SSG"]).to_numpy(float) for m in METRIK}


def analisis_waktu_server(folder):
    hasil = {}
    for berkas in sorted(glob.glob(os.path.join(folder, "*.json"))):
        data = json.load(open(berkas, encoding="utf-8"))
        label = data["argumen"]["label"]
        df = pd.DataFrame(data["baris"])
        per_varian = {}
        for varian, g in df.groupby("varian", sort=False):
            lebar = g.pivot_table(index="pasangan", columns="kondisi", values="msSampai200")
            d = (lebar["SSR"] - lebar["SSG"]).to_numpy(float)
            ssr = g[g["kondisi"] == "SSR"]
            per_varian[varian] = {
                "median_SSR": float(lebar["SSR"].median()),
                "median_SSG": float(lebar["SSG"].median()),
                "ssr_lebih_lambat": f"{int((d > 0).sum())}/{len(d)}",
                **{k: v for k, v in ringkas(d).items() if k not in ("p_tost_100",)},
                "median_durasi_data_SSR": float(pd.to_numeric(ssr["durasiData"]).median()),
                "sumber_data": sorted(ssr["sumberData"].unique().tolist()),
                "x_vercel_cache": {k: sorted(gg["xVercelCache"].unique().tolist()) for k, gg in g.groupby("kondisi")},
                "status": sorted(g["status"].unique().tolist()),
                "instans_api_berbeda": int(ssr.loc[ssr["instansApi"] != "-", "instansApi"].nunique()),
            }
        api = pd.DataFrame(data["api"])
        hasil[label] = {
            "waktu": [data["mulai"], data["selesai"]],
            "varian": per_varian,
            "api": {j: {"region": sorted(g["region"].unique().tolist()),
                        "x_vercel_id_awal": sorted({x.split("::")[0] + "::" + x.split("::")[1] for x in g["xVercelId"]}),
                        "median_ms_klien": float(g["msSampai200"].median())}
                    for j, g in api.groupby("jalur")},
        }
    return hasil


PANEL = [("ttfb", "TTFB"), ("dokumen_selesai_selisih", "Dokumen selesai diterima"), ("fcp", "FCP"), ("lcp", "LCP")]


def gambar(hasil, out):
    """Estimasi Hodges-Lehmann dan interval 95% per varian; dua profil; satu panel per ukuran."""
    fig, ax = plt.subplots(2, 2, figsize=(11, 7.6), sharey=True)
    ax = ax.ravel()
    berlabel = set()
    for i, (m, judul) in enumerate(PANEL):
        for j, v in enumerate(VARIAN):
            for k, p in enumerate(PROFIL):
                nama = f"{v}-{p}"
                if nama not in hasil["sesi"]:
                    continue
                r = hasil["sesi"][nama][m]
                y = j + (-0.15 if k == 0 else 0.15)
                label = f"profil {p}" if p not in berlabel else None
                berlabel.add(p)
                ax[i].plot(r["ci95"], [y, y], color=WARNA[p], lw=2, solid_capstyle="round")
                ax[i].plot(r["hodges_lehmann"], y, PENANDA[p], color=WARNA[p], ms=7,
                           mec="white", mew=1.5, label=label)
        ax[i].axvline(0, color="#333333", lw=1)
        for b in (-100, 100):
            ax[i].axvline(b, color="#999999", ls="--", lw=1)
        # Pemisah faktor: sumber data (dasar, api-dekat, api-jauh) dan kompleksitas (sedang, berat).
        ax[i].axhline(2.5, color="#cccccc", lw=0.8)
        ax[i].set_title(judul)
        ax[i].set_xlabel("Selisih SSR $-$ SSG (ms)")
        ax[i].set_yticks(range(len(VARIAN)))
        ax[i].set_yticklabels(VARIAN)
        ax[i].grid(axis="x", color="#e5e5e5", lw=0.8)
        ax[i].set_axisbelow(True)
        for s in ("top", "right"):
            ax[i].spines[s].set_visible(False)
    ax[0].set_ylim(len(VARIAN) - 0.5, -0.5)  # dasar di atas, dengan ruang di kedua tepi
    fig.legend(*ax[0].get_legend_handles_labels(), loc="upper center", ncol=2, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(os.path.join(out, "selisih-per-varian.png"), dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--out", default="results/analisis/variasi")
    a = ap.parse_args()

    hasil, selisih = {"sesi": {}}, {}
    for p in PROFIL:
        for v in VARIAN:
            folder = os.path.join(a.results, f"variasi-{v}-{p}")
            if not os.path.exists(os.path.join(folder, "runs.csv")):
                continue
            info, d = analisis_sesi(folder)
            hasil["sesi"][f"{v}-{p}"] = info
            selisih[(v, p)] = d

    antartingkat = {}
    for faktor, tingkat in FAKTOR.items():
        for p in PROFIL:
            if not all((v, p) in selisih for v in tingkat):
                continue
            for m in METRIK:
                kw = stats.kruskal(*[selisih[(v, p)][m] for v in tingkat])
                antartingkat.setdefault(faktor, {}).setdefault(p, {})[m] = {
                    "kruskal_h": float(kw.statistic), "p": float(kw.pvalue)}
    hasil["antartingkat_kruskal_wallis"] = antartingkat
    hasil["waktu_server"] = analisis_waktu_server(os.path.join(a.results, "waktu-server-variasi"))

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "hasil-variasi.json"), "w", encoding="utf-8") as f:
        json.dump(hasil, f, indent=2, ensure_ascii=False)
    gambar(hasil, a.out)
    print(json.dumps(hasil, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
