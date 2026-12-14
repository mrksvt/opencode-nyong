# Verified CPH1819 partition map

Source: device GPT from repaired OPPO F7 CPH1819, MT6771, project `oppo6771_17331`. Values are byte offsets and byte lengths. Abort if current-device GPT differs.

| Partition | Offset | Length | Purpose |
|---|---:|---:|---|
| `boot_para` | `0x0000000000008000` | `0x0000000000100000` | MTK boot parameters |
| `recovery` | `0x0000000000108000` | `0x0000000004000000` | Recovery image |
| `para` | `0x0000000004108000` | `0x0000000000080000` | Boot command and OPPO environment |
| `expdb` | `0x0000000006888000` | `0x0000000001400000` | Persistent boot/crash log |
| `frp` | `0x0000000007c88000` | `0x0000000000100000` | Factory Reset Protection state |
| `metadata` | `0x000000000dd88000` | `0x0000000002000000` | Android metadata/encryption state |
| `seccfg` | `0x0000000011000000` | `0x0000000000800000` | Security/lock configuration |
| `md1img` | `0x0000000014d00000` | `0x0000000006400000` | Modem firmware |
| `spmfw` | `0x000000001b100000` | `0x0000000000100000` | Power firmware |
| `scp1` | `0x000000001b200000` | `0x0000000000600000` | SCP copy 1 |
| `scp2` | `0x000000001b800000` | `0x0000000000600000` | SCP copy 2 |
| `sspm_1` | `0x000000001be00000` | `0x0000000000100000` | SSPM copy 1 |
| `sspm_2` | `0x000000001bf00000` | `0x0000000000100000` | SSPM copy 2 |
| `cam_vpu1` | `0x000000001c000000` | `0x0000000000f00000` | Camera VPU 1 |
| `cam_vpu2` | `0x000000001cf00000` | `0x0000000000f00000` | Camera VPU 2 |
| `cam_vpu3` | `0x000000001de00000` | `0x0000000000f00000` | Camera VPU 3 |
| `lk` | `0x0000000024d00000` | `0x0000000000500000` | Little Kernel copy 1 |
| `lk2` | `0x0000000025200000` | `0x0000000000500000` | Little Kernel copy 2 |
| `boot` | `0x0000000025700000` | `0x0000000002000000` | Android boot image |
| `logo` | `0x0000000027700000` | `0x0000000001000000` | Logo image |
| `odmdtbo` | `0x0000000028700000` | `0x0000000001000000` | ODM DTBO |
| `tee1` | `0x0000000029700000` | `0x0000000000500000` | TEE copy 1 |
| `tee2` | `0x0000000029c00000` | `0x0000000000c00000` | TEE copy 2 |
| `odm` | `0x000000002a800000` | `0x0000000010000000` | ODM filesystem |
| `vendor` | `0x000000003a800000` | `0x0000000053000000` | Vendor filesystem |
| `system` | `0x000000008d800000` | `0x000000010d000000` | System filesystem |
| `cache` | `0x000000019a800000` | `0x000000001b000000` | Cache filesystem |
| `userdata` | `0x00000001b5800000` | `0x0000000cd64fbe00` | Userdata filesystem |

## eMMC boot regions

Both `boot1` and `boot2` were dumped as 0x80000-byte regions:

| Offset | Magic/content | Rule |
|---:|---|---|
| `0x000` | `EMMC_BOOT` | Preserve exactly |
| `0x200` | `BRLYT` | Preserve exactly |
| `0x800` | `MMM` preloader | Replace only through merged boot-region image |

Observed old preloader size: `0x48BFC`. A.38 preloader size: `0x435F4`. When replacing shorter image, zero stale bytes from end of new image through end of old image; preserve everything else.

## Never-touch default set

Preserve unless separate evidence and explicit user authorization require otherwise:

- `proinfo`
- `nvram`
- `nvdata`
- `persist`
- `seccfg`

These contain identity, radio calibration, persistent hardware state, or security configuration. Full-format operations are prohibited by default.
