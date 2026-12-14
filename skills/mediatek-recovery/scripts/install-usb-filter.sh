#!/usr/bin/env bash
# ============================================================
#  install-usb-filter.sh — pasang `usb-filter.service` (systemd)
#
#  Butuh sudo sekali. Setelah itu:
#     systemctl start usb-filter
#     journalctl -u usb-filter -f
#     systemctl stop usb-filter
#
#  Aman diulang: unit ditulis ulang, lalu daemon-reload.
#  Tidak mengaktifkan autostart kecuali diminta dengan --enable.
# ============================================================
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_SRC="$SKILL_DIR/system/usb-filter.service"
UNIT_DST="/etc/systemd/system/usb-filter.service"

[ -f "$UNIT_SRC" ] || { echo "unit tidak ada: $UNIT_SRC" >&2; exit 1; }

if [ "$(id -u)" -eq 0 ]; then
  SUDO=""
  # Dijalankan via sudo: HOME menunjuk /root. Pakai home user pemanggil.
  TARGET_USER="${SUDO_USER:-$(id -un)}"
  TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
else
  SUDO="sudo"
  TARGET_USER="$(id -un)"
  TARGET_HOME="$HOME"
fi
[ -n "$TARGET_HOME" ] || { echo "tidak bisa menentukan home $TARGET_USER" >&2; exit 1; }
DATA_DIR="$TARGET_HOME/.local/share/mediatek-recovery"

echo "== target user: $TARGET_USER ($TARGET_HOME) =="
mkdir -p "$DATA_DIR"/{state,logs,staging,state/dumps,state/preloader}
chown -R "$TARGET_USER":"$TARGET_USER" \
  "$TARGET_HOME/.local/share/mediatek-recovery" 2>/dev/null || true

# Samakan User=/Group= di unit dengan pemilik aset.
TMP_UNIT="$(mktemp)"
sed -e "s|^User=.*|User=$TARGET_USER|" \
    -e "s|^Group=.*|Group=$(id -gn "$TARGET_USER")|" \
    -e "s|/home/mrksvt/|$TARGET_HOME/|g" \
    "$UNIT_SRC" > "$TMP_UNIT"

echo "== pasang unit =="
$SUDO install -m 0644 "$TMP_UNIT" "$UNIT_DST"
rm -f "$TMP_UNIT"

echo "== validasi unit =="
$SUDO systemd-analyze verify "$UNIT_DST" 2>&1 | grep -v '^$' || true

echo "== reload systemd =="
$SUDO systemctl daemon-reload

if [ "${1:-}" = "--enable" ]; then
  echo "== aktifkan autostart =="
  $SUDO systemctl enable usb-filter.service
fi

cat <<EOF

== selesai ==

Mulai monitor :  systemctl start usb-filter
Lihat log     :  journalctl -u usb-filter -f
Lihat file    :  tail -f $DATA_DIR/logs/usb-filter.log
Hentikan      :  systemctl stop usb-filter
Autostart     :  sudo systemctl enable usb-filter   (atau ulangi dengan --enable)

Catatan: unit ini berjalan sebagai user target (terlihat di atas). Socket /run/udev/control
hanya untuk root, jadi event udev dilewati dan polling lsusb 1 detik yang
dipakai. Untuk event udev, ubah User= menjadi root lalu jalankan ulang installer.
EOF
