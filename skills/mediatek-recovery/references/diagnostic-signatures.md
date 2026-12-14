# Diagnostic signatures

## USB modes

| Signature | Meaning | Action |
|---|---|---|
| `0e8d:0003` | MediaTek BROM | Start mtkclient BROM flow; keep TP until payload gate |
| `22d9:0006` | OPPO preloader | TP timing failed or was released early; retry |
| `0e8d:20ff` | Charge mode | Preloader/power/display path functioning |
| `22d9:2046` | Android/OPPO mode observed | Android progressed far enough to enumerate |
| dmesg high-speed attempt + descriptor error | SoC/USB PHY alive, firmware not answering | Inspect boot logs; not same as no power |

## Anti-rollback

```text
[ver]ver:(verk,verc,otp)=(0, 0, 4) fail,ret=0x104001
```

OTP fuse level is 4; loaded component is level 0. A.07 is rejected. Stop using that boot-chain set.

```text
[ver]ver:(verk,verc,otp)=(4, 4, 4) ok
```

Observed accepted level. A.38 final coherent set booted successfully. Do not assume newer release always passes: tested A.43 `sspm` was rejected.

## Sparse image written raw

```text
[OppoOdmPartLoadPartInf] read ... error magic number 0xED26FF3A
```

`0xED26FF3A` is Android sparse magic. Raw DA writer stored sparse container instead of filesystem. Run `simg2img`, validate expanded size against partition, rewrite raw image.

Parser detail: sparse fields needed for expected size occupy first 20 bytes. Correct unpack input is `head[:20]`, not `head[:24]`.

## TrustZone / preloader mismatch

```text
tz_update_reserved_mem:200 0x81E00000 exceeds 0x7FD07000
```

Preloader and boot-chain memory maps are incoherent. If A.38 key partitions read back byte-identical, replace preloader with A.38 using merged boot1/boot2 layout. Back up both boot regions first.

## Data-state failure

Symptoms after coherent boot-chain flash:

- Display and charging mode work.
- Android enters abnormal Settings/recovery fallback.
- User state fails to initialize or mount.

Fix proven on this device: write valid A.38 raw ext4 `userdata`, zero `metadata`, zero `frp`, then boot into Setup Wizard. This destroys user data and clears FRP state; require ownership and explicit confirmation.

## Transient eMMC/DA behavior

```text
MMC error (0xc0040030)
```

One occurrence is not proof of dead eMMC. Retry read in same persistent DA session and verify full output length/content. Device ultimately showed healthy Hynix `HCG8a4` storage.

`mtkclient readflash()` may return `True` after failed/incomplete read. Always inspect file existence and exact expected size.

## libusb crash caused by timeout mechanism

```text
rc=139
```

`signal.alarm` raised an exception inside libusb/ctypes, crossing C frame and causing SIGSEGV. Use a separate `threading.Timer`; on timeout print stacks and call `os._exit(4)`.

## Timeout sizing

Measured long-write speed was about 1.68 MB/s. Old ~69-minute deadline killed healthy userdata write. Use minimum four hours for images >=1 GiB and one hour for smaller writes.
