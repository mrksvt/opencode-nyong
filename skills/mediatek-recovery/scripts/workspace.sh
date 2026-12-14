#!/usr/bin/env bash
# ============================================================
#  workspace.sh — pilih lokasi kerja & staging berdasarkan ruang
#
#  Aturan (dari pengalaman perbaikan OPPO F7):
#    - Image yang SEDANG di-flash harus di disk internal (atau SSD
#      eksternal yang bukan bus yang sama dengan perangkat).
#    - Arsip/backup besar boleh di SSD eksternal.
#    - Kalau internal tidak cukup DAN eksternal tidak ada -> STOP.
#
#  Pakai:
#    eval "$(workspace.sh need 9000000000)"     # butuh 9 GB
#    workspace.sh status
#    workspace.sh dirs
#
#  Output `need` berupa variabel shell:
#    WS_STAGING=...   WS_ARCHIVE=...   WS_MODE=internal|external|stop
# ============================================================
set -uo pipefail

DATA="${MTKCTL_HOME:-$HOME/.local/share/mediatek-recovery}"
INT_BASE="${MTKCTL_INT_BASE:-$DATA}"
EXT_ROOTS=(
  "${MTKCTL_EXT_BASE:-}"
  /media/$USER/backup1
  /media/$USER/mumba-build1
  /mnt/*ssd*
  /mnt/*nvme*
  /run/media/$USER/*
)
INT_MIN_FREE=$((3 * 1024 * 1024 * 1024))   # cadangan minimum setelah staging

avail() { df --output=avail -B1 "$1" 2>/dev/null | tail -1 | tr -d ' '; }

pick_ext() {
  local r a best="" best_a=0
  for r in "${EXT_ROOTS[@]}"; do
    [ -n "$r" ] || continue
    # glob yang tidak match tetap literal
    [ -d "$r" ] || continue
    [ -w "$r" ] || continue
    a=$(avail "$r") || continue
    [ -n "$a" ] || continue
    # lewati kalau path ini sebenarnya bagian dari filesystem internal /home
    if [ "$(df --output=target "$r" | tail -1)" = "/" ]; then continue; fi
    if [ "$a" -gt "$best_a" ]; then best="$r"; best_a="$a"; fi
  done
  [ -n "$best" ] && printf '%s\n' "$best"
}

stat_line() {
  local path="$1" label="$2" a
  a=$(avail "$path" 2>/dev/null)
  [ -n "$a" ] || { printf '  %-10s %s (tidak ada)\n' "$label" "$path"; return; }
  awk -v l="$label" -v p="$path" -v b="$a" \
    'BEGIN { printf "  %-10s %-42s bebas %5.1f GB\n", l, p, b/1073741824 }'
}

mode="${1:-status}"
need="${2:-0}"

case "$mode" in
  status)
    echo "== lokasi kerja =="
    stat_line "$INT_BASE" internal
    ext="$(pick_ext || true)"
    if [ -n "$ext" ]; then stat_line "$ext" external; else echo "  external   -"; fi
    echo "  butuh      $need byte"
    ;;

  need)
    mkdir -p "$INT_BASE/staging" "$INT_BASE/state" 2>/dev/null
    int_a=$(avail "$INT_BASE")
    ext="$(pick_ext || true)"
    ext_a=0
    [ -n "$ext" ] && ext_a=$(avail "$ext")

    if [ -n "$int_a" ] && [ "$int_a" -ge $((need + INT_MIN_FREE)) ]; then
      echo "WS_MODE=internal"
      echo "WS_STAGING=$INT_BASE/staging"
      echo "WS_ARCHIVE=${ext:-$INT_BASE/archive}"
      exit 0
    fi

    if [ -n "$ext" ] && [ "$ext_a" -ge "$need" ]; then
      echo "WS_MODE=external"
      echo "WS_STAGING=$ext/mediatek-recovery-staging"
      echo "WS_ARCHIVE=$ext/mediatek-recovery-fw"
      mkdir -p "$ext/mediatek-recovery-staging" "$ext/mediatek-recovery-fw" 2>/dev/null
      exit 0
    fi

    echo "WS_MODE=stop"
    echo "WS_STAGING="
    echo "WS_ARCHIVE="
    {
      echo "STOP: ruang tidak cukup untuk ${need} byte"
      echo "  internal bebas: $(( ${int_a:-0} / 1073741824 )) GB (butuh $(( (need + INT_MIN_FREE) / 1073741824 )) GB)"
      if [ -n "$ext" ]; then
        echo "  external bebas: $(( ${ext_a:-0} / 1073741824 )) GB di $ext"
      else
        echo "  external: tidak ada SSD/media terpasang"
      fi
      echo "  Tindakan: kosongkan internal, atau pasang SSD eksternal."
    } >&2
    exit 2
    ;;

  dirs)
    mkdir -p "$INT_BASE"/{state,logs,staging,state/dumps,state/preloader}
    "$0" need "${2:-0}"
    ;;

  *)
    echo "mode tidak dikenal: $mode" >&2
    echo "pakai: workspace.sh [status|need <byte>|dirs]" >&2
    exit 1
    ;;
esac
