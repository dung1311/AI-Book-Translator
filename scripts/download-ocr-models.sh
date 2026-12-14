#!/usr/bin/env bash
# Downloads the RapidOCR 3.10 torch models used for scanned pages into models/rapidocr
# and verifies their SHA-256 checksums.
set -euo pipefail

base="https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0"
dest="${1:-models/rapidocr}"
mkdir -p "$dest"

download() {
  local url="$1" sha="$2" name
  name="$(basename "$url")"
  if [[ ! -f "$dest/$name" ]] || ! echo "$sha  $dest/$name" | sha256sum --check --status; then
    curl --fail --location --silent --show-error --output "$dest/$name" "$url"
  fi
  echo "$sha  $dest/$name" | sha256sum --check
}

download "$base/torch/PP-OCRv6/det/PP-OCRv6_det_medium.pth" \
  40c40ff2d432888f53697d73b37d8b280c65ad66696d6412834a90b40cebc81d
download "$base/torch/PP-OCRv6/rec/PP-OCRv6_rec_medium.pth" \
  c2a2a7aa73892e1efc90cccd2aecc7e670ce01610490bbef7626abb3a3df52aa
download "$base/torch/PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_mobile.pth" \
  bfe13860824b3365c0c7f7ccfcddc8ff11645c60051739ff18bc9913f60c98e1
download "$base/paddle/PP-OCRv6/rec/PP-OCRv6_rec_medium/ppocrv6_dict.txt" \
  b5f2bfe2bdd9448429e3e82b51c789775d9b42f2403d082b00662eb77e401c5d
