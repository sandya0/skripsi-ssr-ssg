"""Analisis uji cold start SSR vs SSG (experiment/cold-start.mjs).

Per probe j dan strategi k: penalti C_kj = TTFB request pertama - TTFB request kedua
(keduanya dengan koneksi baru). Analisis:
  1. Ringkasan per lama jeda: median TTFB pertama/kedua, median penalti, dan proporsi
     probe yang dilayani instans SSR baru.
  2. Uji Wilcoxon signed-rank pada (C_SSR - C_SSG) antarprobe (berpasangan per probe).
  3. Korelasi Spearman antara penalti dan lama jeda per strategi.
  4. Selisih SSR - SSG pada request kedua (kondisi hangat, koneksi baru) sebagai
     pembanding selisih TTFB pada uji beban dan Lighthouse.

Pemakaian:
  python analysis/analisis_coldstart.py results/cold-start/<id> [--out <folder>]
"""
import argparse
import json
import os

import numpy as np
import pandas as pd
from scipy import stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="+", help="satu atau lebih folder run (run asli dan lanjutannya)")
    ap.add_argument("--out")
    a = ap.parse_args()
    out = a.out or os.path.join(a.folder[-1], "analisis")
    os.makedirs(out, exist_ok=True)

    df = pd.concat([pd.read_csv(os.path.join(f, "probe.csv")) for f in a.folder], ignore_index=True)
    df = df[(df["status"] == 200) & df["galat"].isna()]
    lebar = df.pivot_table(index=["probe", "jedaMenit", "strategi"], columns="request",
                           values="ttfb").reset_index()
    lebar["penalti"] = lebar["pertama"] - lebar["kedua"]
    baru = (df[(df.strategi == "SSR") & (df.request == "pertama")]
            .set_index("probe")["instansBaru"].astype(str).str.lower() == "true")

    ringkas = []
    for g, d in lebar.groupby("jedaMenit"):
        baris = {"jeda_menit": int(g)}
        for s in ("SSR", "SSG"):
            x = d[d.strategi == s]
            baris[f"{s}_pertama_median"] = round(float(x["pertama"].median()), 1)
            baris[f"{s}_kedua_median"] = round(float(x["kedua"].median()), 1)
            baris[f"{s}_penalti_median"] = round(float(x["penalti"].median()), 1)
        probes = d["probe"].unique()
        baris["SSR_instans_baru"] = f"{int(baru.reindex(probes).fillna(False).sum())}/{len(probes)}"
        ringkas.append(baris)

    p = lebar.pivot(index="probe", columns="strategi", values="penalti").dropna()
    selisih_penalti = p["SSR"] - p["SSG"]
    wil = stats.wilcoxon(selisih_penalti)
    k2 = lebar.pivot(index="probe", columns="strategi", values="kedua").dropna()
    selisih_hangat = k2["SSR"] - k2["SSG"]
    hasil = {
        "n_probe": int(len(p)),
        "ringkasan_per_jeda": ringkas,
        "penalti_median": {s: float(p[s].median()) for s in ("SSR", "SSG")},
        "penalti_SSR_minus_SSG": {"median": float(selisih_penalti.median()), "wilcoxon_p": float(wil.pvalue),
                                  "SSR_lebih_besar": int((selisih_penalti > 0).sum())},
        "spearman_penalti_vs_jeda": {
            s: {"rho": float(r.statistic), "p": float(r.pvalue)}
            for s in ("SSR", "SSG")
            for r in [stats.spearmanr(lebar[lebar.strategi == s]["jedaMenit"], lebar[lebar.strategi == s]["penalti"])]},
        "instans_SSR_baru": f"{int(baru.sum())}/{len(baru)}",
        "selisih_hangat_koneksi_baru_SSR_minus_SSG": {
            "median": float(selisih_hangat.median()),
            "wilcoxon_p": float(stats.wilcoxon(selisih_hangat).pvalue)},
    }
    with open(os.path.join(out, "hasil-coldstart.json"), "w", encoding="utf-8") as f:
        json.dump(hasil, f, indent=2, ensure_ascii=False)
    print(pd.DataFrame(ringkas).to_string(index=False))
    print(json.dumps({k: v for k, v in hasil.items() if k != "ringkasan_per_jeda"}, indent=1))
    print(f"Disimpan di {out}")


if __name__ == "__main__":
    main()
