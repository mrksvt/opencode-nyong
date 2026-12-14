#!/usr/bin/env bash
# ============================================================
#  usb-filter-install-user.sh — pasang usb-filter TANPA sudo
#
#  Memakai systemd user unit (systemctl --user). Cocok bila sudo
#  tidak tersedia atau user tidak ingin menyentuh /etc.
#
#  Pakai:
#    bash usb-filter-install-user.sh [--enable]
#    systemctl --user start usb-filter
#    journalctl --user -u usb-filter -f
#    systemctl --user stop usb-filter
# ============================================================
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$SKILL_DIR/system/usb-filter.service"
DST_DIR="$HOME/.config/systemd/user"
DST="$DST_DIR/usb-filter.service"

[ -f "$SRC" ] || { echo "unit tidak ada: $SRC" >&2; exit 1; }
mkdir -p "$DST_DIR"
install -m 0644 "$SRC" "$DST"
# unit user tidak boleh punya User=/Group=
sed -i '/^User=/d;/^Group=/d' "$DST"

systemctl --user daemon-reload

if [ "${1:-}" = "--enable" ]; then
  systemctl --user enable usb-filter.service
fi

cat <<EOF

== selesai (user unit) ==
unit     : $DST
mulai    : systemctl --user start usb-filter
log      : journalctl --user -u usb-filter -f
berhenti : systemctl --user stop usb-filter
autostart: systemctl --user enable usb-filter  (atau ulangi dengan --enable)
EOF
