#!/usr/bin/env bash
# ============================================================
#  usb-filter — monitor port USB MediaTek / mode boot
#
#  Dipasang sebagai systemd unit `usb-filter.service`.
#  Jalankan:  systemctl start usb-filter
#             journalctl -u usb-filter -f
#  Hentikan:  systemctl stop usb-filter
#
#  Kenapa dmesg, bukan hanya lsusb:
#    Perangkat yang gagal enumerate TIDAK muncul di lsusb, tetapi dmesg
#    tetap mencatat percobaannya:
#        usb 1-4: new high-speed USB device number 106 using xhci_hcd
#        usb 1-4: device descriptor read/64, error -110
#    Itu bukti SoC hidup dan PHY USB bekerja; firmware belum menjawab.
#    Tanpa dmesg, kondisi ini terlihat sama dengan "mati total".
#
#  Yang dibedakan:
#    tidak ada jejak port        -> VBUS tidak ada / SoC mati
#    high-speed tanpa found      -> SoC hidup, firmware hang/reset
#    22d9:0006                  -> preloader OPPO (jendela ~3 detik)
#    0e8d:0003                  -> MediaTek BROM, siap TP/flash
#    0e8d:20ff                  -> charge mode, baterai cukup
#    18d1/0bb4/05c6/2717/2a70   -> Android / recovery / fastboot
#
#  Opsi (bisa lewat environment unit):
#    USB_FILTER_LOG      file log (default: state dir/logs/usb-filter.log)
#    USB_FILTER_IDLE     interval heartbeat detik (default 60)
# ============================================================

set -u

STATE_DIR="${MTKCTL_STATE:-$HOME/.local/share/mediatek-recovery/state}"
LOG_DIR="${MTKCTL_LOGS:-$HOME/.local/share/mediatek-recovery/logs}"
LOG="${USB_FILTER_LOG:-$LOG_DIR/usb-filter.log}"
IDLE="${USB_FILTER_IDLE:-60}"

# mode sekali jalan: cetak kondisi sekarang lalu keluar (dipakai skill)
SNAPSHOT=0
DURATION=0
for arg in "$@"; do
  case "$arg" in
    --snapshot|-s) SNAPSHOT=1 ;;
    --help|-h)
      sed -n '2,30p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0 ;;
    --duration=*) DURATION="${arg#*=}" ;;
    [0-9]*) DURATION="$arg" ;;
    *)
      printf 'argumen tidak dikenal: %s\n' "$arg" >&2
      exit 1 ;;
  esac
done

mkdir -p "$LOG_DIR" "$STATE_DIR" 2>/dev/null

TS() { date '+%Y-%m-%d %H:%M:%S'; }
# tulis ke stdout (journal) DAN ke file log, supaya riwayat tetap ada
say() {
  local line
  line="[$(TS)] $*"
  printf '%s\n' "$line"
  printf '%s\n' "$line" >> "$LOG" 2>/dev/null
}
# ---------- helper ----------
classify_id() {
  case "$1" in
    0e8d:0003) echo "BROM — SIAP TP/FLASH" ;;
    0e8d:2000|0e8d:201d|0e8d:3000) echo "MTK PRELOADER/DA" ;;
    0e8d:20ff) echo "CHARGE MODE — baterai cukup" ;;
    22d9:0006) echo "PRELOADER OPPO — jendela ~3 detik" ;;
    18d1:*|0bb4:*|05c6:*|2717:*|2a70:*|22d9:*) echo "ANDROID / RECOVERY / FASTBOOT" ;;
    0e8d:*) echo "MTK LAINNYA" ;;
    *) echo "" ;;
  esac
}

mtk_ids() {
  lsusb 2>/dev/null | grep -oE 'ID [0-9a-f]{4}:[0-9a-f]{4}' \
    | sed 's/ID //' | grep -E '^(0e8d|22d9|18d1|0bb4|05c6|2717|2a70):' \
    | sort -u | tr '\n' ' '
}

# Snapshot perangkat USB yang sedang terhubung, per port.
# Kernel ini tidak menyediakan /sys/bus/usb/devices/usb*/usb*-port*/state,
# jadi dipakai entri perangkat: idVendor/idProduct + kecepatan.
port_snapshot() {
  local d p vid pid spd
  for d in /sys/bus/usb/devices/[0-9]*-[0-9]*; do
    [ -e "$d/idVendor" ] || continue
    p=$(basename "$d")
    vid=$(cat "$d/idVendor" 2>/dev/null)
    pid=$(cat "$d/idProduct" 2>/dev/null)
    spd=$(cat "$d/speed" 2>/dev/null)
    printf '%s=%s:%s@%s\n' "$p" "${vid,,}" "${pid,,}" "${spd:-?}"
  done | sort
}

