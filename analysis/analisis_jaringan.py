"""Analisis variasi kondisi jaringan (revisi pascasidang, masukan ketua sidang).

Setiap profil jaringan diukur dalam satu sesi Lighthouse berpasangan (run-audits.mjs
--profil cepat|bawaan|lambat --order seimbang). Selisih D = SSR - SSG dianalisis per
profil dengan fungsi yang sama seperti data utama (analyze.py): Hodges-Lehmann dengan
interval 95%, uji Wilcoxon signed-rank, uji tanda, dan TOST pada batas +-100 ms.
Analisis ini eksploratori: tidak ada koreksi pengujian jamak dan hasilnya tidak
menggantikan uji konfirmatori. Perubahan selisih antarprofil diperiksa dengan uji
Kruskal-Wallis pada D.

Pemakaian:
  python analysis/analisis_jaringan.py results/jaringan-cepat results/jaringan-bawaan results/jaringan-lambat
"""
import argparse
import glob
import gzip
import json
import re
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
from analyze import muat, pasangkan, selang_hodges_lehmann, walsh  # noqa: E402

METRIK = ["ttfb", "fcp", "lcp"]
DELTA = 100.0
ELEMEN_LCP = "main.halaman > article > header.kepala > img.gambar-utama"
URUTAN_PROFIL = ["cepat", "bawaan", "lambat"]


def tost(d, delta):
    p1 = stats.wilcoxon(d + delta, alternative="greater").pvalue
    p2 = stats.wilcoxon(d - delta, alternative="less").pvalue
    return float(max(p1, p2))


def ringkas(d):
    d = np.asarray(d, dtype=float)
    lebih_cepat, lebih_lambat = int((d < 0).sum()), int((d > 0).sum())
    bawah, atas = selang_hodges_lehmann(d, 0.95)
    return {
        "n": int(len(d)),
        "hodges_lehmann": float(np.median(walsh(d))),
        "ci95": [bawah, atas],
        "median": float(np.median(d)),
        "p_wilcoxon": float(stats.wilcoxon(d).pvalue) if np.any(d != 0) else 1.0,
        "uji_tanda": f"{lebih_cepat}/{lebih_cepat + lebih_lambat}",
        "p_uji_tanda": float(stats.binomtest(lebih_cepat, lebih_cepat + lebih_lambat, 0.5).pvalue)
        if lebih_cepat + lebih_lambat else 1.0,
        "p_tost_100": tost(d, DELTA),
    }


def berkas_valid(folder, blok_valid):
    for f in sorted(glob.glob(os.path.join(folder, "raw", "*.json.gz"))):
        blok, k = re.search(r"-b(\d+)-(SSR|SSG)\.json\.gz$", f).groups()
        if int(blok) in blok_valid:
            yield f, int(blok), k


def urutan_aset(folder, blok_valid):
    """Dari laporan mentah: apakah CSS diminta sebelum gambar utama, per kondisi."""
    hitung = {}
    for f, _, k in berkas_valid(folder, blok_valid):
        req = json.load(gzip.open(f))["audits"]["network-requests"]["details"]["items"]
        css = next(r for r in req if r["resourceType"] == "Stylesheet")
        img = next(r for r in req if r["url"].endswith("/img/produk-01.jpg"))
        n, c = hitung.get(k, (0, 0))
        hitung[k] = (n + 1, c + int(css["networkRequestTime"] < img["networkRequestTime"]))
    return {k: f"{c}/{n}" for k, (n, c) in sorted(hitung.items())}


