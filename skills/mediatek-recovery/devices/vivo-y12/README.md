# Profil: Vivo Y12 (PD1901BF / PD1901EF)

Profil kedua. Angka di sini **khusus Vivo Y12**, jangan dicampur dengan
`devices/oppo-f7/`. Meski sama-sama MediaTek, SoC dan layout boot region beda.

## Identitas

| Item | Nilai |
|---|---|
| Model | Vivo Y12 (juga dijual sebagai Y12/Y15 1904) |
| Kode | `PD1901BF`, `PD1901EF`, `1904` |
| SoC | MediaTek MT6765 (Helio P22) — preloader menyebut `MT6762` di path build |
| Project | `k62v1_64_bsp` |
| Storage | eMMC (`boot_channel: MSDC_0`, `block_size: 0x20000`) |
| BROM | `0e8d:0003` |
| Preloader | `0e8d:2000` / `0e8d:201d` (jendela singkat) |
| Charge mode | `0e8d:20ff` |
| Android | `22d9:2046` |
| auth (`auth_sv5.auth`) | **tidak ada** di arsip; MT6765 generasi ini umumnya tanpa DAA |

## Perbedaan penting dari OPPO F7

| Hal | OPPO F7 (MT6771) | Vivo Y12 (MT6765) |
|---|---|---|
| Boot region eMMC | `0x80000` | **`0x100000`** |
| Preloader di | `0x800` | `0x800` (sama) |
| Scatter | `MT6771_Android_scatter.txt` | `MT6765_Android_scatter.txt` |
| Partisi khas | `odm`, `odmdtbo`, `cam_vpu*` | `survival`, `cust`, `reserve`, `proinfo`, `efuse`, `otp`, `flashinfo` |
| `system` | 4.51 GB | 4.00 GB (0x100000000) |
| `userdata` | 55.1 GB | 23.1 GB |

Boot region 2x lebih besar. `MTKCTL_DEVICE=vivo-y12` (atau
`MTKCTL_BOOT_REGION=0x100000`) wajib diset sebelum operasi preloader,
kalau tidak validasi layout akan menolak atau memotong data.

## Firmware yang tersedia

| Sumber | Isi | Status |
|---|---|---|
| `FixVivoY12BrickMediatekUsbPort_passwordmagelangflasher.rar` | preloader + scatter saja | **hanya 2 file, TIDAK cukup untuk flash penuh** |
| `Vivo_Y12_PD1901BF_MT6765_EX_A_*.zip` (6.6 GB) | set lengkap | belum diunduh |

Kandidat firmware resmi (belum diverifikasi, cek anti-rollback dulu):

```text
Vivo_Y12_PD1901BF_MT6765_EX_A_6.72.23_220624.zip   6.64 GB   terbaru
Vivo_Y12_PD1901BF_MT6765_EX_A_6.72.12_091021.zip   6.64 GB
Vivo_Y12_PD1901BF_MT6765_EX_A_6.72.9_270721.zip    6.64 GB
Vivo_Y12_PD1901BF_MT6765_EX_A_1.9.13_20052019.zip  5.00 GB   tertua
```

Jangan flash firmware lebih tua dari level OTP perangkat. Baca dulu
`expdb` (`ver:(verk,verc,otp)=(_,_,N)`) sebelum memilih versi.

## Peta partisi

`partition-map.json` di folder ini dibuat oleh:

```bash
python3 scripts/scatter2gpt.py \
  "…/MT6765_Android_scatter.txt" \
  --out state/gpt.json --ref devices/vivo-y12/partition-map.json
```

Isinya 44 partisi `EMMC_USER` + preloader di boot region. Ukuran `userdata`
dari scatter adalah ukuran image (0x5c48fbe00 = 23.1 GiB), bukan ukuran
partisi sebenarnya; offset tetap otoritatif. **Saat flash, offset wajib dari
GPT perangkat** (`info --connect`), bukan dari scatter.

Titik penting:

| Partisi | Offset | Size |
|---|---:|---:|
| `boot_para` | `0x8000` | `0x100000` |
| `recovery` | `0x108000` | `0x4000000` |
| `para` | `0x4108000` | `0x80000` |
| `expdb` | `0x4188000` | `0x1400000` |
| `seccfg` | `0x18000000` | `0x800000` |
| `persist` | `0x18800000` | `0x3000000` |
| `proinfo` | `0x1ba00000` | `0x300000` |
| `nvram` | `0x24680000` | `0x4000000` |
| `lk` | `0x28680000` | `0x500000` |
| `boot` | `0x29080000` | `0x4000000` |
| `vendor` | `0x2f000000` | `0x40000000` |
| `system` | `0x6f000000` | `0x100000000` |
| `userdata` | `0x17f800000` | `0x5c48fbe00` |
| `otp` | `0x7440fbe00` | `0x2b00000` |
| `sgpt` | `0x747bfbe00` | `0x80000` |

Akhir area partisi `0x747c7be00` ≈ 29.1 GiB → eMMC minimal 32 GB.

## Preloader boot region

| Offset | Isi |
|---:|---|
| `0x0` | `EMMC_BOOT` |
| `0x200` | `BRLYT` |
| `0x800` | preloader `MMM` |

Preloader dari arsip: `preloader_k62v1_64_bsp.bin`, 242784 byte
(`0x3B460`), magic `MMM`, build path
`/opt/workspace/gphone/MT6762/PD1901BF_EX/ap_11.0/...` → ini preloader
Android 11 (Funtouch OS), bukan Pie.

Catatan: file preloader mentah dimulai dengan `MMM` di `0x0`. Saat ditulis
ke eMMC, `mtkctl.py preloader write` menaruhnya di `0x800` dan mempertahankan
header `0x0..0x800` dari cadangan. Jangan pernah menulis file ini langsung ke
offset `0x0`.

## Perintah siap pakai

```bash
S=~/.config/opencode/skills/mediatek-recovery/scripts
export MTKCLIENT_DIR=~/.local/share/mediatek-recovery/bin/mtkclient
export MTKCTL_DEVICE=vivo-y12          # -> boot_region 0x100000
PY=$MTKCLIENT_DIR/.venv/bin/python
PL="$HOME/Documents/Android/Vivo/extracted/Fix Vivo Y12 Brick Mediatek Usb Port/preloader_k62v1_64_bsp.bin"

# 1. identitas + GPT (read-only). Tanpa --auth: arsip tidak punya auth_sv5.
$PY $S/mtkctl.py info --connect --gate --preloader "$PL"

# 2. dump bukti sebelum menulis
$PY $S/mtkctl.py dump --gate --preloader "$PL" \
    --partition expdb,boot_para,para,seccfg,proinfo --boot-regions

# 3. staging untuk image besar (system 4 GiB, userdata 23 GiB)
eval "$(bash $S/workspace.sh need $((28*1024*1024*1024)))"
export MTKCTL_STAGING="$WS_STAGING"
```

Langkah flash **belum** disiapkan: set firmware lengkap belum ada di disk.

## Perilaku BROM yang sudah teramati

- Perangkat enumerate sebagai `0e8d:0003`, membuat `ttyACM0`, lalu hilang
  sendiri setelah ±40 detik dan muncul lagi (siklus reset BROM).
- Dengan config DA default (tanpa `--preloader` Vivo) handshake gagal terus:
  `Status: Handshake failed, retrying...` lalu `Port - Handshake failed`.
  Itu gejala preloader/DA tidak cocok, **bukan** bukti eMMC mati.
- Selama BROM hidup, test point boleh dilepas; jendela BROM tetap terbuka
  sampai perangkat reset sendiri.