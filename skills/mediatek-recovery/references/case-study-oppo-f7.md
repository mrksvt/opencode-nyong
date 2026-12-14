# Completed repair breakdown

Date: 20–21 Nov 2026. Result: OPPO F7 CPH1819 booted Android normally and returned to active use.

## Device evidence

- Model: OPPO F7 CPH1819.
- SoC/project: MT6771 / `oppo6771_17331`.
- eMMC: Hynix `HCG8a4`, healthy after repeated full reads/writes.
- BROM: `0e8d:0003`.
- Charge mode: `0e8d:20ff`.
- Android/OPPO observed: `22d9:2046`.
- Device serial observed: `GAN7DIU8TCIJKNLV`.

## Chronology

1. Initial phone forced `RECOVERY MODE`; ADB existed but unauthorized.
2. Test point gave persistent MTK BROM. Kamakiri `mt6771_payload.bin` bypass and patched DA established one mtkclient session.
3. GPT was dumped and fixed offsets recorded. First `MMC error (0xc0040030)` proved transient after later successful reads; eMMC was not dead.
4. `para` contained stale `boot-recovery`. Backup and clean `ENV_v1` removed forced-recovery path; `off-mode-charge=0` restored normal USB-triggered boot behavior.
5. Phone reached OPPO logo but still failed Android. `expdb` became decisive evidence source.
6. A.07 boot-chain attempt failed anti-rollback: `(verk,verc,otp)=(0,0,4)`. OTP level 4 rejected it.
7. A.38 boot-chain images passed level-4 checks. Tested A.43 `sspm` was rejected, proving release date alone was unsafe selection logic.
8. Filesystem partitions initially failed because OPPO images were Android sparse. `expdb` showed magic `0xED26FF3A`. Flasher gained automatic `simg2img` conversion and expected raw-size parsing.
9. A.38 boot chain, `odm`, `cache`, `system`, and `vendor` were written. `lk`, `lk2`, `boot`, `sspm`, and `logo` read back byte-identical.
10. Boot still failed with TrustZone ASSERT: `tz_update_reserved_mem:200 0x81E00000 exceeds 0x7FD07000`. Cause: newer original preloader memory layout mixed with A.38 chain.
11. eMMC boot1 and boot2 were backed up. Layout was proven: `EMMC_BOOT@0x0`, `BRLYT@0x200`, `MMM preloader@0x800`.
12. A safe merged boot-region image replaced only preloader at `0x800`, zeroed stale tail from old longer preloader, and preserved headers/all unrelated bytes. Both boot regions were written and read back.
13. A.38 preloader restored coherent TrustZone layout. Phone reached charge mode with working display.
14. Remaining abnormal Settings fallback was traced to invalid `/data`, not hardware or full eMMC.
15. `--wipe-data` wrote valid A.38 ext4 userdata and zeroed metadata + FRP. Sparse parser bug was corrected from `head[:24]` to `head[:20]`.
16. First long userdata retry was cut by undersized watchdog. Live rate was about 1.68 MB/s. Watchdog policy changed to four hours for >=1 GiB.
17. Full userdata write completed. Android recreated state, opened Setup Wizard, and booted normally.

## Script inventory

### `/home/mrksvt/Documents/Android/Oppo/FLASH-F7.sh`

User-facing launcher. Parses flash modes, checks firmware location/process conflicts, prints test-point instructions, defaults USB/DA tracing, launches one-session Python flasher, records log, and explains next action from exit code.

### flasher sesi perbaikan (arsip historis)

Path asli sesi perbaikan sudah tidak ada karena `/tmp` dihapus. Implementasi
yang masih dipakai sekarang adalah `scripts/mtkctl.py` (subcommand `flash`).


Original core flasher. Bundled portable derivative: `scripts/flash_cph1819.py`.

Features:

- Fixed GPT offsets verified on target.
- Phase 1, phase 2, canary, selected partitions, skip list, dry-run.
- BROM payload release gate.
- DA probe and USB/DA instrumentation.
- Sparse detection and `simg2img` conversion.
- Retry and thread-watchdog policy.
- Key-partition read-back verification.
- `expdb` dump.
- boot1/boot2 preloader dump, safe merged write, and restore.
- `--wipe-data`: userdata + zero metadata/FRP.

### `/home/mrksvt/Documents/Android/Oppo/A38-FLASH.sh`

Compatibility alias to main launcher.

### launcher diagnosa sesi perbaikan (arsip historis)

Read-only diagnostic launcher/core. Dumps `expdb`, `boot_para`, `seccfg`, `para`, `lk`, and `boot`; checks output and compares firmware hashes; extracts relevant boot-log strings.

### perbaikan `para` sesi perbaikan (arsip historis)

Setara fungsional sekarang: tulis `para` dengan `mtkctl.py flash --partition para`.

Build/use full clean `para` image with valid `ENV_v1`; select charging or direct-boot behavior; dump old content; write fixed offset; read back exact bytes.

### monitor USB sesi perbaikan (arsip historis)

Pengganti sekarang: `scripts/usb-filter.sh` + unit `usb-filter.service`.

Monitors USB enumeration and dmesg. Distinguishes no power, alive PHY with failed descriptor, preloader, BROM, charge mode, and Android modes.

## Failed approaches retained as guardrails

- Treating first MMC error as dead eMMC.
- Flashing A.07 despite OTP fuse 4.
- Assuming A.43 must pass because newer.
- Writing Android sparse images directly through raw DA.
- Rewriting verified images without reading `expdb`.
- Writing preloader at boot offset 0 and destroying `EMMC_BOOT`/`BRLYT`.
- Using `signal.alarm` around libusb.
- Setting timeout from optimistic 2 MB/s estimate.
- Trusting `readflash()` boolean without checking output.
- Reconnecting mtkclient between partitions.
- Keeping live firmware on external USB storage during phone transfer.
