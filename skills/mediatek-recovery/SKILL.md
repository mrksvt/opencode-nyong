---
name: mediatek-recovery
description: Toolkit pemulihan perangkat MediaTek lewat BROM/test point (mtkclient), generik untuk semua SoC MTK dengan sub-profil per perangkat seperti "mediatek-recovery oppo f7". Alur subperintah - "analyze"/"detect": analisa port USB terhubung (BROM 0e8d:0003, preloader, charge mode, Android), klasifikasi dari jejak dmesg meski enumerate gagal, lalu baca identitas SoC/eMMC/GPT; "dump": dump GPT, partisi bukti (expdb, para, boot_para, seccfg), dan preloader eMMC boot1/boot2; "firmware": cari, unduh, ekstrak, dekripsi (.ofp/.ops), dan validasi firmware; "flash": tulis partisi memakai offset GPT dengan konversi sparse otomatis, gate lepas test point, read-back byte-per-byte, dan pengaman partisi identitas; "preloader", "verify", "recover", "doctor", "usb-filter". Gunakan setiap kali user menyebut HP mati/bootloop/brick MediaTek, BROM, test point, anti-rollback, sparse magic 0xED26FF3A, TrustZone ASSERT, butuh dump firmware, atau minta "mediatek-recovery <model>". Perintah tanpa model wajib menanyakan perangkat dan memakai profil di devices/.
---

Router untuk pemulihan perangkat MediaTek berbasis BROM. Perangkat target
ditentukan prompt user; tanpa itu, tanya dulu.

## Trigger

- `/mediatek-recovery ...` atau "mediatek-recovery oppo f7".
- Teks bebas: "HP ini mati total, cek port USB-nya", "brick MediaTek",
  "masuk BROM pakai test point", "dump firmware", "cari firmware OPPO F7",
  "flash ulang MTK", "anti-rollback error", "error magic number 0xED26FF3A".
- `systemctl start usb-filter` / monitor port USB perangkat.

## Parsing argumen

```text
mediatek-recovery <model...> [subperintah] [opsi]
```

1. Kata setelah nama skill = model. Normalisasi: huruf kecil, spasi -> `-`,
   buang kode dalam kurung. `OPPO F7` / `oppo f7` / `CPH1819` -> `oppo-f7`.
2. Cari folder `devices/<hasil>/`. Bila tidak ada, cocokkan dengan
   `devices/*/aliases.txt` (satu alias per baris: nama folder, nama model,
   kode model). Tidak ada juga -> tanya user, jangan menebak.
3. Sisa kata yang cocok dengan tabel subperintah = subperintah. Tanpa
   subperintah -> jalankan alur lengkap mulai P1.
4. Opsi diteruskan apa adanya: `--gate`, `--fw <dir>`, `--allow-flash`,
   `--dry-run`, `--verify`.

Contoh pemetaan:

| Prompt | Aksi |
|---|---|
| `mediatek-recovery oppo f7` | profil `oppo-f7`, alur lengkap P1 -> P7 |
| `mediatek-recovery CPH1819` | alias -> `oppo-f7`, alur lengkap |
| `mediatek-recovery oppo f7 analyze` | hanya P1 |
| `mediatek-recovery oppo f7 flash` | P4 (butuh P0-P3 selesai) |
| `mediatek-recovery doctor` | P0 tanpa perangkat |
| `mediatek-recovery` | jalankan `Prompt wajib tanya` |

## Subperintah

| Perintah | Arti | Bagian |
|---|---|---|
| `mediatek-recovery <model>` | mulai alur lengkap untuk model itu | P1 |
| `... analyze` / `detect` | hanya diagnosa port + identitas | P1 |
| `... dump` | dump GPT/partisi/preloader | P2 |
| `... firmware` | cari/unduh/ekstrak/dekripsi firmware | P3 |
| `... flash` | tulis firmware | P4 |
| `... verify` | read-back dan bandingkan | P5 |
| `... preloader` | dump/write/restore preloader eMMC | P6 |
| `... recover` | pulihkan dari kondisi brick | P7 |
| `... doctor` | cek kesehatan host/tool/aset | P0 |
| `... usb-filter` | pasang/monitor port USB | P8 |

Tanpa model dan tanpa subperintah: baca `Prompt wajib tanya` di bawah.

## P0. Prasyarat dan batas aman

Selalu mulai dari sini.

```bash
S=~/.config/opencode/skills/mediatek-recovery/scripts
D=~/.local/share/mediatek-recovery
export MTKCLIENT_DIR="$D/bin/mtkclient"
export MTKCTL_DEVICE=<folder-devices>     # WAJIB: state + boot region per perangkat
PY="$MTKCLIENT_DIR/.venv/bin/python"
```

`MTKCTL_DEVICE` menentukan dua hal sekaligus:

