#!/usr/bin/env bash
# ============================================================
#  doctor.sh — cek kesehatan host, tool, dan aset
#
#  Hanya membaca. Tidak menyentuh perangkat.
#  Keluar 0 bila tidak ada masalah merah, 1 bila ada.
#
#  Cek:
#    - tool wajib (python, simg2img, aria2c, lsusb, dmesg, unzip/unrar/7z)
#    - mtkclient + venv + import
#    - oppo_decrypt
#    - hak baca dmesg, grup plugdev
#    - ruang disk (workspace.sh)
#    - state: gpt.json, cadangan preloader
#    - firmware lokal
#    - unit usb-filter
# ============================================================
set -uo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="${MTKCTL_HOME:-$HOME/.local/share/mediatek-recovery}"
PYBIN="${MTKCLIENT_DIR:-$DATA/bin/mtkclient}/.venv/bin/python"

G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; D=$'\e[2m'; B=$'\e[1m'; N=$'\e[0m'
bad=0; warn=0

ok()   { printf '  %sok%s    %s\n' "$G" "$N" "$*"; }
warn() { printf '  %swarn%s  %s\n' "$Y" "$N" "$*"; warn=$((warn + 1)); }
fail() { printf '  %sfail%s  %s\n' "$R" "$N" "$*"; bad=$((bad + 1)); }
head2() { printf '\n%s%s%s\n' "$B" "$*" "$N"; }

head2 "== tool wajib =="
for t in bash python3 simg2img lsusb dmesg stdbuf awk grep sed sort; do
  if command -v "$t" >/dev/null 2>&1; then ok "$t"; else fail "$t tidak ada"; fi
done
for t in aria2c unzip; do
  if command -v "$t" >/dev/null 2>&1; then ok "$t"; else warn "$t tidak ada (unduh/ekstrak terbatas)"; fi
done
for t in unrar 7z; do
  if command -v "$t" >/dev/null 2>&1; then ok "$t"; else warn "$t tidak ada (arsip .rar/.7z tidak bisa dibuka)"; fi
done

head2 "== mtkclient =="
if [ -x "$PYBIN" ]; then
  ok "venv python: $PYBIN"
  if "$PYBIN" -c "import usb, Crypto, serial, capstone" 2>/dev/null; then
    ok "dependensi mtkclient dapat di-import"
  else
    fail "dependensi mtkclient gagal di-import"
  fi
  if [ -f "${MTKCLIENT_DIR:-$DATA/bin/mtkclient}/mtkclient/Library/DA/mtk_da_handler.py" ]; then
    ok "source mtkclient lengkap"
  else
    fail "source mtkclient tidak lengkap"
  fi
else
  fail "venv mtkclient tidak ada: $PYBIN"
fi

head2 "== oppo_decrypt =="
OD="${OPPO_DECRYPT_DIR:-$DATA/bin/oppo_decrypt}"
if [ -f "$OD/ofp_mtk_decrypt.py" ]; then
  ok "ofp_mtk_decrypt.py"
  if [ -x "$PYBIN" ] && "$PYBIN" -c "import docopt" 2>/dev/null; then
    ok "docopt tersedia"
  else
    warn "docopt tidak ada; jalankan: $PYBIN -m pip install docopt"
  fi
else
  warn "oppo_decrypt tidak ada di $OD"
fi

head2 "== akses kernel =="
if dmesg >/dev/null 2>&1; then ok "dmesg dapat dibaca"; else fail "dmesg tidak dapat dibaca (dmesg_restrict)"; fi
if [ -r /run/udev/control ]; then
  ok "udev monitor tersedia (root)"
else
  warn "udev monitor tidak tersedia untuk user ini; polling lsusb dipakai"
fi
if id -nG | tr ' ' '\n' | grep -qx plugdev; then ok "grup plugdev"; else warn "tidak di grup plugdev"; fi

head2 "== ruang disk =="
bash "$SKILL_DIR/scripts/workspace.sh" status

head2 "== state perangkat =="
DEV="${MTKCTL_DEVICE:-}"
if [ -n "$DEV" ]; then
  STATE="$DATA/state/$(basename "$DEV")"
  PROF="$SKILL_DIR/devices/$(basename "$DEV")/profile.json"
  ok "profil aktif: $(basename "$DEV")"
else
  STATE="$DATA/state"
  PROF=""
  warn "MTKCTL_DEVICE tidak diset: state global, gpt.json antar perangkat bisa tercampur"
fi
BR=0x80000
if [ -n "$PROF" ] && [ -f "$PROF" ]; then
  v=$("$PYBIN" -c 'import json,sys;print(json.load(open(sys.argv[1]))["boot_region"])' "$PROF" 2>/dev/null || true)
  [ -n "$v" ] && BR=$v && ok "boot region profil: $BR"
fi
if [ -f "$STATE/gpt.json" ]; then
  n=$(grep -c '"offset"' "$STATE/gpt.json" 2>/dev/null || echo 0)
  ok "gpt.json ($n partisi) di $STATE"
else
  warn "gpt.json belum ada di $STATE (jalankan: mtkctl.py info --connect)"
fi
for pt in boot1 boot2; do
  f="$STATE/preloader/preloader-$pt.bin"
  if [ -f "$f" ]; then
    if "$PYBIN" - "$f" "$BR" <<'EOF' 2>/dev/null
import sys
d = open(sys.argv[1], "rb").read()
want = int(sys.argv[2], 0)
sys.exit(0 if len(d) == want and d.startswith(b"EMMC_BOOT")
         and d[0x200:0x205] == b"BRLYT" and d[0x800:0x803] == b"MMM" else 1)
EOF
    then ok "cadangan preloader $pt valid"
    else fail "cadangan preloader $pt rusak/tidak valid (harap 0x$(printf %x $((BR))))"
    fi
  else
    warn "cadangan preloader $pt belum ada"
  fi
done

head2 "== firmware lokal =="
if [ -x "$PYBIN" ]; then
  "$PYBIN" "$SKILL_DIR/scripts/mtkctl.py" info 2>/dev/null \
    | sed -n '/firmware lokal/,$p' | tail -n +2 | sed 's/^/  /'
else
  warn "tidak bisa memindai firmware tanpa venv mtkclient"
fi

head2 "== unit usb-filter =="
if systemctl list-unit-files usb-filter.service >/dev/null 2>&1 \
   && systemctl cat usb-filter.service >/dev/null 2>&1; then
  st=$(systemctl is-active usb-filter.service 2>/dev/null || true)
  ok "unit terpasang (active=$st)"
else
  warn "unit belum terpasang: bash $SKILL_DIR/scripts/install-usb-filter.sh"
fi

printf '\n'
if [ "$bad" -gt 0 ]; then
  printf '%s%d masalah keras, %d peringatan%s\n' "$R$B" "$bad" "$warn" "$N"
  exit 1
fi
printf '%s%s%d peringatan, tidak ada masalah keras%s\n' "$G" "$B" "$warn" "$N"
exit 0
