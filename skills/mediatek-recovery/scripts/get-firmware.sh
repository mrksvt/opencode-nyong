#!/usr/bin/env bash
# ============================================================
#  get-firmware.sh — cari, unduh, ekstrak, dekripsi firmware
#
#  Subperintah:
#    plan <vendor> <model> [kode]   cetak kata kunci pencarian + syarat
#    download <url> [--sha256 X]     unduh ke arsip (SSD/internal)
#    extract <arsip>                 ekstrak .zip/.rar/.7z/.ofp/.ops
#    decrypt <file.ofp> [outdir]     dekripsi OFP MTK/QC (oppo_decrypt)
#    list                            tampilkan arsip & set terdekripsi
#
#  Aturan keselamatan:
#    - arsip besar -> SSD eksternal (workspace.sh)
#    - image yang akan DI-FLASH -> disk internal/cepat
#    - selalu cek anti-rollback SEBELUM menulis ke perangkat
#    - tolak arsip tanpa preloader/scatter yang konsisten
# ============================================================
set -uo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="${MTKCTL_HOME:-$HOME/.local/share/mediatek-recovery}"
PYBIN="${MTKCLIENT_DIR:-$DATA/bin/mtkclient}/.venv/bin/python"
DECRYPT_DIR="${OPPO_DECRYPT_DIR:-$DATA/bin/oppo_decrypt}"

G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; C=$'\e[36m'; D=$'\e[2m'; B=$'\e[1m'; N=$'\e[0m'
say() { printf '%s\n' "$*"; }

archive_dir() {
  local out
  out="$(bash "$SKILL_DIR/scripts/workspace.sh" need 0 2>/dev/null | awk -F= '/^WS_ARCHIVE=/{print $2}')"
  [ -n "$out" ] || out="$DATA/archive"
  mkdir -p "$out"
  printf '%s\n' "$out"
}

cmd_plan() {
  local vendor="${1:-}" model="${2:-}" code="${3:-}"
  [ -n "$vendor" ] && [ -n "$model" ] || {
    say "${R}pakai: get-firmware.sh plan <vendor> <model> [kode_model]${N}"; return 1; }

  local slug="${model// /_}"
  say "${C}${B}=== rencana pencarian firmware ===${N}"
  say "  vendor : $vendor"
  say "  model  : $model ${code:+($code)}"
  say ""
  say "${C}kata kunci pencarian (pakai websearch, bukan scraping)${N}"
  say "  1. \"$vendor $model $code firmware download\""
  say "  2. \"$vendor $model $code OFP firmware\""
  say "  3. \"$vendor ${slug} scatter firmware MTK\""
  say "  4. \"$vendor $model $code stock ROM\""
  say ""
  say "${C}format yang diterima${N}"
  say "  .ofp          -> dekripsi: get-firmware.sh decrypt <file.ofp>"
  say "  .zip/.rar/.7z -> ekstrak:  get-firmware.sh extract <arsip>"
  say "  set terdekripsi harus punya: auth_sv5.auth, preloader_*.bin,"
  say "  *_Android_scatter.txt, dan image per partisi"
  say ""
  say "${Y}syarat sebelum boleh di-flash${N}"
  say "  - versi preloader/boot chain >= level anti-rollback perangkat"
  say "    (baca dari expdb: ver:(verk,verc,otp)=(x,x,N) ok)"
  say "  - ukuran image <= ukuran partisi di GPT perangkat"
  say "  - sparse image dikonversi sebelum ditulis"
  say "  - arsip disimpan di SSD; staging flash di disk internal"
  say ""
  say "${D}verifikasi tiap kandidat dengan: mtkctl.py info --connect (GPT + soc)${N}"
}

cmd_download() {
  local url="" want_sha=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --sha256) want_sha="${2:-}"; shift 2 ;;
      *) url="$1"; shift ;;
    esac
  done
  [ -n "$url" ] || { say "${R}butuh URL${N}"; return 1; }
  case "$url" in
    http://*|https://*|ftp://*|magnet:*|*.torrent) ;;
    *) say "${R}URL tidak didukung: $url${N}"; return 1 ;;
  esac

  local dir name dst
  dir="$(archive_dir)"
  name="$(basename "${url%%\?*}")"
  [ -n "$name" ] || name="firmware.bin"
  dst="$dir/$name"

  say "${C}${B}=== unduh ===${N}"
  say "  url    : $url"
  say "  tujuan : $dst"
  say "${D}  arsip di SSD/eksternal; staging flash tetap di internal${N}"

  if ! command -v aria2c >/dev/null; then
    say "${R}aria2c tidak ada; pakai curl${N}"
    curl -fL --retry 3 -o "$dst" "$url" || return 1
  else
    aria2c -x8 -s8 -k1M --continue=true --summary-interval=30 \
           --console-log-level=warn --file-allocation=none \
           -d "$dir" -o "$name" "$url" || return 1
  fi

  local size
  size=$(stat -c%s "$dst" 2>/dev/null || echo 0)
  [ "$size" -gt 0 ] || { say "${R}file kosong${N}"; return 1; }
  say "${G}  selesai: $(numfmt --to=iec "$size")${N}"

  if [ -n "$want_sha" ]; then
    local got
    got=$(sha256sum "$dst" | awk '{print $1}')
    if [ "$got" = "$want_sha" ]; then
      say "${G}  sha256 cocok${N}"
    else
      say "${R}  sha256 TIDAK cocok${N}"
      say "    harap : $want_sha"
      say "    dapat : $got"
      return 1
    fi
  else
    say "${Y}  sha256 tidak diverifikasi (tidak ada --sha256)${N}"
  fi

  case "$dst" in
    *.ofp|*.ops) say "${D}  lanjut: get-firmware.sh decrypt $dst${N}" ;;
    *.zip|*.rar|*.7z) say "${D}  lanjut: get-firmware.sh extract $dst${N}" ;;
  esac
  printf '%s\n' "$dst"
}

