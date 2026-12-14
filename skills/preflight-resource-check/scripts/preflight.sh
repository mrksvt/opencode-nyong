#!/usr/bin/env bash
# Preflight sumber daya: baterai, adaptor AC, disk, RAM host dan perangkat Android.
# Hanya membaca. Exit: 0 OK, 1 WARN, 2 STOP.

set -u

STATUS=0
LINES=()

need_stop() { [ "$STATUS" -lt 2 ] && STATUS=2; }
need_warn() { [ "$STATUS" -lt 1 ] && STATUS=1; }

human_gib() { awk -v k="$1" 'BEGIN { printf "%.1fG", k/1048576 }'; }
human_mib() { awk -v k="$1" 'BEGIN { printf "%.0fM", k/1024 }'; }

# ---------- host: baterai dan adaptor AC ----------
host_batt_pct=""
host_batt_count=0
host_batt_status="-"
host_batt_names=""
for b in /sys/class/power_supply/BAT*; do
    [ -e "$b" ] || continue
    cap=$(cat "$b/capacity" 2>/dev/null) || continue
    case "$cap" in ''|*[!0-9]*) continue;; esac
    host_batt_count=$((host_batt_count + 1))
    host_batt_names="$host_batt_names $(basename "$b")"
    st=$(cat "$b/status" 2>/dev/null || echo "-")
    [ "$host_batt_status" = "-" ] && host_batt_status=$st
    if [ -z "$host_batt_pct" ] || [ "$cap" -lt "$host_batt_pct" ]; then
        host_batt_pct=$cap
    fi
done

ac_online="tidak-ada-node-AC"
AC_GLOB="${PSU_AC_GLOB:-}"
if [ -n "$AC_GLOB" ]; then
    ac_candidates=$(ls -d $AC_GLOB 2>/dev/null)
else
    ac_candidates=$(ls -d /sys/class/power_supply/AC /sys/class/power_supply/ADP* \
        /sys/class/power_supply/ACAD /sys/class/power_supply/ucsi-source-psy-* 2>/dev/null)
fi
ac_names=""
if [ -n "$ac_candidates" ]; then
    ac_online="DISCONNECTED"
    for a in $ac_candidates; do
        on=$(cat "$a/online" 2>/dev/null || echo 0)
        ac_names="$ac_names $(basename "$a")"
        if [ "$on" = "1" ]; then ac_online="CONNECTED"; fi
    done
fi

# Baris adaptor selalu dicetak, supaya status charger tidak pernah ambigu.
LINES+=("charger AC: $ac_online (node:${ac_names:- tidak ada})")

if [ "$host_batt_count" -eq 0 ]; then
    LINES+=("host battery: tidak ada node baterai (desktop?)")
else
    if [ "$ac_online" = "CONNECTED" ]; then
        if [ "$host_batt_pct" -lt 10 ]; then
            need_stop; flag=STOP
        elif [ "$host_batt_pct" -lt 30 ]; then
            need_warn; flag=WARN
        else
            flag=ok
        fi
    else
        if [ "$host_batt_pct" -lt 25 ]; then
            need_stop; flag=STOP
        elif [ "$host_batt_pct" -lt 50 ]; then
            need_warn; flag=WARN
        else
            flag=ok
        fi
    fi
    LINES+=("host battery: ${host_batt_pct}% status=${host_batt_status} (node:${host_batt_names}) -> $flag")
fi

# ---------- host: disk dan RAM ----------
disk_avail_kb=$(df -Pk /home 2>/dev/null | awk 'NR==2 {print $4}')
if [ -n "${disk_avail_kb:-}" ]; then
    if [ "$disk_avail_kb" -lt 5242880 ]; then need_stop; flag=STOP
    elif [ "$disk_avail_kb" -lt 10485760 ]; then need_warn; flag=WARN
    else flag=ok; fi
    LINES+=("host disk (/home free): $(human_gib "$disk_avail_kb") -> $flag")
fi