| Variabel | Efek |
|---|---|
| `MTKCTL_DEVICE` | state jadi `$D/state/<dev>/` (gpt.json tidak tercampur antar perangkat) dan boot region dibaca dari `devices/<dev>/profile.json` |
| `MTKCTL_BOOT_REGION` | override manual ukuran boot region (mis. `0x100000` untuk MT6765 Vivo) |
| `MTKCTL_STATE` | override path state (menang atas `MTKCTL_DEVICE`) |

Tanpa `MTKCTL_DEVICE`, `flash` akan menolak karena GPT tidak bisa
diverifikasi terhadap profil. Selalu set sebelum `info`, `dump`, `flash`,
atau `preloader`.

Wajib:

1. Jalankan preflight sumber daya. `STOP` -> berhenti dan laporkan angka.
2. Jalankan `bash $S/doctor.sh`. Laporkan hanya yang merah.
3. Identifikasi perangkat SEBELUM menulis: model, kode, SoC, project.
4. Cari profil di `devices/<vendor>-<model>/`. Ada -> pakai angka profil.
   Tidak ada -> bangun profil baru dari GPT perangkat, jangan mengarang.
5. Konfirmasi user sebelum setiap operasi tulis, dengan risiko yang jelas:
   kehilangan data, brick, anti-rollback, kehilangan identitas.

Alat bantu yang sering dipakai:

```bash
bash $S/workspace.sh status                    # ruang internal vs SSD
bash $S/workspace.sh need $((9*1024*1024*1024)) # pilih staging otomatis
python3 $S/scatter2gpt.py <scatter.txt> --ref devices/<dev>/partition-map.json \
        --out $D/state/<dev>/gpt.json          # GPT dari scatter resmi
```

Keras dilarang:

- Menulis partisi identitas/keamanan tanpa izin eksplisit:
  `proinfo`, `nvram`, `nvdata`, `persist`, `seccfg`, `protect1`, `protect2`.
- Menulis preloader di offset `0x0` eMMC boot region. Header `EMMC_BOOT`
  (`0x0`) dan `BRLYT` (`0x200`) harus utuh; preloader MTK ada di `0x800`.
- Menulis sparse image mentah; `0xED26FF3A` harus dikonversi dulu.
- Memakai `signal.alarm` di sekitar libusb/ctypes (SIGSEGV `rc=139`).
- Reconnect mtkclient di antara partisi; satu sesi DA untuk satu rangkaian.
- Menyimpan image yang sedang di-flash di `/tmp` atau di bus USB yang sama
  dengan kabel perangkat.
- Menaikkan level anti-rollback atau menurunkan firmware tanpa bukti dari
  `expdb`.
- Menganggap `readflash() == True` sebagai bukti; ukuran file wajib dicek.

Lokasi persisten (jangan pakai `/tmp`, isinya bisa hilang):

```text
$D/bin/mtkclient          mtkclient + venv
$D/bin/oppo_decrypt       dekripsi OFP/OPS
$D/state/                 gpt.json, dump, backup preloader
$D/logs/                  log sesi, usb-filter
$D/staging/               raw sementara
$D/fw/                    firmware kecil
/media/<user>/backup1/mediatek-recovery-fw   arsip firmware besar (SSD)
```

Lokasi firmware dicari otomatis: `$D/fw`, `MTKCTL_FW_ROOTS` (dipisah `:`),
lalu semua mount `/media`, `/mnt`, `/run/media` yang punya folder
`mediatek-recovery-fw`, `oppo-f7`, atau nama berisi `mediatek`.

Aturan penyimpanan: `bash $S/workspace.sh need <byte>`.
Internal cukup -> staging internal. Tidak cukup tapi SSD ada -> staging SSD.
Keduanya tidak cukup -> `STOP` (exit 2), jangan lanjut.

## P1. Analyze / detect

Tujuan: tahu perangkat ada di mode apa, di port mana, dan apa isinya.

```bash
bash $S/usb-filter.sh --snapshot          # ringkas: port + mode + firmware
$PY $S/mtkctl.py info                      # tanpa perangkat: mode + dmesg
$PY $S/mtkctl.py info --connect --gate     # BROM: SoC, OTP, GPT -> state/gpt.json
```

Baca hasil:

| Jejak | Arti |
|---|---|
| tidak ada baris dmesg untuk port | VBUS tidak masuk / SoC mati |
| `new high-speed ...` tanpa `found` | SoC hidup, firmware hang/reset |
| `error -110` / `error -71` | SoC hidup, descriptor tidak dijawab |
| `0e8d:0003` | BROM, siap sesi |
| `22d9:0006`/`0e8d:2000` | preloader, jendela singkat |
| `0e8d:20ff` | charge mode, baterai cukup |
| `18d1`/`0bb4`/`05c6`/`2717`/`2a70` | Android/recovery/fastboot |

