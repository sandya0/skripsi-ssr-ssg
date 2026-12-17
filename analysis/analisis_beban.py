"""Analisis uji beban SSR vs SSG (experiment/load-test.mjs).

Unit replikasi adalah ronde: setiap ronde menjalankan seluruh tingkat konkurensi untuk
kedua strategi, sehingga statistik per ronde (p50, p95, p99, throughput) menjadi
pengamatan independen. Request di dalam satu blok tidak independen (berbagi koneksi,
instans, dan kondisi jaringan), maka uji per request hanya bersifat pendukung.

Analisis:
  1. Ringkasan per strategi x konkurensi: n, tingkat keberhasilan, throughput (req/s),
     TTFB p50/p95/p99 gabungan dengan CI bootstrap, nilai per ronde, status cache,
     jumlah instans SSR unik.
  2. Rasio SSR/SSG untuk p50, p95, p99, dan throughput per ronde (rasio > 1 untuk
     latensi berarti SSR lebih lambat).
  3. Uji Mann-Whitney per tingkat (TTFB per request, koreksi Bonferroni) dengan ukuran efek
     Cliff's delta dan pergeseran Hodges-Lehmann (median selisih antarkelompok).
  4. Regresi linear p95 terhadap konkurensi per strategi (nilai per ronde) dan uji
     perbedaan kemiringan (interaksi strategi x konkurensi).
  5. Cold start: TTFB request pertama yang dilayani tiap instans SSR baru dibanding
     request lain pada instans yang sudah hangat.
  6. Gambar: persentil TTFB vs konkurensi, throughput vs konkurensi, ECDF, instans SSR.

Pemakaian:
  python analysis/analisis_beban.py results/load-test/<idRun> [--out <folder>]
"""
import argparse
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

SEED = 20261216
B = 5_000
WARNA = {"SSR": "#c2410c", "SSG": "#1d4ed8"}


def cliffs_delta(x, y):
    # Peluang x > y dikurangi peluang x < y, dihitung lewat statistik U.
    u = stats.mannwhitneyu(x, y).statistic
    return float(2 * u / (len(x) * len(y)) - 1)


def hodges_lehmann_dua_sampel(x, y, maks=4_000, rng=None):
    rng = rng or np.random.default_rng(SEED)
    xs = x if len(x) <= maks else rng.choice(x, maks, replace=False)
    ys = y if len(y) <= maks else rng.choice(y, maks, replace=False)
    return float(np.median(np.subtract.outer(xs, ys)))


def holm(p):
    p = np.asarray(p, float)
    urut = np.argsort(p)
    adj = np.empty_like(p)
    berjalan = 0.0
    for i, j in enumerate(urut):
        berjalan = max(berjalan, (len(p) - i) * p[j])
        adj[j] = min(1.0, berjalan)
    return adj


