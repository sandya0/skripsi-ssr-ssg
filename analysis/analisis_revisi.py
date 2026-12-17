"""Analisis revisi pascasidang (masukan ketua sidang) pada 39 pasangan main-1/2/3.

Semua selisih D = SSR - SSG. Tidak ada data baru; seluruh nilai dibaca dari laporan
Lighthouse mentah (results/main-*/raw/*.json.gz) dan results/analisis/pasangan.csv.

  1. Bentuk distribusi selisih: skewness dengan uji D'Agostino, dan perbandingan
     keputusan uji t, Wilcoxon signed-rank, uji tanda, serta bootstrap BCa median.
     Uji Wilcoxon mengasumsikan selisih simetris; uji tanda dan bootstrap tidak.
  2. Sensitivitas batas relevansi praktis: TOST (Wilcoxon dan uji tanda) pada
     delta = 100, 75, 50, 25 ms, serta batas ekuivalensi terkecil yang masih lolos.
  3. Pemuatan aset: urutan request CSS dan gambar LCP, waktu selesai CSS dan gambar,
     serta korelasi selisih waktu selesai CSS dengan selisih FCP.
  4. Waktu respons server: audit server-response-time (waktu dokumen tanpa pembukaan
     koneksi) per pasangan, dan komponen TTFB selebihnya.
  5. Payload dokumen: ukuran HTML (resourceSize) dan ukuran transfer, jumlah request,
     dan total byte.

Pemakaian:
  python analysis/analisis_revisi.py [--out results/analisis]
"""
import argparse
import glob
import gzip
import json
import os
import re

import numpy as np
import pandas as pd
from scipy import stats

SEED = 20261216
METRIK = ["ttfb", "fcp", "lcp"]


def muat_laporan():
    baris = []
    for f in sorted(glob.glob("results/main-*/raw/*.json.gz")):
        m = re.search(r"(main-\d)-b(\d+)-(SSR|SSG)", f.replace("\\", "/"))
        lhr = json.load(gzip.open(f))
        req = lhr["audits"]["network-requests"]["details"]["items"]
        dok = next(r for r in req if r["resourceType"] == "Document")
        css = next(r for r in req if r["resourceType"] == "Stylesheet")
        img = next(r for r in req if r["url"].endswith("/img/produk-01.jpg"))
        met = lhr["audits"]["metrics"]["details"]["items"][0]
        baris.append({
            "sesi": m[1], "blok": int(m[2]), "kondisi": m[3],
            "ttfb": met["timeToFirstByte"], "fcp": met["firstContentfulPaint"], "lcp": met["largestContentfulPaint"],
            "serverResponse": lhr["audits"]["server-response-time"]["numericValue"],
            "dokSelesai": dok["networkEndTime"], "dokByteHtml": dok["resourceSize"], "dokByteTransfer": dok["transferSize"],
            "cssMulai": css["networkRequestTime"], "cssSelesai": css["networkEndTime"],
            "imgMulai": img["networkRequestTime"], "imgSelesai": img["networkEndTime"],
            "cssLebihDulu": css["networkRequestTime"] < img["networkRequestTime"],
            "jumlahRequest": len(req), "totalByte": sum(r["transferSize"] for r in req),
        })
    return pd.DataFrame(baris)


def tost(d, delta, uji):
    if uji == "wilcoxon":
        p1 = stats.wilcoxon(d + delta, alternative="greater").pvalue
        p2 = stats.wilcoxon(d - delta, alternative="less").pvalue
    else:  # uji tanda: median D > -delta dan median D < delta
        a, b = (d + delta), (d - delta)
        p1 = stats.binomtest(int((a > 0).sum()), int((a != 0).sum()), 0.5, alternative="greater").pvalue
        p2 = stats.binomtest(int((b < 0).sum()), int((b != 0).sum()), 0.5, alternative="greater").pvalue
    return float(max(p1, p2))


def batas_terkecil(d, uji):
    # Batas ekuivalensi terkecil (resolusi 0,5 ms) yang memberikan p_TOST < 0,05.
    for delta in np.arange(0.5, 200.5, 0.5):
        if tost(d, delta, uji) < 0.05:
            return float(delta)
    return None


