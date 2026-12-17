#!/usr/bin/env bash
# Variasi kondisi jaringan (revisi pascasidang): tiga sesi Lighthouse berpasangan,
# 13 pasangan per profil, urutan seimbang, seed 601-603, Chrome for Testing 156.
# Dijalankan setelah uji cold start selesai agar tidak ada request lain ke situs.
set -e
cd "$(dirname "$0")/.."
# Lokasi chrome.exe Chrome for Testing 156.0.8078.80 (unduh dari
# https://googlechromelabs.github.io/chrome-for-testing/), misalnya:
#   CHROME_PATH="C:/chrome-for-testing-156/chrome-win64/chrome.exe" bash experiment/jalankan-jaringan.sh
CHROME="${CHROME_PATH:?Atur CHROME_PATH ke chrome.exe Chrome for Testing 156.0.8078.80}"
BASE="https://skripsi-ssr-ssrg.vercel.app"
i=0
for profil in cepat bawaan lambat; do
  i=$((i + 1))
  node experiment/run-audits.mjs --base-url "$BASE" --mode jaringan --pairs 13 \
    --session "jaringan-$profil" --seed "60$i" --order seimbang --profil "$profil" \
    --chrome-path "$CHROME"
done