def ci_persentil(x, q, rng):
    idx = rng.integers(0, len(x), size=(B, len(x)))
    s = np.percentile(x[idx], q, axis=1)
    return [float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--out")
    a = ap.parse_args()
    out = a.out or os.path.join(a.folder, "analisis")
    os.makedirs(out, exist_ok=True)
    rng = np.random.default_rng(SEED)

    df = pd.read_csv(os.path.join(a.folder, "requests.csv"))
    meta = json.load(open(os.path.join(a.folder, "meta.json"), encoding="utf-8"))
    blok = pd.DataFrame(meta["blok"])
    df["ok"] = (df["status"] == 200) & df["galat"].isna()
    ok = df[df["ok"]]
    level = sorted(df["konkurensi"].unique())

    # Statistik per ronde (unit replikasi).
    per_ronde = (ok.groupby(["strategi", "konkurensi", "ronde"])["ttfb"]
                 .agg(p50=lambda s: s.quantile(0.5), p95=lambda s: s.quantile(0.95),
                      p99=lambda s: s.quantile(0.99), rerata="mean").reset_index())
    per_ronde = per_ronde.merge(blok[["strategi", "konkurensi", "ronde", "throughputRps", "instansUnik"]],
                                on=["strategi", "konkurensi", "ronde"])
    per_ronde.to_csv(os.path.join(out, "per-ronde.csv"), index=False)

    ringkasan, uji = [], []
    for c in level:
        x = ok[(ok.konkurensi == c) & (ok.strategi == "SSR")]["ttfb"].to_numpy(float)
        y = ok[(ok.konkurensi == c) & (ok.strategi == "SSG")]["ttfb"].to_numpy(float)
        for s, v in (("SSR", x), ("SSG", y)):
            semua = df[(df.konkurensi == c) & (df.strategi == s)]
            r = per_ronde[(per_ronde.konkurensi == c) & (per_ronde.strategi == s)]
            ringkasan.append({
                "konkurensi": int(c), "strategi": s, "n": int(len(semua)),
                "berhasil_persen": round(100 * semua["ok"].mean(), 2),
                "throughput_rps_rerata": round(r["throughputRps"].mean(), 1),
                "throughput_rps_per_ronde": r["throughputRps"].round(1).tolist(),
                "p50": round(float(np.percentile(v, 50)), 1), "p50_ci95": ci_persentil(v, 50, rng),
                "p95": round(float(np.percentile(v, 95)), 1), "p95_ci95": ci_persentil(v, 95, rng),
                "p99": round(float(np.percentile(v, 99)), 1), "p99_ci95": ci_persentil(v, 99, rng),
                "p95_per_ronde": r["p95"].round(1).tolist(),
                "cache": sorted(semua["cache"].dropna().unique().tolist()),
                "instans_unik_per_ronde": r["instansUnik"].tolist(),
            })
        rasio = {}
        for k in ("p50", "p95", "p99", "throughputRps"):
            rs = per_ronde[(per_ronde.konkurensi == c)].pivot(index="ronde", columns="strategi", values=k)
            q = (rs["SSR"] / rs["SSG"]).to_numpy()
            rasio[k] = {"per_ronde": np.round(q, 3).tolist(), "rerata": round(float(q.mean()), 3),
                        "SSR_lebih_buruk_di_semua_ronde": bool((q < 1).all() if k == "throughputRps" else (q > 1).all())}
        mw = stats.mannwhitneyu(x, y, alternative="two-sided")
        uji.append({"konkurensi": int(c), "mann_whitney_p": float(mw.pvalue),
                    "cliffs_delta": round(cliffs_delta(x, y), 3),
                    "hodges_lehmann_ms": round(hodges_lehmann_dua_sampel(x, y, rng=rng), 2),
                    "rasio_SSR_per_SSG": rasio})
    # Koreksi Bonferroni (sama dengan analisis konfirmatori Bab 3): p x jumlah tingkat.
    for u in uji:
        u["p_bonferroni"] = min(1.0, u["mann_whitney_p"] * len(uji))

    # Regresi p95 ~ konkurensi per strategi; uji beda kemiringan (z dari dua galat baku).
    regresi = {}
    for s in ("SSR", "SSG"):
        r = per_ronde[per_ronde.strategi == s]
        lr = stats.linregress(r["konkurensi"], r["p95"])
        regresi[s] = {"kemiringan_ms_per_pengguna": lr.slope, "galat_baku": lr.stderr,
                      "intersep": lr.intercept, "r2": lr.rvalue ** 2, "p": lr.pvalue,
                      "spearman_rho": float(stats.spearmanr(r["konkurensi"], r["p95"]).statistic)}
    z = (regresi["SSR"]["kemiringan_ms_per_pengguna"] - regresi["SSG"]["kemiringan_ms_per_pengguna"]) / np.hypot(
        regresi["SSR"]["galat_baku"], regresi["SSG"]["galat_baku"])
    regresi["beda_kemiringan"] = {"z": float(z), "p": float(2 * stats.norm.sf(abs(z)))}
    # Sensitivitas: kemiringan SSR tanpa satu ronde dengan p95 terbesar, agar terlihat apakah
    # beda kemiringan hanya ditentukan oleh satu titik ekstrem.
    r = per_ronde[per_ronde.strategi == "SSR"]
    r = r.drop(r["p95"].idxmax())
    lr = stats.linregress(r["konkurensi"], r["p95"])
    z = (lr.slope - regresi["SSG"]["kemiringan_ms_per_pengguna"]) / np.hypot(lr.stderr, regresi["SSG"]["galat_baku"])
    regresi["sensitivitas_tanpa_p95_SSR_terbesar"] = {
        "p95_dibuang_ms": float(per_ronde[per_ronde.strategi == "SSR"]["p95"].max()),
        "kemiringan_SSR_ms_per_pengguna": float(lr.slope), "galat_baku_SSR": float(lr.stderr),
        "z": float(z), "p": float(2 * stats.norm.sf(abs(z)))}

    # Cold start: request pertama tiap instans SSR (di seluruh run) vs request lain.
    ssr = ok[ok.strategi == "SSR"].sort_values("mulaiEpoch")
    pertama = ssr.drop_duplicates("instans", keep="first")
    sisa = ssr.drop(pertama.index)
    cold = {"jumlah_instans_SSR_unik": int(ssr["instans"].nunique()),
            "ttfb_request_pertama_instans_median": float(pertama["ttfb"].median()),
            "ttfb_request_lain_median": float(sisa["ttfb"].median()),
            "ttfb_request_pertama_instans_p95": float(pertama["ttfb"].quantile(0.95)),
            "mann_whitney_p": float(stats.mannwhitneyu(pertama["ttfb"], sisa["ttfb"]).pvalue)}

    ssr_render_unik = ssr["renderedAt"].nunique() / len(ssr)
    hasil = {"idRun": meta["idRun"], "mulai": meta["mulai"], "selesai": meta.get("selesai"),
             "total_request": int(len(df)), "berhasil": int(df["ok"].sum()),
             "ringkasan": ringkasan, "uji_per_tingkat": uji, "regresi_p95": regresi, "cold_start": cold,
             "bukti_render_SSR_per_request": {"proporsi_renderedAt_unik": ssr_render_unik},
             "bukti_SSG_statis": {"renderedAt_unik_SSG": int(ok[ok.strategi == "SSG"]["renderedAt"].nunique())}}
    with open(os.path.join(out, "hasil-beban.json"), "w", encoding="utf-8") as f:
        json.dump(hasil, f, indent=2, ensure_ascii=False, default=float)

    # Gambar.
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.4))
    for i, k in enumerate(("p50", "p95", "p99")):
        for s in ("SSR", "SSG"):
            r = per_ronde[per_ronde.strategi == s]
            g = r.groupby("konkurensi")[k]
            ax[i].plot(g.mean().index, g.mean().values, "o-", color=WARNA[s], label=s)
            ax[i].scatter(r["konkurensi"], r[k], color=WARNA[s], alpha=0.35, s=14)
        ax[i].set_xscale("log"); ax[i].set_xticks(level); ax[i].set_xticklabels(level)
        ax[i].set_title(f"TTFB {k} per tingkat konkurensi"); ax[i].set_xlabel("Pengguna bersamaan")
        ax[i].set_ylabel("ms"); ax[i].grid(alpha=0.3); ax[i].legend()
    fig.tight_layout(); fig.savefig(os.path.join(out, "persentil-ttfb.png"), dpi=200); plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    for s in ("SSR", "SSG"):
        r = per_ronde[per_ronde.strategi == s].groupby("konkurensi")
        ax[0].plot(r["throughputRps"].mean().index, r["throughputRps"].mean().values, "o-", color=WARNA[s], label=s)
    ax[0].set_title("Throughput"); ax[0].set_xlabel("Pengguna bersamaan"); ax[0].set_ylabel("request/detik")
    ax[0].set_xscale("log"); ax[0].set_xticks(level); ax[0].set_xticklabels(level); ax[0].grid(alpha=0.3); ax[0].legend()
    r = per_ronde[per_ronde.strategi == "SSR"].groupby("konkurensi")["instansUnik"].mean()
    ax[1].bar([str(c) for c in r.index], r.values, color=WARNA["SSR"])
    ax[1].set_title("Instans fungsi SSR yang aktif (rerata per ronde)"); ax[1].set_xlabel("Pengguna bersamaan")
    ax[1].grid(alpha=0.3, axis="y")
    fig.tight_layout(); fig.savefig(os.path.join(out, "throughput-instans.png"), dpi=200); plt.close(fig)

    fig, ax = plt.subplots(1, len(level), figsize=(3.3 * len(level), 3.6), sharey=True)
    for i, c in enumerate(level):
        for s in ("SSR", "SSG"):
            v = np.sort(ok[(ok.konkurensi == c) & (ok.strategi == s)]["ttfb"].to_numpy())
            ax[i].plot(v, np.arange(1, len(v) + 1) / len(v), color=WARNA[s], label=s)
        ax[i].set_xscale("log"); ax[i].set_title(f"{c} pengguna"); ax[i].set_xlabel("TTFB (ms)"); ax[i].grid(alpha=0.3)
    ax[0].set_ylabel("Proporsi kumulatif"); ax[0].legend()
    fig.tight_layout(); fig.savefig(os.path.join(out, "ecdf-ttfb.png"), dpi=200); plt.close(fig)

    # Cetak ringkas.
    print(f"Total {hasil['total_request']} request, berhasil {hasil['berhasil']}")
    print(pd.DataFrame(ringkasan)[["konkurensi", "strategi", "berhasil_persen", "throughput_rps_rerata",
                                   "p50", "p95", "p99", "instans_unik_per_ronde"]].to_string(index=False))
    for u in uji:
        print(f"c={u['konkurensi']}: p_bonferroni={u['p_bonferroni']:.2e}, Cliff d={u['cliffs_delta']}, HL={u['hodges_lehmann_ms']} ms, "
              f"rasio p95 {u['rasio_SSR_per_SSG']['p95']['per_ronde']}, throughput {u['rasio_SSR_per_SSG']['throughputRps']['per_ronde']}")
    print("Regresi p95:", json.dumps(regresi, default=float, indent=1))
    print("Cold start:", cold)
    print("Bukti render:", hasil["bukti_render_SSR_per_request"], hasil["bukti_SSG_statis"])
    print(f"Disimpan di {out}")


if __name__ == "__main__":
    main()
