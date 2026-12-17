"""Hitung ulang TTFB, FCP, dan LCP dari stempel waktu mentah Chrome.

Setiap laporan JSON Lighthouse data utama menyimpan stempel waktu peristiwa
dalam mikrodetik dengan acuan waktu yang sama (audit ``metrics``):

  observedTimeOriginTs              awal navigasi (t0)
  timeToFirstByteTs                 byte pertama respons dokumen diterima
  observedFirstContentfulPaintTs    konten pertama digambar
  observedLargestContentfulPaintTs  kandidat LCP terakhir digambar

Setiap metrik dihitung sebagai (stempel waktu - t0) / 1000, dalam milidetik,
lalu dibandingkan dengan nilai yang dilaporkan Lighthouse dan dengan nilai di
runs.csv yang dipakai analisis (Subbab Variabel dan Faktor Kontrol, Bab 3).

Pakai:    python analysis/hitung_ulang_metrik.py
Keluaran: results/analisis/hitung-ulang-metrik.csv
          results/analisis/hitung-ulang-metrik.json
"""

import csv
import gzip
import json
import math
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
SESI = ["main-1", "main-2", "main-3"]
KELUARAN = AKAR / "results" / "analisis"

STEMPEL = {  # metrik: stempel waktu mentah Chrome
    "ttfb": "timeToFirstByteTs",
    "fcp": "observedFirstContentfulPaintTs",
    "lcp": "observedLargestContentfulPaintTs",
}
LIGHTHOUSE = {"ttfb": "timeToFirstByte",
              "fcp": "firstContentfulPaint",
              "lcp": "largestContentfulPaint"}


def hitung_metrik(lhr):
    """Metrik (ms) = (stempel waktu - t0) / 1000."""
    m = lhr["audits"]["metrics"]["details"]["items"][0]
    t0 = m["observedTimeOriginTs"]  # awal navigasi
    return {nama: (m[ts] - t0) / 1000
            for nama, ts in STEMPEL.items()}


def nilai_lighthouse(lhr):
    """Nilai yang dilaporkan Lighthouse, sudah dibulatkan ke milidetik."""
    m = lhr["audits"]["metrics"]["details"]["items"][0]
    return {nama: m[kunci] for nama, kunci in LIGHTHOUSE.items()}


def bulatkan(x):
    """Pembulatan ke milidetik terdekat seperti Math.round pada JavaScript."""
    return math.floor(x + 0.5)


def main():
    baris = []
    for sesi in SESI:
        folder = AKAR / "results" / sesi
        with open(folder / "runs.csv", encoding="utf-8", newline="") as f:
            for run in csv.DictReader(f):
                if run["pasanganValid"] != "true":
                    continue
                with gzip.open(folder / "raw" / run["berkasLhr"], "rt", encoding="utf-8") as g:
                    lhr = json.load(g)
                b = {"sesi": sesi, "blok": int(run["blok"]), "kondisi": run["kondisi"],
                     "berkasLhr": run["berkasLhr"]}
                hitung, laporan = hitung_metrik(lhr), nilai_lighthouse(lhr)
                for nama in STEMPEL:
                    sama = (bulatkan(hitung[nama]) == laporan[nama]
                            == float(run[nama]))
                    b[f"{nama}_hitung"] = round(hitung[nama], 3)
                    b[f"{nama}_lighthouse"] = laporan[nama]
                    b[f"{nama}_csv"] = float(run[nama])
                    b[f"{nama}_sama"] = sama
                baris.append(b)

    ringkasan = {"jumlah_laporan": len(baris), "metrik": {}}
    for nama in STEMPEL:
        selisih = [abs(b[f"{nama}_hitung"] - b[f"{nama}_lighthouse"]) for b in baris]
        ringkasan["metrik"][nama] = {
            "sama_setelah_pembulatan": sum(b[f"{nama}_sama"] for b in baris),
            "selisih_mutlak_maks_ms": round(max(selisih), 3),
        }

    KELUARAN.mkdir(parents=True, exist_ok=True)
    with open(KELUARAN / "hitung-ulang-metrik.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(baris[0].keys()))
        w.writeheader()
        w.writerows(baris)
    with open(KELUARAN / "hitung-ulang-metrik.json", "w", encoding="utf-8") as f:
        json.dump(ringkasan, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(json.dumps(ringkasan, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