Masuk BROM: cabut USB -> tahan TP -> colok USB sambil ditahan -> jalankan
perintah dengan `--gate` -> lepas pinset saat `>>> LEPAS PINJET SEKARANG <<<`
-> tekan ENTER. Lepas terlalu awal memicu preloader/anti-rollback; masih
ditahan saat DA jump memicu reset.

Sesudah tersambung, catat dan laporkan:

- `soc`, `hwcode`, `hwver`, `swver`, `otp` dari config
- jumlah partisi dan total kapasitas dari GPT
- apakah GPT cocok dengan profil yang ada

Kalau tidak ada profil: pakai GPT sebagai dasar, dan tulis profil baru ke
`devices/<vendor>-<model>/` sebelum menulis apa pun.

## P2. Dump (read-only)

```bash
$PY $S/mtkctl.py dump --gate \
    --partition expdb,boot_para,para,seccfg --boot-regions
```

Hasil ke `$D/state/dumps/<waktu>/` plus `MANIFEST.txt`.

Wajib sebelum operasi berisiko:

1. `gpt.json` (offset tiap partisi).
2. `expdb` — satu-satunya bukti anti-rollback, sparse, TrustZone, dan mount.
3. `boot1` + `boot2` — jalur rollback preloader.
4. Partisi identitas bila user minta; simpan di luar mesin ini.

Ekstrak teks penting:

```bash
strings -n 6 expdb.bin | grep -Ei 'ver:|assert|magic number|otp|fail,ret' | tail -40
```

## P3. Firmware

```bash
bash $S/get-firmware.sh plan <vendor> <model> [kode]
bash $S/get-firmware.sh download <url> [--sha256 X]
bash $S/get-firmware.sh extract <arsip>
bash $S/get-firmware.sh decrypt <file.ofp>
bash $S/get-firmware.sh validate <folder>
```

Aturan:

- Cari dengan web search, bukan scraping situs berbayar. Prioritaskan sumber
  resmi/vendor atau cermin komunitas yang punya checksum.
- Jangan unduh tanpa memeriksa checksum bila tersedia.
- Arsip besar ke SSD; staging flash ke disk internal.
- Set terdekripsi harus punya `auth_sv5.auth`, `preloader_*.bin`, scatter,
  dan image per partisi. Tanpa itu, jangan lanjut.
- Cocokkan SoC/project di nama preloader dengan perangkat nyata.
- **Anti-rollback**: level firmware >= level OTP perangkat. Baca OTP dari
  `expdb` (`ver:(verk,verc,otp)=(x,x,N)`), bukan dari tanggal rilis.
  Contoh nyata: `(0,0,4) fail` berarti firmware terlalu tua.
- Kalau semua kandidat tersedia ditolak: berhenti, laporkan bukti, jangan
  coba memaksa dengan menulis preloader lama.

## P4. Flash

Hanya setelah P0-P3 dan konfirmasi user.

```bash
# 1. rencana tanpa menulis
$PY $S/mtkctl.py flash --dry-run --fw <dir> \
    --partition lk boot system

# 2. boot chain lebih dulu, verifikasi read-back
$PY $S/mtkctl.py flash --gate --allow-flash --verify --fw <dir> \
    --partition lk lk2 boot recovery odmdtbo ...

# 3. filesystem besar setelah boot chain lolos
$PY $S/mtkctl.py flash --gate --allow-flash --verify --fw <dir> \
    --partition system=system.img vendor=vendor.img userdata=userdata.img
```

Prinsip:

- Offset selalu dari `gpt.json` perangkat; nama partisi hanya pemetaan.
- Sparse dikonversi otomatis; ukuran raw harus muat di partisi.
- Satu sesi DA untuk seluruh rangkaian; berhenti di kegagalan pertama.
- Probe baca kecil sebelum menulis; gagal probe = eMMC/DA tidak merespons.
- Timeout adaptif: ≥1 GiB minimal 4 jam (laju nyata ±1.68 MB/s).
- Setelah tahap menentukan, boot sekali dan dump `expdb`. Bukti, bukan logo.
- `/data` invalid bukan alasan menulis ulang semuanya: tulis `userdata`
  valid, nol-kan `metadata` dan `frp`, lalu biarkan Android membuat state.

## P5. Verify

```bash
$PY $S/mtkctl.py verify --gate --fw <dir> --partition lk,boot,sspm,logo
```

Syarat lulus: byte identik, bukan "ok=True". Kalau beda dan mayoritas nol,
jalur tulis yang bermasalah, bukan firmware.

## P6. Preloader

Hanya bila bukti menunjukkan mismatch, misalnya TrustZone ASSERT
`tz_update_reserved_mem ... exceeds ...` padahal boot chain read-back identik.

