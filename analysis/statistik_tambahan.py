"""Statistik tambahan (revisi pascasidang) untuk 39 pasangan audit Lighthouse main-1/2/3.

Melengkapi analysis/analyze.py tanpa mengubah hasil konfirmatori. Semua selisih
D = SSR - SSG (negatif berarti SSR lebih cepat). Analisis tambahan:

  1. Uji ekuivalensi TOST (two one-sided tests) Wilcoxon dengan batas +-delta (100 ms):
     H0a: median D <= -delta dan H0b: median D >= +delta. Kedua H0 ditolak berarti
     selisih terbukti berada di dalam batas, bukan sekadar "tidak terbukti berbeda".
  2. Interval kepercayaan bootstrap BCa 95% (10.000 resampel pasangan) untuk median dan
     rerata selisih: tidak bergantung pada asumsi distribusi.
  3. Uji tanda (sign test): berapa pasangan SSR lebih cepat dan peluangnya bila acak 50:50.
  4. Probabilitas superioritas: proporsi pasangan dengan SSR lebih cepat (ukuran efek
     yang mudah dijelaskan secara lisan).
  5. Konsistensi antarsesi (pagi, siang, malam): uji Kruskal-Wallis pada selisih
     per sesi dan median selisih tiap sesi.
  6. Efek urutan: uji Mann-Whitney pada selisih menurut urutan SSR dulu vs SSG dulu.
  7. Persentil ke-75 (p75, acuan Core Web Vitals) tiap kondisi dan selisihnya dengan
     interval bootstrap berpasangan.
  8. Korelasi Spearman antara selisih TTFB dan selisih FCP/LCP: apakah selisih paint
     berasal dari selisih respons server.

Pemakaian:
  python analysis/statistik_tambahan.py [--pasangan results/analisis/pasangan.csv]
      [--delta 100] [--out results/analisis]
"""
import argparse
import json
import os

import numpy as np
import pandas as pd
from scipy import stats

METRIK = ["ttfb", "fcp", "lcp"]
SEED = 20261215
B = 10_000


def tost_wilcoxon(d, delta):
    # Batas bawah: uji D + delta > 0; batas atas: uji D - delta < 0.
    p_bawah = float(stats.wilcoxon(d + delta, alternative="greater").pvalue)
    p_atas = float(stats.wilcoxon(d - delta, alternative="less").pvalue)
    p = max(p_bawah, p_atas)
    return {"delta_ms": delta, "p_batas_bawah": p_bawah, "p_batas_atas": p_atas,
            "p_tost": p, "ekuivalen_alpha_0_05": p < 0.05}


def bootstrap_bca(d, fungsi, rng):
    hasil = stats.bootstrap((d,), fungsi, n_resamples=B, method="BCa",
                            confidence_level=0.95, random_state=rng)
    return [float(hasil.confidence_interval.low), float(hasil.confidence_interval.high)]


def p75_berpasangan(ssr, ssg, rng):
    n = len(ssr)
    titik = float(np.percentile(ssr, 75) - np.percentile(ssg, 75))
    idx = rng.integers(0, n, size=(B, n))
    sampel = np.percentile(ssr[idx], 75, axis=1) - np.percentile(ssg[idx], 75, axis=1)
    return {"p75_SSR": float(np.percentile(ssr, 75)), "p75_SSG": float(np.percentile(ssg, 75)),
            "selisih_p75": titik,
            "ci95_persentil": [float(np.percentile(sampel, 2.5)), float(np.percentile(sampel, 97.5))]}


