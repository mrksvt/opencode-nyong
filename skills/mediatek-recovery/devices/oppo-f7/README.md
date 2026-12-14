# Profil: OPPO F7 (CPH1819)

Sub-device pertama yang membuktikan workflow ini. Semua angka di sini
**khusus perangkat ini**; jangan dipakai untuk model lain.

## Identitas

| Item | Nilai |
|---|---|
| Model | OPPO F7 |
| Kode | CPH1819 |
| SoC | MediaTek MT6771 (Helio P60) |
| Project | `oppo6771_17331` |
| eMMC | Hynix `HCG8a4`, 64 GB |
| BROM | `0e8d:0003` |
| Preloader OPPO | `22d9:0006` (jendela ~3 detik) |
| Charge mode | `0e8d:20ff` |
| Android | `22d9:2046` |

## Firmware yang valid

| Versi | Build | Status |
|---|---|---|
| A.07 | 20180401 | DITOLAK anti-rollback `(0,0,4)` |
| A.38 | 20191028 | **DIPAKAI — lolos `(4,4,4)`** |
| A.43 | 20200103 | `sspm` ditolak |
| stok HP | 20191101 | level 4 |

Lokasi firmware hasil dekripsi dicari otomatis oleh `mtkctl.py info`
(lihat `SKILL.md` P0). Yang dipakai untuk CPH1819 adalah set A.38.

Staging raw `userdata` butuh ±8.59 GB; internal sering tidak cukup, jadi
`workspace.sh` memilih SSD eksternal otomatis.

## Preloader eMMC

Layout boot region 0x80000 byte, WAJIB dipertahankan:

| Offset | Isi |
|---:|---|
| `0x000` | `EMMC_BOOT` |
| `0x200` | `BRLYT` |
| `0x800` | preloader `MMM` |

Preloader lama `0x48BFC`; A.38 `0x435F4`. Sisa byte lama di antara keduanya
di-nol-kan, byte lain tidak disentuh.

Cadangan tersimpan di:

```text
~/.local/share/mediatek-recovery/state/preloader/preloader-boot1.bin
~/.local/share/mediatek-recovery/state/preloader/preloader-boot2.bin
```

## Perintah siap pakai

```bash
S=~/.config/opencode/skills/mediatek-recovery/scripts
export MTKCLIENT_DIR=~/.local/share/mediatek-recovery/bin/mtkclient
FW=/media/mrksvt/backup1/mediatek-recovery-fw/a38
PY=$MTKCLIENT_DIR/.venv/bin/python

# staging otomatis: internal bila cukup, SSD bila tidak, STOP bila dua-duanya tidak
eval "$(bash $S/workspace.sh need $((9*1024*1024*1024)))"
export MTKCTL_STAGING="$WS_STAGING"

# 1. deteksi mode + identitas + GPT
$PY $S/mtkctl.py info --connect --gate \
    --auth $FW/auth_sv5.auth --preloader $FW/preloader_oppo6771_17331.bin

# 2. dump bukti sebelum menulis
$PY $S/mtkctl.py dump --gate \
    --auth $FW/auth_sv5.auth --preloader $FW/preloader_oppo6771_17331.bin \
    --partition expdb,boot_para,para,seccfg --boot-regions

# 3. flash boot chain (partisi dari GPT, satu sesi)
$PY $S/mtkctl.py flash --gate --allow-flash --verify \
    --auth $FW/auth_sv5.auth --preloader $FW/preloader_oppo6771_17331.bin \
    --fw $FW --partition lk lk2 boot recovery odmdtbo logo md1img \
                spmfw scp1 scp2 sspm_1 sspm_2 cam_vpu1 cam_vpu2 cam_vpu3 \
                tee1 tee2 odm cache

# 4. flash filesystem + data (sparse dikonversi otomatis)
$PY $S/mtkctl.py flash --gate --allow-flash --verify \
    --auth $FW/auth_sv5.auth --preloader $FW/preloader_oppo6771_17331.bin \
    --fw $FW --partition system=system.img vendor=vendor.img userdata=userdata.img

# 5. preloader (HANYA bila expdb membuktikan mismatch TrustZone)
$PY $S/mtkctl.py preloader dump --gate \
    --auth $FW/auth_sv5.auth --preloader $FW/preloader_oppo6771_17331.bin
$PY $S/mtkctl.py preloader write --gate --allow-preloader \
    --auth $FW/auth_sv5.auth --preloader $FW/preloader_oppo6771_17331.bin \
    --preloader-file $FW/preloader_oppo6771_17331.bin
```

## Peta partisi

Lihat `references/partition-map-oppo-f7.md`.

## Gejala khas perangkat ini

| Gejala | Penyebab terbukti |
|---|---|
| Selalu masuk `RECOVERY MODE` | `para` berisi `boot-recovery` |
| `error magic number 0xED26FF3A` | sparse image ditulis mentah |
| `ver:(verk,verc,otp)=(0,0,4) fail` | firmware lebih tua dari fuse OTP 4 |
| `tz_update_reserved_mem:200 ...` ASSERT | preloader baru + boot chain A.38 |
| Charge mode jalan, Android gagal | `/data` invalid |
| `MMC error (0xc0040030)` sekali | transien, bukan eMMC mati |
