"""Apakah selisih SSR - SSG pada data utama dapat dibuat normal?

Pertanyaan sidang: "tentukan bagaimana data bisa menjadi normal". Skrip ini
memeriksa tiga cara yang lazim dipakai untuk menormalkan data, lalu menguji
hasilnya dengan uji Shapiro-Wilk (p > 0,05 berarti tidak ada bukti menyimpang
dari normal):

  1. Data asli: selisih D = SSR - SSG (ms).
  2. Transformasi logaritma: ln(SSR / SSG). Logaritma tidak dapat diterapkan
     langsung pada D karena D bernilai negatif dan nol, sehingga yang
     ditransformasi adalah rasio kedua waktu.
  3. Transformasi Yeo-Johnson: perluasan Box-Cox yang dapat menerima nilai
     negatif dan nol; parameter lambda dipilih otomatis (maximum likelihood).
  4. Tanpa selisih ekstrem (di luar Q1 - 3 IQR atau Q3 + 3 IQR), yaitu
     definisi yang sama dengan analisis sensitivitas Bab 4. Ini bukan cara yang
     sah untuk analisis utama karena membuang pengukuran, tetapi menunjukkan
     dari mana ketidaknormalan berasal.

Pemakaian:
  python analysis/uji_normalitas.py [--pasangan results/analisis/pasangan.csv]
Keluaran: results/analisis/uji-normalitas.json
"""
import argparse
import json
import os

import numpy as np
import pandas as pd
from scipy import stats


def ringkas(x):
    x = np.asarray(x, dtype=float)
    return {"n": int(len(x)), "shapiro_W": float(stats.shapiro(x).statistic),
            "shapiro_p": float(stats.shapiro(x).pvalue), "skewness": float(stats.skew(x)),
            "normal_pada_0_05": bool(stats.shapiro(x).pvalue > 0.05)}


def tanpa_ekstrem(x):
    x = np.asarray(x, dtype=float)
    q1, q3 = np.percentile(x, [25, 75])
    iqr = q3 - q1
    simpan = (x >= q1 - 3 * iqr) & (x <= q3 + 3 * iqr)
    return x[simpan], int((~simpan).sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasangan", default="results/analisis/pasangan.csv")
    ap.add_argument("--out", default="results/analisis")
    a = ap.parse_args()

    df = pd.read_csv(a.pasangan)
    hasil = {}
    for m in ("ttfb", "fcp", "lcp"):
        ssr = df[f"{m}_SSR"].to_numpy(float)
        ssg = df[f"{m}_SSG"].to_numpy(float)
        d = ssr - ssg
        log_rasio = np.log(ssr / ssg)
        yj, lam = stats.yeojohnson(d)
        d_bersih, dibuang = tanpa_ekstrem(d)
        hasil[m] = {
            "asli": ringkas(d),
            "log_rasio": ringkas(log_rasio),
            "yeo_johnson": {**ringkas(yj), "lambda": float(lam)},
            "tanpa_ekstrem_3iqr": {**ringkas(d_bersih), "pasangan_dibuang": dibuang},
            "jumlah_selisih_negatif": int((d < 0).sum()),
            "jumlah_selisih_nol": int((d == 0).sum()),
        }

    os.makedirs(a.out, exist_ok=True)
    tujuan = os.path.join(a.out, "uji-normalitas.json")
    with open(tujuan, "w", encoding="utf-8") as f:
        json.dump(hasil, f, indent=2, ensure_ascii=False)
    for m, h in hasil.items():
        print(f"{m.upper():4s} asli p={h['asli']['shapiro_p']:.2g} | log rasio p={h['log_rasio']['shapiro_p']:.2g}"
              f" | Yeo-Johnson p={h['yeo_johnson']['shapiro_p']:.2g}"
              f" | tanpa ekstrem ({h['tanpa_ekstrem_3iqr']['pasangan_dibuang']} dibuang) p={h['tanpa_ekstrem_3iqr']['shapiro_p']:.2g}")
    print(f"Tersimpan: {tujuan}")


if __name__ == "__main__":
    main()