def per_metrik(df, m, delta, rng):
    ssr, ssg = df[f"{m}_SSR"].to_numpy(float), df[f"{m}_SSG"].to_numpy(float)
    d = ssr - ssg
    lebih_cepat = int((d < 0).sum())
    lebih_lambat = int((d > 0).sum())
    seri = int((d == 0).sum())
    tanda = stats.binomtest(lebih_cepat, lebih_cepat + lebih_lambat, 0.5)
    sesi = [g[f"{m}_SSR"].to_numpy(float) - g[f"{m}_SSG"].to_numpy(float)
            for _, g in df.groupby("sesi")]
    urut = {u: g[f"{m}_SSR"].to_numpy(float) - g[f"{m}_SSG"].to_numpy(float)
            for u, g in df.groupby("urutan")}
    hasil = {
        "tost": tost_wilcoxon(d, delta),
        "bootstrap_bca_95": {"median": bootstrap_bca(d, np.median, rng),
                             "rerata": bootstrap_bca(d, np.mean, rng),
                             "median_titik": float(np.median(d)), "rerata_titik": float(d.mean())},
        "uji_tanda": {"SSR_lebih_cepat": lebih_cepat, "SSR_lebih_lambat": lebih_lambat, "seri": seri,
                      "p": float(tanda.pvalue)},
        "probabilitas_superioritas_SSR": (lebih_cepat + 0.5 * seri) / len(d),
        "antarsesi": {
            "median_per_sesi": {s: float(np.median(g[f"{m}_SSR"] - g[f"{m}_SSG"]))
                                for s, g in df.groupby("sesi")},
            "kruskal_wallis_p": float(stats.kruskal(*sesi).pvalue),
        },
        "efek_urutan": {
            "median_per_urutan": {u: float(np.median(v)) for u, v in urut.items()},
            "n_per_urutan": {u: int(len(v)) for u, v in urut.items()},
            "mann_whitney_p": float(stats.mannwhitneyu(*urut.values()).pvalue),
        },
        "p75": p75_berpasangan(ssr, ssg, rng),
    }
    return hasil


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasangan", default="results/analisis/pasangan.csv")
    ap.add_argument("--delta", type=float, default=100.0)
    ap.add_argument("--out", default="results/analisis")
    a = ap.parse_args()

    df = pd.read_csv(a.pasangan)
    rng = np.random.default_rng(SEED)
    hasil = {"n_pasangan": int(len(df)), "seed": SEED, "resampel_bootstrap": B,
             "metrik": {m: per_metrik(df, m, a.delta, rng) for m in METRIK}}
    d = {m: df[f"{m}_SSR"] - df[f"{m}_SSG"] for m in METRIK}
    hasil["korelasi_spearman_selisih"] = {
        f"ttfb_vs_{m}": {"rho": float(r.statistic), "p": float(r.pvalue)}
        for m in ("fcp", "lcp") for r in [stats.spearmanr(d["ttfb"], d[m])]}

    os.makedirs(a.out, exist_ok=True)
    keluar = os.path.join(a.out, "statistik-tambahan.json")
    with open(keluar, "w", encoding="utf-8") as f:
        json.dump(hasil, f, indent=2, ensure_ascii=False)

    for m in METRIK:
        h = hasil["metrik"][m]
        print(f"\n== {m.upper()}")
        t = h["tost"]
        print(f"  TOST +-{t['delta_ms']:.0f} ms: p = {t['p_tost']:.2e} -> ekuivalen: {t['ekuivalen_alpha_0_05']}")
        bb = h["bootstrap_bca_95"]
        print(f"  Bootstrap BCa 95%: median {bb['median_titik']:.1f} {bb['median']}, "
              f"rerata {bb['rerata_titik']:.1f} {[round(x, 1) for x in bb['rerata']]}")
        ut = h["uji_tanda"]
        print(f"  Uji tanda: SSR lebih cepat {ut['SSR_lebih_cepat']}, lebih lambat {ut['SSR_lebih_lambat']}, "
              f"seri {ut['seri']}, p = {ut['p']:.4f}; P(superioritas SSR) = {h['probabilitas_superioritas_SSR']:.2f}")
        s = h["antarsesi"]
        print(f"  Antarsesi: median {s['median_per_sesi']}, Kruskal-Wallis p = {s['kruskal_wallis_p']:.3f}")
        u = h["efek_urutan"]
        print(f"  Urutan: median {u['median_per_urutan']} n {u['n_per_urutan']}, Mann-Whitney p = {u['mann_whitney_p']:.3f}")
        p = h["p75"]
        print(f"  p75: SSR {p['p75_SSR']:.1f}, SSG {p['p75_SSG']:.1f}, selisih {p['selisih_p75']:.1f} "
              f"CI {[round(x, 1) for x in p['ci95_persentil']]}")
    print("\nSpearman selisih:", hasil["korelasi_spearman_selisih"])
    print(f"\nDisimpan: {keluar}")


if __name__ == "__main__":
    main()