mem_total_kb=$(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null)
mem_free_kb=$(awk '/^MemFree:/ {print $2}' /proc/meminfo 2>/dev/null)
mem_avail_kb=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo 2>/dev/null)
if [ -n "${mem_avail_kb:-}" ]; then
    if [ "$mem_avail_kb" -lt 1048576 ]; then need_stop; flag=STOP
    elif [ "$mem_avail_kb" -lt 2097152 ]; then need_warn; flag=WARN
    else flag=ok; fi
    # Total, terpakai, dan tersedia dicetak bersamaan. Angka "tersedia" lebih kecil dari RAM
    # terpasang karena kernel memakai sebagian untuk cache dan layanan; itu normal.
    LINES+=("host RAM: total $(human_gib "${mem_total_kb:-0}"), free $(human_gib "${mem_free_kb:-0}"), available $(human_gib "$mem_avail_kb") -> $flag")
fi

# ---------- perangkat Android ----------
if command -v adb >/dev/null 2>&1 && adb get-state >/dev/null 2>&1; then
    serial=$(adb get-serialno 2>/dev/null | head -1)
    model=$(adb shell getprop ro.product.model 2>/dev/null | tr -d '\r')

    d_batt=$(adb shell dumpsys battery 2>/dev/null | awk -F': ' '/^  level:/ {print $2}' | tr -d '\r ')
    d_ac=$(adb shell dumpsys battery 2>/dev/null | awk -F': ' '/^  AC powered:/ {print $2}' | tr -d '\r ')
    d_plug=$(adb shell dumpsys battery 2>/dev/null | awk -F': ' '/^  USB powered:/ {print $2}' | tr -d '\r ')
    d_status=$(adb shell dumpsys battery 2>/dev/null | awk -F': ' '/^  status:/ {print $2}' | tr -d '\r ')
    if [ "${d_ac:-}" = "true" ] || [ "${d_plug:-}" = "true" ]; then
        d_plug_state="CONNECTED"
    else
        d_plug_state="DISCONNECTED"
    fi
    LINES+=("device charger: $d_plug_state (AC=${d_ac:-?}, USB=${d_plug:-?}, status=${d_status:-?})")
    case "${d_batt:-}" in
        ''|*[!0-9]*) LINES+=("device battery: tidak terbaca") ;;
        *)
            if [ "$d_batt" -lt 20 ]; then need_stop; flag=STOP
            elif [ "$d_batt" -lt 40 ]; then need_warn; flag=WARN
            else flag=ok; fi
            LINES+=("device battery ($model): ${d_batt}% -> $flag")
            ;;
    esac

    d_storage=$(adb shell df -Pk /data 2>/dev/null | awk 'NR==2 {print $4}' | tr -d '\r ')
    case "${d_storage:-}" in
        ''|*[!0-9]*) LINES+=("device storage: tidak terbaca") ;;
        *)
            if [ "$d_storage" -lt 307200 ]; then need_stop; flag=STOP
            elif [ "$d_storage" -lt 1048576 ]; then need_warn; flag=WARN
            else flag=ok; fi
            LINES+=("device storage (/data free): $(human_mib "$d_storage") -> $flag")
            ;;
    esac

    d_mem=$(adb shell cat /proc/meminfo 2>/dev/null | awk '/^MemAvailable:/ {print $2}' | tr -d '\r ')
    case "${d_mem:-}" in
        ''|*[!0-9]*) LINES+=("device RAM: tidak terbaca") ;;
        *)
            if [ "$d_mem" -lt 307200 ]; then need_stop; flag=STOP
            elif [ "$d_mem" -lt 614400 ]; then need_warn; flag=WARN
            else flag=ok; fi
            LINES+=("device RAM (available): $(human_mib "$d_mem") -> $flag")
            ;;
    esac

    LINES+=("device serial: ${serial:-?}")
else
    LINES+=("device: skip (adb tidak ada atau tidak ada perangkat)")
fi

# ---------- laporan ----------
echo "== Preflight sumber daya =="
for l in "${LINES[@]}"; do echo "  $l"; done
case "$STATUS" in
    0) echo "VERDICT: OK" ;;
    1) echo "VERDICT: WARN" ;;
    *) echo "VERDICT: STOP" ;;
esac
exit "$STATUS"
