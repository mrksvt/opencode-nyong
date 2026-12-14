# Alur detail

Referensi pendamping `SKILL.md`. Urutan wajib; jangan melompati fase.

## Fase 0 — kesiapan host

```bash
bash ~/.config/opencode/skills/preflight-resource-check/scripts/preflight.sh
bash ~/.config/opencode/skills/mediatek-recovery/scripts/doctor.sh
bash ~/.config/opencode/skills/mediatek-recovery/scripts/workspace.sh status
```

Lulus bila:

- preflight tidak `STOP` (baterai host aman, disk cukup)
- doctor tanpa `fail`
- ada ruang untuk raw terbesar yang akan ditulis; lihat tabel ukuran di
  profil perangkat
- `mtkclient` bisa di-import, `dmesg` terbaca
- `usb-filter` terpasang bila user ingin memantau port

## Fase 1 — diagnosa tanpa perangkat

Kenali dulu apa yang bisa dibaca tanpa BROM:

1. `usb-filter --snapshot` atau `mtkctl.py info`
2. dmesg: apakah ada percobaan enumerate pada port yang dipakai
3. `lsusb`: VID/PID final bila enumeration berhasil

Kesimpulan yang boleh diambil hanya dari bukti:

| Bukti | Kesimpulan |
|---|---|
| tidak ada baris dmesg pada port | VBUS tidak masuk / SoC mati / port beda |
| `error -110`, `error -71`, `not responding` | SoC hidup, firmware tidak menjawab |
| `22d9:0006` | preloader jalan; TP/mol diamond timing perlu diulang |
| `0e8d:0003` | BROM; siap sesi |
| `0e8d:20ff` | charge mode; preloader & power OK |
| VID Android | sistem jauh lebih sehat; pertimbangkan adb/fastboot dulu |

## Fase 2 — masuk BROM

1. Cabut kabel USB.
2. Tahan test point.
3. Colok USB sambil TP tetap ditahan.
4. Jalankan perintah dengan `--gate`.
5. Saat muncul `>>> LEPAS PINJET SEKARANG <<<`, lepas TP lalu ENTER.
6. Jangan lepas TP sebelum gate; jangan menahan TP melewati gate.

Kegagalan khas:

- preloader muncul lalu hilang -> TP lepas terlalu awal
- SoC reset saat DA jump -> TP masih ditahan
- tidak ada apa pun -> kabel/port/VBUS

## Fase 3 — identitas

```bash
$PY $S/mtkctl.py info --connect --gate
```

Catat: `soc`, `hwcode`, `hwver`, `swver`, `otp`, jumlah partisi, kapasitas.
Bandingkan dengan profil `devices/`. Bila berbeda, **jangan menulis** sebelum
profil baru dibuat dan diverifikasi.

## Fase 4 — bukti

```bash
$PY $S/mtkctl.py dump --gate --partition expdb,boot_para,para,seccfg --boot-regions
```

`expdb` adalah sumber kebenaran untuk:

- anti-rollback: `[ver]ver:(verk,verc,otp)=(x,x,N) ok|fail`
- sparse mentah: `error magic number 0xED26FF3A`
- TrustZone: `tz_update_reserved_mem ... exceeds ...`
- mount gagal: pesan filesystem pada `/data`

Simpan `boot1`/`boot2` sebagai jalur rollback preloader.

## Fase 5 — firmware

Cari dengan `get-firmware.sh plan`, unduh, ekstrak/dekripsi, lalu validasi.
Kriteria lulus:

1. komponen kunci ada (auth, preloader, scatter, image)
2. SoC/project cocok dengan perangkat
3. level anti-rollback >= OTP perangkat (baca dari expdb)
4. ukuran raw tiap image <= ukuran partisi (dari GPT perangkat)
5. arsip tersimpan di SSD, staging di disk cepat

Bila tidak ada kandidat yang lolos: berhenti dan laporkan. Memaksa firmware
yang lebih tua akan gagal dengan `fail,ret=0x104001`.

## Fase 6 — tulis bertahap

Urutan aman:

1. `--dry-run` seluruh rencana
2. canary: satu partisi kecil (`lk`), lalu `verify`
3. boot chain (lk, lk2, boot, recovery, firmware pendukung)
4. boot sekali + `dump expdb`
5. filesystem besar (system, vendor)
6. data (userdata) + `metadata`/`frp` bila state Android rusak
7. preloader hanya bila mismatch terbukti
8. `verify` akhir untuk partisi kunci

Berhenti pada kegagalan pertama. Satu sesi DA per rangkaian; jangan reconnect.

## Fase 7 — verifikasi keberhasilan

Lulus bila semua benar:

- partisi kunci read-back identik byte-per-byte
- `expdb` tidak menampilkan anti-rollback fail, sparse magic, atau ASSERT
- perangkat naik ke mode berikutnya (charge -> logo -> Android/Setup Wizard)
- tidak ada partisi identitas yang tersentuh

Jangan menyimpulkan sukses dari logo saja; logo bisa muncul lalu reset.

## Fase 8 — laporan

Tulis ke user: model/kode/SoC, mode awal, temuan `expdb`, firmware dipakai,
partisi ditulis, hasil read-back, backup yang dibuat, dan langkah berikutnya
bila masih gagal.
