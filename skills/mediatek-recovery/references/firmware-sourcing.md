# Sumber dan verifikasi firmware

## Urutan pencarian

1. Situs resmi vendor (support/update) — paling aman, biasanya bertanda tangan.
2. Cermin komunitas yang menyertakan checksum dan versi build jelas.
3. Arsip komunitas (forum/telegram) — hanya bila dua sumber lain gagal dan
   user menerima risikonya.

Gunakan web search untuk menemukan halaman; jangan menyalin tautan unduhan
langsung dari iklan atau situs berbayar.

## Format umum MediaTek

| Format | Isi | Tindakan |
|---|---|---|
| `.ofp` | paket firmware OPPO terenkripsi | `get-firmware.sh decrypt` |
| `.ops` | paket OnePlus | `opscrypto.py decrypt` |
| `.zip/.rar/.7z` | arsip image mentah/terenkripsi | `get-firmware.sh extract` |
| `*-scatter.txt` | peta partisi resmi | `scatter2gpt.py` untuk verifikasi |
| `auth_sv5.auth` | sertifikat DAA perangkat | wajib untuk perangkat terproteksi |
| `preloader_*.bin` | preloader + konfigurasi DRAM | cocokkan nama project |

## Verifikasi wajib sebelum flash

```bash
bash scripts/get-firmware.sh validate <folder>
python3 scripts/scatter2gpt.py <scatter.txt> --ref devices/<dev>/partition-map.json --out state/gpt.json
```

Kriteria:

- `auth_sv5.auth` ada dan bukan nol
- preloader diawali `MMM` dan nama project cocok dengan perangkat
- scatter menghasilkan offset yang sama dengan peta referensi (bila ada)
- ukuran raw tiap image <= ukuran partisi

## Anti-rollback

MediaTek menyimpan level versi di OTP/eFuse. Preloader menolak image dengan
level lebih rendah:

```text
[ver]ver:(verk,verc,otp)=(0, 0, 4) fail,ret=0x104001
[ver]ver:(verk,verc,otp)=(4, 4, 4) ok
```

Aturan:

1. Baca level OTP dari `expdb`, bukan dari tanggal rilis firmware.
2. Pilih set firmware dengan level >= OTP untuk **semua** komponen
   (preloader, `sspm`, `tee`, boot chain).
3. Jangan menurunkan level dengan menulis preloader lama; itu brick, bukan
   downgrade.
4. Bila satu komponen dari set baru ditolak, jangan campur set: cari set
   yang koheren.

## Integritas unduhan

```bash
bash scripts/get-firmware.sh download <url> --sha256 <hash-dari-sumber>
```

Tanpa hash resmi, catat sha256 lokal dan simpan bersama arsip agar hasil
unduhan berikutnya bisa dibandingkan.

## Penyimpanan

- arsip besar -> SSD eksternal (`workspace.sh` memilih otomatis)
- staging raw -> disk internal bila cukup
- jangan meletakkan image yang sedang ditulis di bus USB yang sama dengan
  kabel perangkat: transfer bisa saling mengganggu dan memicu timeout
