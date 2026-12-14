#!/usr/bin/env python3
"""
scatter2gpt.py — ubah MTK scatter menjadi state/gpt.json, lalu cocokkan
dengan peta referensi perangkat bila ada.

Dipakai saat perangkat belum bisa di-connect (mis. BROM belum dicapai) atau
untuk memverifikasi bahwa angka referensi memang cocok dengan firmware.

Pakai:
    python3 scatter2gpt.py <scatter.txt> [--out gpt.json] [--ref ref.json]
    python3 scatter2gpt.py --compare gpt-a.json gpt-b.json

Catatan: hanya region EMMC_USER yang masuk ke peta offset tulis. Entri
preloader (region EMMC_BOOT1_BOOT2) dilaporkan terpisah karena lokasinya di
boot region, bukan partisi GPT.
"""

import argparse
import json
import os
import sys


def parse_scatter(path):
    """Kembalikan (general, partitions).

    Format scatter MTK:
        - general: MTK_PLATFORM_CFG
          info:
            - config_version: V1.1.2
              platform: MT6771
        - partition_index: SYS0
          partition_name: lk
          physical_start_addr: 0x24d00000
    Jadi baris penting bisa berawalan "- " atau hanya indentasi.
    """
    general = {}
    parts = []
    cur = None
    mode = None          # "general" | "parts"
    with open(path, "r", errors="ignore") as fh:
        for raw in fh:
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            if s.startswith("- "):
                body = s[2:]
            else:
                body = s
            if ":" not in body:
                continue
            key, val = body.split(":", 1)
            key = key.strip()
            val = val.strip()

            if key == "partition_index":
                if cur:
                    parts.append(cur)
                cur = {}
                mode = "parts"
                continue
            if key == "general":
                if cur:
                    parts.append(cur)
                    cur = None
                mode = "general"
                continue
            if key in ("config_version", "info"):
                continue

            if mode == "parts" and cur is not None:
                cur[key] = val
            elif mode == "general":
                general[key] = val
    if cur:
        parts.append(cur)
    return general, parts


def to_int(val, default=0):
    try:
        return int(val, 0)
    except (TypeError, ValueError):
        return default


def build(general, parts, ref=None):
    out = {}
    boot_regions = {}
    for p in parts:
        name = p.get("partition_name")
        if not name:
            continue
        region = p.get("region", "")
        size = to_int(p.get("partition_size"))
        if "BOOT" in region:
            boot_regions[name] = {"size": size, "region": region}
            continue
        if p.get("operation_type") in ("INVISIBLE",) and size == 0:
            continue
        out[name] = {
            "offset": to_int(p.get("physical_start_addr")),
            "size": size,
            "parttype": "user",
        }

    report = {"general": general, "boot_regions": boot_regions}
    if ref:
        diffs = []
        notes = []
        for name, want in ref.items():
            got = out.get(name)
            if not got:
                diffs.append(f"{name}: hilang di scatter")
                continue
            if got["offset"] != want["offset"]:
                diffs.append(f"{name}: offset 0x{got['offset']:x} != 0x{want['offset']:x}")
            # Ukuran di scatter kadang hanya sebesar image (mis. userdata),
            # bukan ukuran partisi sebenarnya. Offset tetap harus sama.
            if want.get("size") and got["size"] != want["size"]:
                if got["size"] < want["size"]:
                    notes.append(
                        f"{name}: size scatter 0x{got['size']:x} < partisi 0x{want['size']:x} "
                        f"(scatter memakai ukuran image; pakai GPT perangkat)")
                else:
                    diffs.append(f"{name}: size 0x{got['size']:x} > 0x{want['size']:x}")
        extra = sorted(set(out) - set(ref))
        if extra:
            notes.append("partisi di luar daftar referensi (tidak ditulis skill): "
                         + ", ".join(extra))
        report["diffs"] = diffs
        report["notes"] = notes
    return out, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scatter")
    ap.add_argument("--out", default=None)
    ap.add_argument("--ref", default=None, help="JSON peta referensi {name:{offset,size}}")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"),
                    help="bandingkan dua gpt.json")
    opts = ap.parse_args()

    if opts.compare:
        a = json.load(open(opts.compare[0]))
        b = json.load(open(opts.compare[1]))
        bad = 0
        for name in sorted(set(a) | set(b)):
            pa, pb = a.get(name), b.get(name)
            if not pa or not pb:
                print(f"  {'HANYA A' if pa else 'HANYA B'}  {name}")
                bad += 1
                continue
            if pa["offset"] != pb["offset"] or pa["size"] != pb["size"]:
                print(f"  BEDA  {name}: "
                      f"off 0x{pa['offset']:x}/0x{pb['offset']:x} "
                      f"size 0x{pa['size']:x}/0x{pb['size']:x}")
                bad += 1
        print(f"{'SAMA' if bad == 0 else f'{bad} perbedaan'}")
        return 0 if bad == 0 else 1

    general, parts = parse_scatter(opts.scatter)
    ref = json.load(open(opts.ref)) if opts.ref else None
    out, report = build(general, parts, ref)

    print(f"platform : {general.get('platform', '?')}")
    print(f"project  : {general.get('project', '?')}")
    print(f"storage  : {general.get('storage', '?')}")
    print(f"partisi  : {len(out)}")
    for name, p in sorted(out.items(), key=lambda kv: kv[1]["offset"]):
        print(f"  {name:<18} off=0x{p['offset']:010x} size=0x{p['size']:010x}")
    if report["boot_regions"]:
        print("boot region (bukan GPT):")
        for name, p in report["boot_regions"].items():
            print(f"  {name:<18} size=0x{p['size']:010x} region={p['region']}")

    if "diffs" in report:
        print("\ncocok dengan referensi?")
        if report["diffs"]:
            for d in report["diffs"]:
                print(f"  BEDA  {d}")
        else:
            print("  ya, semua offset/ukuran kunci sama")
        for note in report.get("notes", []):
            print(f"  info  {note}")

    if opts.out:
        os.makedirs(os.path.dirname(os.path.abspath(opts.out)), exist_ok=True)
        with open(opts.out, "w") as fh:
            json.dump(out, fh, indent=2, sort_keys=True)
        print(f"\nditulis: {opts.out}")
        meta = opts.out.replace(".json", "-scatter-meta.json")
        with open(meta, "w") as fh:
            json.dump(report, fh, indent=2, sort_keys=True)
        print(f"meta   : {meta}")

    if "diffs" in report and report["diffs"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
