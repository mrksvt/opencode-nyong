---
name: preflight-resource-check
description: Cek baterai, adaptor AC, storage, dan RAM sebelum tugas panjang (build Gradle, connectedDebugAndroidTest, uji perangkat berjam-jam, unduh dependency, sesi multi-work-unit). Gunakan setiap kali pekerjaan butuh waktu atau kapasitas besar, dan sebelum memulai sesi kerja baru.
---

# Preflight Pemeriksaan Sumber Daya

Aturan wajib: **sebelum** mengerjakan hal yang butuh waktu atau kapasitas besar, jalankan
`scripts/preflight.sh` dan laporkan hasilnya. Jangan mulai build atau uji perangkat kalau
baterai kritis dan adaptor tidak tersambung.

## Kapan wajib dipakai

- Sebelum `./gradlew` apa pun yang lebih berat dari `tasks` (assemble, lint, test, connected).
- Sebelum `connectedDebugAndroidTest` atau uji alur di perangkat fisik (bisa puluhan menit).
- Sebelum pekerjaan yang mengunduh dependency baru atau menyinkronkan Gradle.
- Sebelum memulai sesi kerja baru atau setelah jeda panjang.
- Sebelum kerja multi-work-unit (plan dengan banyak WP/T).

## Kapan boleh dilewati

- Perintah baca ringan: `git status`, `grep`, `sed`, membaca file.
- Perintah sekali jalan di bawah ~10 detik yang tidak menulis disk besar.

## Cara pakai

```
bash ~/.config/opencode/skills/preflight-resource-check/scripts/preflight.sh
```

Keluaran: satu blok ringkas berisi baterai host, status adaptor AC, disk, RAM, baterai
perangkat, storage perangkat, dan RAM perangkat. Skrip mengakhiri dengan `VERDICT`:

- `VERDICT: OK` - boleh lanjut.
- `VERDICT: WARN` - boleh lanjut, tapi laporkan risiko ke user dan tawarkan cara menghemat.
- `VERDICT: STOP` - jangan mulai pekerjaan berat. Minta user menyambungkan charger atau
  membersihkan storage, lalu jalankan ulang skrip.

Exit code: `0` OK, `1` WARN, `2` STOP.

## Ambang batas

| Sumber | STOP | WARN |
| --- | --- | --- |
| Baterai host tanpa adaptor AC | < 25 persen | < 50 persen |
| Baterai host dengan adaptor AC | - | < 10 persen |
| Disk host (free) | < 5 GiB | < 10 GiB |
| RAM host (tersedia) | < 1 GiB | < 2 GiB |
| Baterai perangkat | < 20 persen | < 40 persen |
| Storage perangkat (free) | < 300 MiB | < 1 GiB |
| RAM perangkat (MemAvailable) | < 300 MiB | < 600 MiB |

Perangkat dilewati otomatis bila `adb` tidak ada atau tidak ada perangkat tersambung; hasilnya
dicatat sebagai `skip`, bukan STOP.

## Cara menindaklanjuti

- `STOP`: hentikan niat menjalankan build/uji. Sampaikan angka yang gagal ke user dan minta
  tindakan nyata (sambungkan charger, hapus `.gradle/caches` atau `build/`, tutup aplikasi).
- `WARN`: lanjutkan hanya kalau pekerjaan tersisa pendek; persempit perintah (mis. satu task
  Gradle alih-alih tiga, `--offline` bila cache lengkap).
- Catat hasil preflight di log plan (`.work/PLAN-*.md`) bila pekerjaan yang dilakukan panjang.

## Mencatat di laporan

Sertakan ringkasan satu baris, misalnya:

```
Preflight: host batt 78% (AC tersambung), disk 42G free, RAM 9.1G avail;
device ZP2222SQLL batt 64%, storage 21G free, RAM 1.6G avail -> OK
```

## Batasan

- Skrip ini hanya membaca. Tidak mengubah konfigurasi apa pun.
- Pada laptop dengan beberapa baterai, semua baterai dilaporkan dan yang terendah dipakai
  sebagai penilaian.
- Status adaptor AC dibaca dari `AC`, `ADP1`, `ACAD`, atau `ucsi-source-psy-*` di
  `/sys/class/power_supply`. Kalau nama lain, tambahkan variabel `PSU_AC_GLOB` saat memanggil
  skrip.