def waktu_server(folder, blok_valid):
    """Selisih berpasangan audit server-response-time (SSR - SSG) per blok. Catatan: pada
    Vercel melalui HTTP/2, nilai ini berakhir pada respons 103 Early Hints (lihat
    cek-early-hints.mjs), bukan pada respons 200 yang membawa dokumen."""
    nilai = {}
    for f, blok, k in berkas_valid(folder, blok_valid):
        lhr = json.load(gzip.open(f))
        nilai.setdefault(blok, {})[k] = lhr["audits"]["server-response-time"]["numericValue"]
    lengkap = [v for v in nilai.values() if len(v) == 2]
    d = np.array([v["SSR"] - v["SSG"] for v in lengkap])
    return {
        "median_SSR": float(np.median([v["SSR"] for v in lengkap])),
        "median_SSG": float(np.median([v["SSG"] for v in lengkap])),
        **ringkas(d),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sesi", nargs="+", help="folder sesi results/jaringan-<profil>")
    ap.add_argument("--out", default="results/analisis/jaringan")
    a = ap.parse_args()

    hasil, selisih = {}, {}
    for folder in a.sesi:
        profil = os.path.basename(folder.rstrip("/\\")).replace("jaringan-", "")
        mentah = muat([os.path.join(folder, "runs.csv")], None)
        lebar = pasangkan(mentah, ELEMEN_LCP)
        sah = mentah[mentah["pasanganValid"]]
        info = {
            "pasangan_valid": int(len(lebar)),
            "blok_dijalankan": int(mentah["blok"].nunique()),
            "ssr_lebih_dahulu": int(lebar["urutan"].str.startswith("SSR").sum()),
            "versi_chrome": sorted(mentah["versiChrome"].dropna().astype(str).unique().tolist()),
            "throttling": sah[["requestLatencyMs", "downloadKbps", "uploadKbps", "cpuSlowdown"]]
            .drop_duplicates().to_dict(orient="records"),
            "waktu": [str(mentah["waktuAudit"].min()), str(mentah["waktuAudit"].max())],
            "median_per_kondisi": {m: {k: float(lebar[f"{m}_{k}"].median()) for k in ("SSR", "SSG")}
                                   for m in METRIK},
        }
        for m in METRIK:
            d = (lebar[f"{m}_SSR"] - lebar[f"{m}_SSG"]).to_numpy(float)
            selisih.setdefault(m, {})[profil] = d
            info[m] = ringkas(d)
        blok_valid = set(sah["blok"].astype(int))
        info["blok_dijalankan"] = int(len(glob.glob(os.path.join(folder, "raw", "*-SSR.json.gz"))))
        info["css_sebelum_gambar"] = urutan_aset(folder, blok_valid)
        info["server_response_time"] = waktu_server(folder, blok_valid)
        # Selang FCP -> LCP per audit: > 100 ms berarti gambar utama digambar setelah penggambaran pertama.
        sah2 = sah.assign(jeda=sah["lcp"] - sah["fcp"])
        info["lcp_setelah_fcp_100ms"] = {k: f"{int((g['jeda'] > 100).sum())}/{len(g)}" for k, g in sah2.groupby("kondisi")}
        info["median_lcp_render_delay"] = {k: float(g["lcpRenderDelay"].median()) for k, g in sah2.groupby("kondisi")}
        hasil[profil] = info

    profil_ada = [p for p in URUTAN_PROFIL if p in hasil] + [p for p in hasil if p not in URUTAN_PROFIL]
    antarprofil = {}
    for m in METRIK:
        kelompok = [selisih[m][p] for p in profil_ada]
        if len(kelompok) >= 2:
            kw = stats.kruskal(*kelompok)
            antarprofil[m] = {"kruskal_h": float(kw.statistic), "p": float(kw.pvalue)}
    hasil["antarprofil_kruskal_wallis"] = antarprofil

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "hasil-jaringan.json"), "w", encoding="utf-8") as f:
        json.dump(hasil, f, indent=2, ensure_ascii=False)

    # Gambar: estimasi Hodges-Lehmann dan interval 95% per profil, satu panel per metrik.
    fig, ax = plt.subplots(1, 3, figsize=(13, 3.6), sharey=True)
    for i, m in enumerate(METRIK):
        for j, p in enumerate(profil_ada):
            r = hasil[p][m]
            ax[i].plot(r["ci95"], [j, j], color="#1f4e79", lw=2.5)
            ax[i].plot(r["hodges_lehmann"], j, "o", color="#1f4e79")
        ax[i].axvline(0, color="black", lw=1)
        for b in (-DELTA, DELTA):
            ax[i].axvline(b, color="grey", ls="--", lw=1)
        ax[i].set_title(m.upper())
        ax[i].set_xlabel("Selisih SSR $-$ SSG (ms)")
        ax[i].set_yticks(range(len(profil_ada)))
        ax[i].set_yticklabels(profil_ada)
        ax[i].invert_yaxis()
    fig.tight_layout()
    fig.savefig(os.path.join(a.out, "selisih-per-profil.png"), dpi=200)
    plt.close(fig)

    print(json.dumps(hasil, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