def gambar_urutan_aset(df, out):
    """Garis waktu median request dokumen, CSS, dan gambar utama beserta FCP dan LCP."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    warna = {"SSR": "#c2410c", "SSG": "#1d4ed8"}
    med = df.groupby("kondisi").median(numeric_only=True)
    baris = [("Dokumen HTML", None, "dokSelesai"), ("CSS", "cssMulai", "cssSelesai"),
             ("Gambar utama", "imgMulai", "imgSelesai")]
    fig, ax = plt.subplots(figsize=(10, 3.6))
    y = 0
    label_y = []
    for nama, mulai, selesai in baris:
        for k, geser in (("SSR", -0.18), ("SSG", 0.18)):
            x0 = 0.0 if mulai is None else med.loc[k, mulai]
            x1 = med.loc[k, selesai]
            ax.barh(y + geser, x1 - x0, left=x0, height=0.32, color=warna[k], alpha=0.85,
                    label=k if nama == "Dokumen HTML" else None)
            if mulai is not None:
                ax.text(x0 - 8, y + geser, f"{x0:.0f}", va="center", ha="right", fontsize=7)
            ax.text(x1 + 8, y + geser, f"{x1:.0f}", va="center", ha="left", fontsize=7)
        label_y.append(nama)
        y += 1
    for k, gaya in (("SSR", "-"), ("SSG", "--")):
        for m, teks in (("fcp", "FCP"), ("lcp", "LCP")):
            ax.axvline(med.loc[k, m], color=warna[k], ls=gaya, lw=1)
            ax.text(med.loc[k, m] + (-6 if k == "SSR" else 6), -0.75 if k == "SSR" else 2.65,
                    f"{teks} {k}\n{med.loc[k, m]:.0f}", color=warna[k], fontsize=7,
                    ha="right" if k == "SSR" else "left", va="center")
    ax.set_yticks(range(len(label_y)))
    ax.set_yticklabels(label_y)
    ax.set_ylim(-1.1, 3.0)
    ax.invert_yaxis()
    ax.set_xlabel("Waktu sejak navigasi dimulai (ms, median 39 audit per kondisi)")
    ax.set_xlim(0, 1960)
    ax.legend(loc="upper center", frameon=False, ncol=2)
    for sisi in ("top", "right"):
        ax.spines[sisi].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "urutan-aset.png"), dpi=200)
    plt.close(fig)


def batas_sisi(d, sisi):
    for x in np.arange(0.0, 200.5, 0.5):
        if sisi == "atas" and stats.wilcoxon(d - x, alternative="less").pvalue < 0.05:
            return float(x)
        if sisi == "bawah" and x > 0 and stats.wilcoxon(d + x, alternative="greater").pvalue < 0.05:
            return float(x)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/analisis")
    a = ap.parse_args()
    rng = np.random.default_rng(SEED)
    df = muat_laporan()
    lebar = df.pivot_table(index=["sesi", "blok"], columns="kondisi").dropna()
    sel = lambda v: (lebar[v]["SSR"] - lebar[v]["SSG"]).to_numpy(float)  # noqa: E731
    hasil = {"n_pasangan": int(len(lebar))}

    # 1. Bentuk distribusi dan perbandingan uji.
    bentuk = {}
    for m in METRIK:
        d = sel(m)
        bca = stats.bootstrap((d,), np.median, n_resamples=10_000, method="BCa", random_state=rng).confidence_interval
        lebih_cepat, lebih_lambat = int((d < 0).sum()), int((d > 0).sum())
        bentuk[m] = {
            "skewness": float(stats.skew(d)), "uji_skewness_p": float(stats.skewtest(d).pvalue),
            "shapiro_p": float(stats.shapiro(d).pvalue),
            "p_uji_t": float(stats.ttest_1samp(d, 0).pvalue),
            "p_wilcoxon": float(stats.wilcoxon(d).pvalue),
            "p_uji_tanda": float(stats.binomtest(lebih_cepat, lebih_cepat + lebih_lambat, 0.5).pvalue),
            "median": float(np.median(d)), "median_bca95": [float(bca.low), float(bca.high)],
        }
    hasil["bentuk_distribusi_dan_uji"] = bentuk

    # 2. Sensitivitas batas relevansi praktis.
    hasil["sensitivitas_delta"] = {
        m: {"p_tost_wilcoxon": {str(dl): tost(sel(m), dl, "wilcoxon") for dl in (100, 75, 50, 25)},
            "p_tost_uji_tanda": {str(dl): tost(sel(m), dl, "tanda") for dl in (100, 75, 50, 25)},
            "batas_terkecil_wilcoxon": batas_terkecil(sel(m), "wilcoxon"),
            "batas_terkecil_uji_tanda": batas_terkecil(sel(m), "tanda"),
            # Per sisi: SSR tidak lebih lambat dari SSG lebih dari x ms (atas), dan
            # SSR tidak lebih cepat dari SSG lebih dari x ms (bawah); Wilcoxon satu sisi, alfa 0,05.
            "batas_sisi_atas_wilcoxon": batas_sisi(sel(m), "atas"),
            "batas_sisi_bawah_wilcoxon": batas_sisi(sel(m), "bawah")}
        for m in METRIK}

    # 3. Pemuatan aset.
    d_fcp, d_css, d_img, d_lcp = sel("fcp"), sel("cssSelesai"), sel("imgSelesai"), sel("lcp")
    hasil["pemuatan_aset"] = {
        "css_diminta_sebelum_gambar": {k: f"{int(g.sum())}/{len(g)}" for k, g in df.groupby("kondisi")["cssLebihDulu"]},
        "median_selisih_ms": {"dokumen_selesai": float(np.median(sel("dokSelesai"))),
                              "css_mulai": float(np.median(sel("cssMulai"))), "css_selesai": float(np.median(d_css)),
                              "gambar_mulai": float(np.median(sel("imgMulai"))), "gambar_selesai": float(np.median(d_img))},
        "p_wilcoxon": {"css_selesai": float(stats.wilcoxon(d_css).pvalue), "gambar_selesai": float(stats.wilcoxon(d_img).pvalue)},
        "spearman_fcp_vs_css_selesai": {"rho": float(stats.spearmanr(d_fcp, d_css).statistic),
                                        "p": float(stats.spearmanr(d_fcp, d_css).pvalue)},
        "spearman_lcp_vs_gambar_selesai": {"rho": float(stats.spearmanr(d_lcp, d_img).statistic),
                                           "p": float(stats.spearmanr(d_lcp, d_img).pvalue)},
        "median_per_kondisi": df.groupby("kondisi")[["dokSelesai", "cssMulai", "cssSelesai", "imgMulai", "imgSelesai"]]
        .median().round(1).to_dict(orient="index"),
    }

    # 4. Waktu respons server.
    d_srt = sel("serverResponse")
    hasil["waktu_respons_server"] = {
        "median_per_kondisi": df.groupby("kondisi")["serverResponse"].median().to_dict(),
        "median_selisih": float(np.median(d_srt)), "p_wilcoxon": float(stats.wilcoxon(d_srt).pvalue),
        "tost_100_p": tost(d_srt, 100, "wilcoxon"), "batas_terkecil_wilcoxon": batas_terkecil(d_srt, "wilcoxon"),
        "ttfb_tanpa_respons_server_median": (df["ttfb"] - df["serverResponse"]).groupby(df["kondisi"]).median().to_dict(),
    }

    # 5. Payload dokumen.
    hasil["payload"] = {
        "median_per_kondisi": df.groupby("kondisi")[["dokByteHtml", "dokByteTransfer", "jumlahRequest", "totalByte"]]
        .median().to_dict(orient="index"),
        "median_selisih_html_byte": float(np.median(sel("dokByteHtml"))),
        "median_selisih_transfer_byte": float(np.median(sel("dokByteTransfer"))),
    }

    os.makedirs(a.out, exist_ok=True)
    keluar = os.path.join(a.out, "analisis-revisi.json")
    with open(keluar, "w", encoding="utf-8") as f:
        json.dump(hasil, f, indent=2, ensure_ascii=False)
    df.to_csv(os.path.join(a.out, "aset-per-audit.csv"), index=False)
    gambar_urutan_aset(df, a.out)
    print(json.dumps(hasil, indent=1, ensure_ascii=False))
    print(f"Disimpan: {keluar}")


if __name__ == "__main__":
    main()