```bash
$PY $S/mtkctl.py preloader dump --gate                     # wajib dulu
$PY $S/mtkctl.py preloader write --gate --allow-preloader \
    --preloader-file <preloader>.bin                       # izin eksplisit
$PY $S/mtkctl.py preloader restore --gate --allow-preloader
```

Aturan: cadangan `boot1`/`boot2` wajib ada dan lolos validasi layout; hanya
region `0x800..` yang diganti; byte di luar region preloader tidak disentuh;
baca balik wajib identik.

## P7. Recover

Urutan diagnosis untuk perangkat brick, hentikan di tanda pertama yang cocok:

1. `para`/`misc` berisi `boot-recovery` -> perbaiki `para`, jangan flash semua.
2. `expdb` `ver:(...,otp)` fail -> firmware tidak kompatibel; ganti set.
3. `error magic number 0xED26FF3A` -> sparse ditulis mentah; konversi ulang.
4. Boot crash dengan boot chain identik -> baca `expdb`, periksa TrustZone.
5. Charge mode jalan, Android gagal -> `/data` invalid.
6. Satu `MMC error 0xc0040030` -> transien; ulangi baca dalam sesi sama.

## P8. usb-filter

```bash
bash $S/install-usb-filter.sh            # pasang unit system (butuh sudo)
systemctl start usb-filter
journalctl -u usb-filter -f
systemctl stop usb-filter
bash $S/usb-filter.sh --snapshot         # sekali jalan, tanpa service
bash $S/usb-filter.sh --duration=60      # uji terbatas, tanpa service
```

Unit berjalan sebagai user; event udev dilewati otomatis dan polling
`lsusb` 1 detik yang dipakai (cukup untuk jendela preloader ±3 detik).
Log ganda: journal + `$D/logs/usb-filter.log`.

Bila sudo tidak tersedia, pasang sebagai layanan user:

```bash
bash $S/usb-filter-install-user.sh       # tanpa sudo, ke ~/.config/systemd/user
systemctl --user start usb-filter
journalctl --user -u usb-filter -f
```

Jangan mengklaim unit terpasang sebelum `systemctl cat usb-filter` (atau
`systemctl --user cat usb-filter`) berhasil dibaca.

## Prompt wajib tanya

Kalau user tidak menyebut perangkat, tanya ringkas (satu pesan):

1. Model dan kode perangkat (mis. OPPO F7 / CPH1819)? SoC kalau tahu.
2. Gejala: mati total, bootloop, logo saja, recovery, atau hidup normal?
3. Ada akses test point? Sudah pernah dibuka?
4. Data penting? Boleh hilang?
5. Firmware sudah ada di disk, atau harus dicari dan diunduh?

Setelah dijawab, pilih subperintah dan mulai dari P0. Jangan menulis apa pun
sebelum P1-P3 selesai dan user menyetujui.

## Profil perangkat

Setiap folder `devices/<vendor>-<model>/` berisi:

| File | Isi |
|---|---|
| `profile.json` | SoC, project, boot region, VID/PID, nama preloader/auth |
| `aliases.txt` | alias prompt (satu per baris, huruf kecil) |
| `partition-map.json` | offset terverifikasi (dipakai `scatter2gpt.py --ref` dan guard `flash`) |
| `README.md` | identitas, firmware valid, gejala khas, perintah siap pakai |

- `devices/oppo-f7/` — CPH1819, MT6771, boot region `0x80000`, A.38.
- `devices/vivo-y12/` — PD1901BF/PD1901EF, MT6765 `k62v1_64_bsp`, boot region `0x100000`.
- Template profil baru: `devices/_template/README.md`.

Boot region berbeda antar SoC (`0x80000` MT6771 vs `0x100000` MT6765).
Jangan pernah menyalin `profile.json` antar perangkat tanpa memeriksa
`boot_region`.

## Referensi

- `references/workflow.md` — alur detail per fase dan kriteria lulus.
- `references/diagnostic-signatures.md` — arti tiap signature error.
- `references/partition-map-oppo-f7.md` — offset terverifikasi CPH1819.
- `references/case-study-oppo-f7.md` — kronologi perbaikan lengkap + pelajaran.
- `references/firmware-sourcing.md` — sumber, verifikasi, anti-rollback.

## Exit code

| Kode | Arti |
|---|---|
| 0 | selesai tanpa kegagalan |
| 1 | kegagalan operasi (baca/tulis/verifikasi) |
| 2 | diblokir: butuh izin user atau partisi dilindungi |
| 3 | aset tidak lengkap (firmware, GPT, cadangan) |
| 4 | timeout watchdog; sesi DA mati, ulangi dari TP |
| 5 | perangkat tidak merespons / bukan BROM |
| 6 | preloader gagal tulis atau read-back |

Laporkan kode ini ke user bersama langkah berikutnya.
