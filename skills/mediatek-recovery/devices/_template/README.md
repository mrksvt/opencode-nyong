# Template profil perangkat

Salin folder ini menjadi `devices/<vendor>-<model>/` lalu isi dari bukti
nyata. Jangan mengarang angka: setiap offset harus berasal dari GPT perangkat
atau scatter resmi yang sudah diverifikasi.

```bash
cp -r devices/_template devices/<vendor>-<model>
cp devices/oppo-f7/aliases.txt devices/<vendor>-<model>/aliases.txt   # lalu isi ulang
python3 scripts/scatter2gpt.py <scatter.txt> \
    --out state/gpt.json --ref devices/<vendor>-<model>/partition-map.json
```

## Identitas

| Item | Nilai |
|---|---|
| Model | |
| Kode | |
| SoC | |
| Project | |
| eMMC/UFS | |
| BROM | biasanya `0e8d:0003` |
| Preloader | catat VID/PID yang terlihat |
| Charge mode | |
| Android | |

## Firmware yang valid

| Versi | Build | Hasil |
|---|---|---|
| | | |

Level anti-rollback (OTP) perangkat:

```text
(catatan expdb) ver:(verk,verc,otp)=(_,_,N)
```

## Peta partisi

Simpan `partition-map.json`:

```json
{
  "boot": {"offset": 0, "size": 0, "parttype": "user"}
}
```

## Preloader boot region

| Offset | Isi |
|---:|---|
| `0x0` | `EMMC_BOOT` |
| `0x200` | `BRLYT` |
| `0x800` | preloader `MMM` |

Ukuran preloader lama dan baru:

```text
lama : 0x
baru : 0x
```

## Gejala khas

| Gejala | Penyebab terbukti |
|---|---|
| | |

## Alias prompt

Isi `aliases.txt`, satu per baris, huruf kecil:

```text
<nama-folder>
<nama model>
<kode model>
```

## Ukuran raw terbesar

Dipakai `workspace.sh need <byte>`:

```text
userdata raw : bytes
system raw   : bytes
```