# Port kosong: bandingkan jumlah port hub dengan perangkat yang hadir.
port_count() {
  local d tot=0 cur
  for d in /sys/bus/usb/devices/usb*; do
    [ -e "$d/maxchild" ] || continue
    cur=$(cat "$d/maxchild" 2>/dev/null || echo 0)
    tot=$((tot + cur))
  done
  printf '%s\n' "$tot"
}

port_present() {
  local n=0
  for d in /sys/bus/usb/devices/[0-9]*-[0-9]*; do
    [ -e "$d/idVendor" ] && n=$((n + 1))
  done
  printf '%s\n' "$n"
}

dmesg_usb_count() { dmesg 2>/dev/null | grep -c 'usb ' || true; }

# ---------- anak proses ----------
PIDS=()
cleanup() {
  local rc="${1:-0}"
  trap - TERM INT EXIT
  [ "$SNAPSHOT" -eq 0 ] && say "berhenti, membersihkan anak proses"
  for p in "${PIDS[@]:-}"; do
    [ -n "$p" ] && kill "$p" 2>/dev/null
  done
  wait 2>/dev/null
  # Berhenti karena SIGTERM/INT bukan kegagalan layanan.
  exit "$rc"
}
on_term() { cleanup 0; }
trap on_term TERM INT
trap 'cleanup 0' EXIT

# ---------- pembuka ----------
say "===== usb-filter mulai ====="
say "host        : $(uname -n)"
say "state dir   : $STATE_DIR"
say "log         : $LOG"
say "device MTK  : [$(mtk_ids)]"
say "port        : $(port_present) perangkat dari $(port_count) port hub"
port_snapshot | while IFS= read -r l; do say "  $l"; done
say ""
say "jejak USB terakhir di dmesg (konteks awal):"
dmesg 2>/dev/null | grep -iE 'usb [0-9]+-[0-9]+|usb usb[0-9]+-port' | tail -8 \
  | while IFS= read -r l; do say "  $l"; done
say ""

# ---------- mode snapshot: sekali jalan ----------
if [ "$SNAPSHOT" -eq 1 ]; then
  say "=== kesimpulan ==="
  ids="$(mtk_ids)"
  [ -z "$ids" ] && ids="kosong"
  say "device MTK : [$ids]"
  say "port       : $(port_present) perangkat dari $(port_count) port hub"
  port_snapshot | sed 's/^/  /'
  brom=0; pre=0; charge=0; android=0
  for id in $ids; do
    case "$id" in
      0e8d:0003) brom=1 ;;
      22d9:0006|0e8d:2000|0e8d:201d) pre=1 ;;
      0e8d:20ff) charge=1 ;;
      18d1:*|0bb4:*|05c6:*|2717:*|2a70:*|22d9:*) android=1 ;;
    esac
  done
  if [ "$brom" -eq 1 ]; then
    say "status     : BROM — siap sesi mtkclient (mtkctl.py info --connect --gate)"
  elif [ "$pre" -eq 1 ]; then
    say "status     : PRELOADER — jendela singkat; ulangi masuk BROM dengan TP"
  elif [ "$charge" -eq 1 ]; then
    say "status     : CHARGE MODE — SoC/preloader hidup, Android belum boot"
  elif [ "$android" -eq 1 ]; then
    say "status     : ANDROID/RECOVERY/FASTBOOT"
  else
    say "status     : tidak ada perangkat; periksa jejak dmesg di atas"
    say "             - tanpa jejak port  -> VBUS tidak masuk / SoC mati"
    say "             - ada 'error -110/71' -> SoC hidup, firmware tidak menjawab"
  fi
  say "=== selesai ==="
  exit 0
fi

say ">>> COLOK / CABUT KABEL PERANGKAT SEKARANG <<<"
say ""

# ---------- 1. dmesg follow ----------
# Baris kernel tetap dicatat walau perangkat gagal enumerate.
(
  dmesg --follow --since now --time-format iso 2>/dev/null \
    | stdbuf -oL grep --line-buffered -iE 'usb [0-9]+-[0-9]+|usb usb[0-9]+-port|xhci_hcd|usbhid' \
    | while IFS= read -r line; do
        note=""
        case "$line" in
          *"error -110"*|*"error -71"*|*"not responding to setup address"*|*"unable to enumerate"*)
            note="  ^^^ SoC hidup, firmware belum menjawab descriptor" ;;
          *"new high-speed USB device"*|*"new full-speed USB device"*|*"new SuperSpeed USB device"*)
            note="  ^^^ enumerasi baru" ;;
          *"disconnect"*)
            note="  ^^^ kabel dilepas" ;;
        esac
        say "dmesg  ${line}${note}"
      done
) &
PIDS+=($!)