cmd_extract() {
  local src="${1:-}"
  [ -f "$src" ] || { say "${R}tidak ada: $src${N}"; return 1; }
  local base out
  base="$(basename "$src")"
  out="$(dirname "$src")/${base%.*}"
  mkdir -p "$out"
  say "${C}${B}=== ekstrak ===${N}"
  say "  $src -> $out"
  case "$base" in
    *.zip) unzip -o -q "$src" -d "$out" ;;
    *.rar) unrar x -o+ -idq "$src" "$out/" ;;
    *.7z)  7z x -y -o"$out" "$src" >/dev/null ;;
    *) say "${R}format tidak dikenal: $base${N}"; return 1 ;;
  esac
  local rc=$?
  [ $rc -eq 0 ] || { say "${R}ekstrak gagal (rc=$rc)${N}"; return 1; }
  find "$out" -maxdepth 2 -type f -printf '  %10s  %p\n' | head -40
  say "${G}  selesai: $out${N}"
  # .ofp di dalam arsip
  find "$out" -maxdepth 2 -iname '*.ofp' | while IFS= read -r f; do
    say "${D}  ditemukan OFP: $f -> get-firmware.sh decrypt \"$f\"${N}"
  done
}

cmd_decrypt() {
  local src="${1:-}" out="${2:-}"
  [ -f "$src" ] || { say "${R}tidak ada: $src${N}"; return 1; }
  [ -f "$DECRYPT_DIR/ofp_mtk_decrypt.py" ] || {
    say "${R}oppo_decrypt tidak ada di $DECRYPT_DIR${N}"; return 1; }
  [ -n "$out" ] || out="$(dirname "$src")/$(basename "${src%.*}")-decrypted"
  mkdir -p "$out"
  say "${C}${B}=== dekripsi OFP ===${N}"
  say "  $src -> $out"
  local script="ofp_mtk_decrypt.py"
  case "$src" in
    *.ops) script="opscrypto.py" ;;
  esac
  if [ "$script" = "opscrypto.py" ]; then
    ( cd "$DECRYPT_DIR" && "$PYBIN" "$script" decrypt "$src" ) || return 1
  else
    ( cd "$DECRYPT_DIR" && "$PYBIN" "$script" "$src" "$out" ) || return 1
  fi
  say ""
  cmd_validate "$out"
}

cmd_validate() {
  local dir="${1:-}"
  [ -d "$dir" ] || { say "${R}bukan folder: $dir${N}"; return 1; }
  local miss=0
  say "${C}${B}=== validasi set firmware ===${N}"
  for f in auth_sv5.auth preloader_oppo6771_17331.bin; do
    if [ -f "$dir/$f" ]; then say "  ${G}ok${N}   $f"; else say "  ${Y}--${N}   $f"; miss=$((miss+1)); fi
  done
  local sc
  sc=$(find "$dir" -maxdepth 1 -iname '*scatter*.txt' | head -1)
  if [ -n "$sc" ]; then say "  ${G}ok${N}   $(basename "$sc")"; else say "  ${Y}--${N}   scatter"; miss=$((miss+1)); fi

  local n=0 total=0 sz
  while IFS= read -r img; do
    sz=$(stat -c%s "$img")
    total=$((total + sz)); n=$((n + 1))
  done < <(find "$dir" -maxdepth 1 -name '*.img' -o -maxdepth 1 -name '*.bin' | sort)
  say "  image: $n file, $(numfmt --to=iec "$total" 2>/dev/null || echo "$total")"

  if [ "$miss" -gt 0 ]; then
    say "${Y}  $miss komponen kunci tidak ditemukan; set mungkin belum lengkap${N}"
    return 1
  fi
  say "${G}  set tampak lengkap${N}"
  say "${D}  berikutnya: mtkctl.py info --connect (cocokkan GPT & SoC)${N}"
}

cmd_list() {
  local ad
  ad="$(archive_dir)"
  say "${C}${B}=== arsip ===${N}  $ad"
  find "$ad" -maxdepth 1 -type f -printf '  %12s  %f\n' 2>/dev/null | sort -k2 || true
  say ""
  say "${C}${B}=== set firmware di sistem ===${N}"
  "$PYBIN" "$SKILL_DIR/scripts/mtkctl.py" info 2>/dev/null | sed -n '/firmware lokal/,$p' | tail -n +2
}

main() {
  local sub="${1:-}"; shift || true
  case "$sub" in
    plan) cmd_plan "$@" ;;
    download) cmd_download "$@" ;;
    extract) cmd_extract "$@" ;;
    decrypt) cmd_decrypt "$@" ;;
    validate) cmd_validate "$@" ;;
    list) cmd_list ;;
    ""|-h|--help)
      sed -n '2,20p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      ;;
    *) say "${R}subperintah tidak dikenal: $sub${N}"; return 1 ;;
  esac
}

main "$@"