# ---------- 2. udev monitor (opsional) ----------
# Socket /run/udev/control hanya bisa dibaca root. Kalau unit dijalankan
# sebagai root, event udev memberi VID/PID final; kalau bukan, dilewati dan
# polling lsusb yang mengambil alih.
if [ -r /run/udev/control ]; then
  say "udev monitor: aktif"
  (
    udevadm monitor --udev --subsystem-match=usb --property 2>/dev/null \
      | stdbuf -oL awk '
          BEGIN { act=""; dev=""; vid=""; pid=""; prod=""; ser="" }
          /^UDEV / { act=$0; sub(/^UDEV[[:space:]]+\[[^]]*\][[:space:]]+/,"",act) }
          /^ACTION=/ { a=$0; sub(/^ACTION=/,"",a); act=a }
          /^DEVPATH=/ { d=$0; sub(/^DEVPATH=/,"",d); dev=d }
          /^ID_VENDOR_ID=/ { v=$0; sub(/^ID_VENDOR_ID=/,"",v); vid=v }
          /^ID_MODEL_ID=/ { m=$0; sub(/^ID_MODEL_ID=/,"",m); pid=m }
          /^ID_MODEL_FROM_DATABASE=/ { p=$0; sub(/^ID_MODEL_FROM_DATABASE=/,"",p); prod=p }
          /^ID_SERIAL_SHORT=/ { s=$0; sub(/^ID_SERIAL_SHORT=/,"",s); ser=s }
          /^$/ {
            if (act != "" && vid != "" && pid != "") {
              printf "udev   %-8s %s:%s  %s  %s  %s\n", act, tolower(vid), tolower(pid), dev, prod, ser
              fflush()
            }
            act=""; dev=""; vid=""; pid=""; prod=""; ser=""
          }
        ' \
      | while IFS= read -r line; do
          id=$(printf '%s' "$line" | awk '{print $3}')
          c=$(classify_id "$id")
          if [ -n "$c" ]; then
            say "$line"
            say "         ^^^ $c"
          fi
        done
  ) &
  PIDS+=($!)
else
  say "udev monitor: dilewati (socket /run/udev/control bukan milik user ini; polling lsusb dipakai)"
fi

# ---------- 3. polling state ----------
(
  PREV_PORT="$(port_snapshot)"
  PREV_DEV="$(mtk_ids)"
  PREV_N="$(dmesg_usb_count)"
  t=0
  while :; do
    sleep 1
    t=$((t + 1))

    CUR_PORT="$(port_snapshot)"
    CUR_DEV="$(mtk_ids)"
    CUR_N="$(dmesg_usb_count)"

    if [ "$CUR_PORT" != "$PREV_PORT" ]; then
      # tampilkan hanya perangkat yang muncul/hilang, bukan seluruh daftar
      diff <(printf '%s\n' "$PREV_PORT") <(printf '%s\n' "$CUR_PORT") \
        | grep -E '^[<>]' | while IFS= read -r l; do
            tag="${l%% *}"
            body="${l#* }"
            case "$tag" in
              '>') say "device + ${body}" ;;
              '<') say "device - ${body}" ;;
            esac
          done
      PREV_PORT="$CUR_PORT"
    fi

    if [ "$CUR_N" != "$PREV_N" ]; then
      PREV_N="$CUR_N"
    fi

    if [ "$CUR_DEV" != "$PREV_DEV" ]; then
      say "device [${PREV_DEV:-kosong}] -> [${CUR_DEV:-kosong}]"
      for id in $CUR_DEV; do
        c=$(classify_id "$id")
        [ -n "$c" ] && say "         ^^^ $id  $c"
      done
      PREV_DEV="$CUR_DEV"
    fi

    if [ "$IDLE" -gt 0 ] && [ $((t % IDLE)) -eq 0 ]; then
      say "idle   ${t}s | perangkat=$(port_present)/$(port_count) | dev=[${CUR_DEV:-kosong}] | dmesg_usb=${CUR_N}"
    fi
  done
) &
PIDS+=($!)

# ---------- tunggu sampai dihentikan ----------
if [ "$DURATION" -gt 0 ]; then
  say "batas waktu ${DURATION}s"
  sleep "$DURATION"
  cleanup 0
  exit 0
fi
wait
