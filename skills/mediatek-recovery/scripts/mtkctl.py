#!/usr/bin/env python3
"""
mtkctl.py — MediaTek BROM recovery toolkit (generic core).

Dirancang untuk dipakai lewat skill `mediatek-recovery`, bukan dijalankan
manual tanpa membaca SKILL.md.

Subcommand:
    info       deteksi mode USB, port, dan (bila BROM) SoC/eMMC/GPT
    dump       dump GPT, partisi pilihan, expdb, preloader boot1/boot2
    flash      tulis image ke partisi memakai offset GPT yang diverifikasi
    verify     baca balik partisi dan bandingkan byte-per-byte
    preloader  dump / write / restore preloader eMMC boot1+boot2

Prinsip yang diwarisi dari perbaikan OPPO F7:
  - satu sesi DA persisten, tanpa reconnect antar-partisi
  - offset dari GPT perangkat, diverifikasi sebelum menulis
  - sparse image (0xED26FF3A) selalu dikonversi dulu
  - watchdog thread, bukan signal.alarm (SIGSEGV di dalam libusb)
  - preloader eMMC butuh header EMMC_BOOT/BRLYT dipertahankan
  - readflash() True tidak cukup: ukuran file wajib diverifikasi
"""

import argparse
import faulthandler
import json
import logging
import os
import shutil
import struct
import subprocess
import sys
import threading
import time

HOME_DIR = os.environ.get(
    "MTKCTL_HOME",
    os.path.join(os.path.expanduser("~"), ".local", "share", "mediatek-recovery"))

MTKC = os.environ.get("MTKCLIENT_DIR", os.path.join(HOME_DIR, "bin", "mtkclient"))
LOGDIR = os.environ.get("MTKCTL_LOGS", os.path.join(HOME_DIR, "logs"))
STAGING = os.environ.get("MTKCTL_STAGING", os.path.join(HOME_DIR, "staging"))


def resolve_device():
    """Nama folder profil perangkat aktif, atau None."""
    dev = os.environ.get("MTKCTL_DEVICE", "").strip()
    if not dev:
        return None
    return os.path.basename(os.path.normpath(dev))


def resolve_state():
    """State per perangkat bila MTKCTL_DEVICE diset.

    Tanpa ini, gpt.json OPPO F7 akan terbaca oleh sesi Vivo Y12 dan flash
    memakai offset perangkat yang salah. Override eksplisit MTKCTL_STATE
    tetap menang.
    """
    env = os.environ.get("MTKCTL_STATE", "").strip()
    if env:
        return env
    dev = resolve_device()
    if dev:
        return os.path.join(HOME_DIR, "state", dev)
    return os.path.join(HOME_DIR, "state")


STATE = resolve_state()

SPARSE_MAGIC = b"\x3a\xff\x26\xed"          # 0xED26FF3A little-endian on disk
SPARSE_MAGIC_BE = 0xED26FF3A

# Identitas/keamanan: tidak boleh ditulis tanpa izin eksplisit.
PROTECTED = {
    "proinfo", "nvram", "nvdata", "persist", "seccfg",
    "protect1", "protect2", "proinfo", "otp", "efuse",
}
BOOT_PARTTYPES = {"boot1", "boot2"}

# Batas perangkat yang boleh ditulis. Diisi oleh run_profile()/CLI.
ALLOW_FLASH = False
ALLOW_PRELOADER = False
ALLOW_PROTECTED = False

G = "\033[32m"; Y = "\033[33m"; R = "\033[31m"; C = "\033[36m"; D = "\033[2m"; B = "\033[1m"; N = "\033[0m"


def log(msg=""):
    print(msg, flush=True)


def banner(msg):
    log(f"{C}{B}{msg}{N}")


def die(code, msg):
    log(f"{R}{B}{msg}{N}")
    sys.exit(code)


# --------------------------------------------------------------------------
# watchdog: thread, bukan SIGALRM
# --------------------------------------------------------------------------
class watchdog:
    """Batas waktu operasi tanpa melempar exception ke dalam ctypes/libusb.

    signal.alarm pernah memicu SIGSEGV (rc=139) karena TimeoutError menembus
    frame C libusb. Timer thread + os._exit() tidak menyentuh frame itu.
    """

    def __init__(self, sec, label="operasi"):
        self.sec = sec
        self.label = label
        self.timer = None

    def _fire(self):
        log("")
        log(f"{R}{B}  TIMEOUT: {self.label} > {self.sec}s{N}")
        try:
            faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
        except Exception:
            pass
        log(f"{Y}  Sesi DA mati. Masuk ulang lewat TP/BROM.{N}")
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(4)

    def __enter__(self):
        if self.sec > 0:
            self.timer = threading.Timer(self.sec, self._fire)
            self.timer.daemon = True
            self.timer.start()
        return self

    def __exit__(self, *exc):
        if self.timer is not None:
            self.timer.cancel()
        return False


def timeout_for(nbytes, floor=1800, per_mb=1.2, cap=4 * 60 * 60):
    """Timeout adaptif. Laju tulis terukur ~1.68 MB/s; beri margin besar."""
    est = nbytes / 1e6 * per_mb
    return int(min(cap, max(floor, est)))


# --------------------------------------------------------------------------
# gate titik aman lepas pinset
# --------------------------------------------------------------------------
class TpGate(logging.Handler):
    """Berhenti tepat setelah payload BROM terkirim.

    TP harus ditahan selama payload dikirim. Setelah itu BROM dikendalikan
    host, jadi TP boleh dilepas. Lepas terlalu awal -> preloader jalan ->
    anti-rollback/reset. Masih ditahan saat DA jump -> SoC reset.
    """

    TRIGGER = "Successfully sent payload"

    def __init__(self, prompt=True):
        super().__init__()
        self.prompt = prompt
        self.fired = False

    def emit(self, record):
        if self.fired:
            return
        try:
            msg = record.getMessage()
        except Exception:
            return
        if self.TRIGGER not in msg:
            return
        self.fired = True
        log("")
        log(f"{Y}{B}  ============================================{N}")
        log(f"{G}{B}    >>> LEPAS PINJET SEKARANG <<<{N}")
        log(f"{Y}{B}  ============================================{N}")
        log(f"{D}  BROM sudah diambil alih; TP tidak diperlukan lagi.{N}")
        log("")
        if self.prompt:
            try:
                input(f"{G}  Tekan ENTER setelah pinset dilepas... {N}")
            except EOFError:
                log(f"{Y}  stdin tertutup; lanjut tanpa konfirmasi.{N}")
        log("")


# --------------------------------------------------------------------------
# sparse image
# --------------------------------------------------------------------------
def sparse_raw_size(path):
    """Ukuran raw dari header sparse. Field yang dipakai ada di 20 byte awal."""
    with open(path, "rb") as fh:
        head = fh.read(28)
    if len(head) < 20:
        return None
    magic, major, _minor, _fhs, _chs, blk, tot = struct.unpack("<IHHHHII", head[:20])
    if magic != SPARSE_MAGIC_BE:
        return None
    if major != 1 or not blk or not tot:
        raise ValueError(f"header sparse tidak valid: major={major} blk={blk} tot={tot}")
    return blk * tot


def is_sparse(path):
    try:
        with open(path, "rb") as fh:
            return fh.read(4) == SPARSE_MAGIC
    except OSError:
        return False


def ensure_raw(path, work, max_retries=2):
    """Konversi sparse -> raw. Mengembalikan (path_raw, dibuat_baru)."""
    if not is_sparse(path):
        return path, False
    want = sparse_raw_size(path)
    out = os.path.join(work, os.path.basename(path) + ".raw")
    if want and os.path.exists(out) and os.path.getsize(out) == want:
        log(f"{D}    raw sudah ada: {os.path.basename(out)} ({want / 1e9:.2f} GB){N}")
        return out, False
    if not shutil.which("simg2img"):
        raise RuntimeError("simg2img tidak ada (paket android-sdk-platform-tools)")
    need = (want or 0) - (os.path.getsize(out) if os.path.exists(out) else 0)
    free = shutil.disk_usage(work).free
    if need > free:
        raise RuntimeError(
            f"ruang tidak cukup untuk raw: butuh {need / 1e9:.2f} GB, "
            f"tersedia {free / 1e9:.2f} GB di {work}")
    if os.path.exists(out):
        os.unlink(out)
    for attempt in range(1, max_retries + 1):
        log(f"{D}    sparse -> raw: {os.path.basename(path)}"
            f"{'' if attempt == 1 else f' (percobaan {attempt})'} ...{N}")
        t = time.time()
        r = subprocess.run(["simg2img", path, out], capture_output=True, text=True)
        ok = r.returncode == 0 and os.path.exists(out)
        if ok and want:
            ok = os.path.getsize(out) == want
        if ok:
            log(f"{D}    raw {os.path.getsize(out) / 1e9:.2f} GB dalam {time.time() - t:.0f}s{N}")
            return out, True
        log(f"{Y}    simg2img gagal: {r.stderr.strip() or r.returncode}{N}")
    raise RuntimeError("simg2img gagal setelah beberapa percobaan")


def zeros_file(size, work):
    os.makedirs(work, exist_ok=True)
    out = os.path.join(work, f"zeros-{size}.bin")
    if os.path.exists(out) and os.path.getsize(out) == size:
        return out
    with open(out, "wb") as fh:
        chunk = b"\x00" * (1 << 20)
        left = size
        while left > 0:
            n = min(len(chunk), left)
            fh.write(chunk[:n])
            left -= n
    return out


# --------------------------------------------------------------------------
# USB / port detection (tanpa mtkclient, aman dipanggil kapan saja)
# --------------------------------------------------------------------------
MTK_VIDS = {"0e8d": "MediaTek", "22d9": "OPPO", "2717": "Xiaomi",
            "2a70": "OnePlus", "18d1": "Google", "0bb4": "HTC", "05c6": "Qualcomm"}

MODE_NAMES = {
    ("0e8d", "0003"): "BROM",
    ("0e8d", "2000"): "PRELOADER/DA",
    ("0e8d", "2001"): "PRELOADER/DA",
    ("0e8d", "201d"): "PRELOADER/DA",
    ("0e8d", "3000"): "MTK DA",
    ("0e8d", "20ff"): "CHARGE_ONLY",
    ("22d9", "0006"): "OPPO_PRELOADER",
}


def lsusb_devices():
    out = []
    try:
        txt = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return out
    for line in txt.splitlines():
        if " ID " not in line:
            continue
        try:
            bus = line.split()[1]
            ident = line.split(" ID ")[1].split()[0]
            vid, pid = ident.split(":")
        except (IndexError, ValueError):
            continue
        out.append({"bus": bus, "vid": vid.lower(), "pid": pid.lower(),
                    "id": f"{vid.lower()}:{pid.lower()}", "desc": line.strip()})
    return out


def classify(dev):
    key = (dev["vid"], dev["pid"])
    if key in MODE_NAMES:
        return MODE_NAMES[key]
    if dev["vid"] in MTK_VIDS:
        return f"{MTK_VIDS[dev['vid']].upper()}_OTHER"
    return "OTHER"


def find_mode(want):
    for dev in lsusb_devices():
        if classify(dev) == want:
            return dev
    return None


def usb_ports():
    """Port USB yang punya jejak enumerasi di dmesg (termasuk gagal)."""
    res = {}
    try:
        txt = subprocess.run(["dmesg"], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return res
    for line in txt.splitlines():
        if "usb " not in line:
            continue
        parts = line.split()
        for i, tok in enumerate(parts):
            if tok == "usb" and i + 1 < len(parts):
                port = parts[i + 1].rstrip(":")
                if "-" in port and ":" not in port:
                    res.setdefault(port, []).append(line.strip())
                break
    return res


def dmesg_tail(n=25, port=None):
    try:
        txt = subprocess.run(["dmesg"], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return []
    lines = [ln for ln in txt.splitlines() if "usb" in ln.lower()]
    if port:
        lines = [ln for ln in lines if f"usb {port}" in ln]
    return lines[-n:]


# --------------------------------------------------------------------------
# sesi mtkclient
# --------------------------------------------------------------------------
def mtk_imports():
    if not os.path.isdir(MTKC):
        die(3, f"mtkclient tidak ditemukan: {MTKC}")
    if MTKC not in sys.path:
        sys.path.insert(0, MTKC)
    os.chdir(MTKC)
    from mtkclient.config.mtk_config import MtkConfig      # noqa: F401
    from mtkclient.Library.mtk_class import Mtk            # noqa: F401
    from mtkclient.Library.DA.mtk_da_handler import DaHandler  # noqa: F401
    from mtkclient.Library.mtk_main import ArgHandler      # noqa: F401
    return MtkConfig, Mtk, DaHandler, ArgHandler


def build_args(**kw):
    base = dict(
        gpt_file=None, vid=None, pid=None, stock=None, noreconnect=None,
        uartloglevel=None, logchannel=None, payload=None, appid=None, loader=None,
        da_address=None, brom_address=None, watchdog_address=None, skipwdt=None,
        uart_address=None, var1=None, preloader=None, write_preloader_to_file=None,
        generatekeys=None, ptype=None, socid=None, crash=None,
        gpt_num_part_entries=None, gpt_part_entry_size=None,
        gpt_part_entry_start_lba=None, loglevel=logging.INFO, cmd="printgpt",
        directory=STATE, partitionname=None, filename=None, parttype="user",
        offset=None, length=None, sectors=None, subcmd=None, mountpoint=None,
        rw=None, parttype_b=None,
    )
    base.update(kw)
    return argparse.Namespace(**base)


class Session:
    """Satu sesi BROM/DA. Semua operasi perangkat lewat objek ini."""

    def __init__(self, auth=None, preloader=None, gate=False, prompt=True,
                 trace=False, loader=None, ptype=None, var1=None, stock=None,
                 noreconnect=None, logchannel=None, uartloglevel=None):
        self.logchannel = logchannel
        self.uartloglevel = uartloglevel
        self.auth = auth
        self.preloader = preloader
        self.loader = loader
        self.ptype = ptype
        self.var1 = var1
        self.stock = stock
        self.noreconnect = noreconnect
        self.gate = gate
        self.prompt = prompt
        self.trace = trace
        self.mtk = None
        self.undo = []

    def __enter__(self):
        # Gagal cepat: tanpa BROM di lsusb, handshake akan menunggu selamanya.
        # --allow-preloader membuka sesi pada mode preloader (0e8d:2000/2001/201d),
        # yang dipakai bila perangkat sudah menjalankan preloader dari eMMC.
        if (not find_mode("BROM")
                and not getattr(self, "allow_preloader_mode", False)
                and not ALLOW_PRELOADER):
            devs = [d["id"] for d in lsusb_devices() if d["vid"] in MTK_VIDS]
            die(5, "BROM 0e8d:0003 tidak terdeteksi"
                   + (f" (terlihat: {', '.join(devs)})" if devs else "")
                   + "\n  Cabut USB -> tahan TP -> colok USB -> ulangi dengan --gate"
                   + "\n  Bila perangkat ada di mode preloader: tambah --allow-preloader")
        MtkConfig, Mtk, DaHandler, ArgHandler = mtk_imports()
        os.makedirs(STATE, exist_ok=True)
        # BUANG .state lama. mtk_da_handler.connect() membaca file ini dan, bila
        # ada, memanggil daloader.reinit() lalu MELEWATI handshake BROM sama
        # sekali (mtk_da_handler.py:133). Setelah power-cycle DA tidak lagi ada
        # di DRAM, jadi .state lama membuat sesi baru buta total: tanpa
        # "Preloader - CPU:", brom=False, hwcode dari header DA, dan setiap
        # perintah gagal. Persis run e12pl-vivo-235256.
        # Set MTKCTL_KEEP_STATE=1 untuk melanjutkan sesi yang benar-benar masih
        # tersambung tanpa cabut USB.
        _st = os.path.join(STATE, ".state")
        if os.path.exists(_st) and not os.environ.get("MTKCTL_KEEP_STATE"):
            os.unlink(_st)
            log(f"{D}  .state lama dibuang (sesi baru = handshake BROM penuh){N}")
        args = build_args(preloader=self.preloader, loader=self.loader,
                          ptype=self.ptype, var1=self.var1, stock=self.stock,
                          noreconnect=self.noreconnect,
                          logchannel=self.logchannel,
                          uartloglevel=self.uartloglevel,
                          directory=STATE)
        config = MtkConfig(loglevel=logging.INFO, gui=None, guiprogress=None)
        ArgHandler(args, config)
        if self.noreconnect:
            config.reconnect = False
        if self.auth and os.path.isfile(self.auth):
            config.auth = self.auth
        config.cert = None
        if self.preloader and os.path.isfile(self.preloader):
            config.preloader_filename = self.preloader
            config.preloader = open(self.preloader, "rb").read()
        config.write_preloader_to_file = False

        banner("=== sesi BROM/DA ===")
        if self.gate:
            logging.getLogger("").addHandler(TpGate(prompt=self.prompt))

        tc = time.time()
        mtk = Mtk(config=config, loglevel=logging.INFO, serialportname=None)
        config.set_peek(mtk.daloader.peek)
        da = DaHandler(mtk, logging.INFO)
        mtk = da.connect(mtk, STATE)
        if mtk is None:
            die(5, "connect gagal: BROM tidak menjawab")
        mtk = da.configure_da(mtk)
        if mtk is None:
            die(5, "configure_da gagal")
        self.mtk = mtk
        log(f"{G}  tersambung {time.time() - tc:.1f}s "
            f"(soc={getattr(mtk.config, 'soc', '?')}, "
            f"brom={getattr(mtk.config, 'is_brom', '?')}){N}")
        if self.trace:
            self.undo = instrument(mtk.daloader)
        return self

    def __exit__(self, *exc):
        if self.undo:
            uninstrument(self.undo)
        return False

    # ---- operasi dasar ----
    def partitions(self):
        """Kembalikan dict nama -> {offset,size,parttype} dari GPT perangkat."""
        parts = {}
        # get_partition_data -> RealTimeHandler.seek('if pos <= self.filesize')
        # akan meledak bila daconfig.storage.flashsize masih None. Itu terjadi
        # karena reinit() jalan sebelum blok ekstensi DA dimuat. Baca ulang info
        # storage dulu (DA.cache: kalau sudah ada, langsung balik).
        try:
            da = getattr(self.mtk.daloader, "da", None)
            if da is not None and hasattr(da, "refresh_storage_info"):
                fs = da.refresh_storage_info(True)
                if fs is None:
                    log(f"{Y}  storage: DA tidak melaporkan ukuran eMMC/UFS{N}")
        except Exception as exc:
            log(f"{Y}  refresh_storage_info: {type(exc).__name__}: {exc}{N}")
        try:
            data = self.mtk.daloader.get_partition_data()
        except Exception as exc:
            log(f"{Y}  get_partition_data: {type(exc).__name__}: {exc}{N}")
            return parts
        if isinstance(data, list):
            for p in data:
                name = getattr(p, "name", None)
                if not name:
                    continue
                if isinstance(name, bytes):
                    name = name.decode("utf-8", "ignore")
                parts[name] = {
                    "offset": int(getattr(p, "sector", 0)) * 512
                    if getattr(p, "sector", None) is not None else None,
                    "size": int(getattr(p, "size", 0)),
                    "parttype": "user",
                }
        return parts

    def read(self, addr, length, filename, parttype="user", secs=None):
        label = f"baca {os.path.basename(filename)}"
        sec = secs or timeout_for(length)
        if os.path.exists(filename):
            os.unlink(filename)
        ok = False
        try:
            with watchdog(sec, label):
                ok = self.mtk.daloader.readflash(addr=addr, length=length,
                                                 filename=filename,
                                                 parttype=parttype, display=False)
        except Exception as exc:
            log(f"{Y}  {label}: {type(exc).__name__}: {exc}{N}")
            return False
        got = os.path.getsize(filename) if os.path.exists(filename) else 0
        if got < length:
            log(f"{Y}  {label}: hanya {got} dari {length} byte (ok={ok}){N}")
            return False
        return True

    def write(self, addr, length, filename, parttype="user", secs=None, retries=3):
        label = f"tulis {os.path.basename(filename)}"
        sec = secs or timeout_for(length)
        for attempt in range(1, retries + 1):
            try:
                with watchdog(sec, label):
                    ok = self.mtk.daloader.writeflash(addr=addr, length=length,
                                                      filename=filename,
                                                      parttype=parttype,
                                                      display=False)
            except Exception as exc:
                log(f"{Y}  {label} #{attempt}: {type(exc).__name__}: {exc}{N}")
                ok = False
            if ok:
                return True
            if attempt < retries:
                log(f"{Y}  {label}: gagal, ulangi ({attempt}/{retries}){N}")
                time.sleep(2)
        return False

    def shutdown(self):
        try:
            self.mtk.daloader.shutdown(bootmode=0)
            log(f"{G}  reset dikirim{N}")
        except Exception as exc:
            log(f"{Y}  reset: {exc}{N}")
        try:
            self.mtk.port.close()
        except Exception:
            pass


def instrument(da):
    always = ("xsend", "send_devctrl", "status")
    undo = []

    def wrap(name):
        orig = getattr(da, name, None)
        if orig is None:
            return

        def wrapper(*a, **kw):
            t = time.time()
            size = ""
            for v in a:
                if isinstance(v, (bytes, bytearray)):
                    size = f" {len(v)}B"
                    break
            try:
                return orig(*a, **kw)
            finally:
                dt = time.time() - t
                if name in always or dt > 0.5:
                    log(f"{D}    [da.{name}{size}] {dt:.2f}s{N}")
        setattr(da, name, wrapper)
        undo.append((da, name, orig))

    for nm in ("xsend", "send_param", "send_devctrl", "status", "usbwrite", "usbread"):
        wrap(nm)
    return undo


def uninstrument(undo):
    for obj, name, orig in undo:
        try:
            setattr(obj, name, orig)
        except Exception:
            pass


# --------------------------------------------------------------------------
# search firmwares (dipakai `info` dan skill)
# --------------------------------------------------------------------------
def firmware_roots():
    """Lokasi pencarian set firmware, dinamis (SSD bisa berbeda mount)."""
    roots = [os.path.join(HOME_DIR, "fw")]
    env = os.environ.get("MTKCTL_FW_ROOTS", "")
    if env:
        roots += [p for p in env.split(os.pathsep) if p]
    roots += [
        "/media/mrksvt/backup1/mediatek-recovery-fw",
        f"/media/{os.environ.get('USER', 'mrksvt')}/backup1/mediatek-recovery-fw",
    ]
    # semua mount /media/* yang punya folder firmware
    for base in ("/media", "/mnt", "/run/media"):
        try:
            users = os.listdir(base)
        except OSError:
            continue
        for u in users:
            p = os.path.join(base, u)
            if not os.path.isdir(p):
                p = os.path.join(base, u)
            for sub in ("mediatek-recovery-fw", "oppo-f7"):
                cand = os.path.join(p, sub)
                if os.path.isdir(cand):
                    roots.append(cand)
            try:
                for sub in os.listdir(p):
                    cand = os.path.join(p, sub)
                    if os.path.isdir(cand) and "mediatek" in sub:
                        roots.append(cand)
            except OSError:
                pass
    seen, out = set(), []
    for r in roots:
        if r and r not in seen and os.path.isdir(r):
            seen.add(r)
            out.append(r)
    return out


def scan_firmware():
    found = []
    for root in firmware_roots():
        try:
            entries = sorted(os.listdir(root))
        except OSError:
            continue
        for name in entries:
            path = os.path.join(root, name)
            if not os.path.isdir(path):
                continue
            markers = [f for f in ("auth_sv5.auth", "preloader_oppo6771_17331.bin",
                                   "MT6771_Android_scatter.txt", "scatter.txt")
                       if os.path.isfile(os.path.join(path, f))]
            imgs = [f for f in os.listdir(path) if f.endswith((".img", ".bin"))]
            if markers or len(imgs) >= 3:
                size = 0
                for f in imgs:
                    try:
                        size += os.path.getsize(os.path.join(path, f))
                    except OSError:
                        pass
                found.append({"path": path, "markers": markers,
                              "images": len(imgs), "bytes": size})
    return found


# --------------------------------------------------------------------------
# preloader eMMC boot region
# --------------------------------------------------------------------------
PRE_OFF = 0x800
BOOT_REGION_DEFAULT = 0x80000          # OPPO F7 / MT6771
_SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def boot_region_size():
    """Ukuran boot region eMMC: env > profile.json > default.

    MTKCTL_BOOT_REGION  angka hex/desimal langsung
    MTKCTL_DEVICE       nama folder di devices/ atau path folder profil
    """
    env = os.environ.get("MTKCTL_BOOT_REGION", "").strip()
    if env:
        try:
            return int(env, 0)
        except ValueError:
            die(2, f"MTKCTL_BOOT_REGION bukan angka: {env}")
    dev = os.environ.get("MTKCTL_DEVICE", "").strip()
    if dev:
        pdir = dev if os.path.isdir(dev) else os.path.join(_SKILL_DIR, "devices", dev)
        pfile = os.path.join(pdir, "profile.json")
        try:
            with open(pfile) as fh:
                val = json.load(fh).get("boot_region")
            if val:
                return int(val, 0) if isinstance(val, str) else int(val)
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            die(2, f"{pfile} tidak valid: {exc}")
    return BOOT_REGION_DEFAULT


def boot_region_layout(data):
    """Validasi layout header boot region MTK."""
    errs = []
    want = boot_region_size()
    if len(data) != want:
        errs.append(f"ukuran {len(data):#x}, harus 0x{want:x}")
    if not data.startswith(b"EMMC_BOOT"):
        errs.append("tidak ada EMMC_BOOT di 0x0")
    if len(data) < 0x205 or data[0x200:0x205] != b"BRLYT":
        errs.append("tidak ada BRLYT di 0x200")
    if len(data) < 0x803 or data[0x800:0x803] != b"MMM":
        errs.append("tidak ada preloader MMM di 0x800")
    return errs


def merge_preloader(base, preloader_bytes):
    """Gabungkan preloader baru ke boot region, header + byte lain utuh."""
    img = bytearray(base)
    limit = len(img) - PRE_OFF
    if len(preloader_bytes) > limit:
        die(3, f"preloader {len(preloader_bytes)} byte > ruang boot region "
               f"{limit} byte; periksa boot_region profil (sekarang "
               f"0x{boot_region_size():x})")
    old_size = 0
    if base[0x800:0x803] == b"MMM":
        try:
            fld = base.find(b"_size", 0x800)
            if fld > 0 and fld + 0x10 < len(base):
                old_size = struct.unpack("<I", base[fld + 0x30:fld + 0x34])[0]
        except Exception:
            old_size = 0
    img[PRE_OFF:PRE_OFF + len(preloader_bytes)] = preloader_bytes
    if old_size > len(preloader_bytes):
        s = PRE_OFF + len(preloader_bytes)
        e = min(PRE_OFF + old_size, len(img))
        img[s:e] = b"\x00" * (e - s)
        log(f"  nol-kan 0x{s:x}..0x{e:x} ({e - s} byte sisa preloader lama)")
    img[PRE_OFF - 0x20:PRE_OFF] = base[PRE_OFF - 0x20:PRE_OFF]
    return bytes(img)


def profile_dir():
    """Folder devices/<nama> untuk MTKCTL_DEVICE aktif, atau None."""
    dev = resolve_device()
    if not dev:
        return None
    pdir = os.environ.get("MTKCTL_DEVICE", "").strip()
    if os.path.isdir(pdir):
        return pdir
    cand = os.path.join(_SKILL_DIR, "devices", dev)
    return cand if os.path.isdir(cand) else None


def verify_gpt_against_profile(parts):
    """Bandingkan GPT perangkat dengan devices/<dev>/partition-map.json.

    Tujuan: menolak sesi yang membaca GPT perangkat lain. Offset salah satu
    partisi kunci saja sudah cukup untuk membatalkan penulisan.
    """
    pdir = profile_dir()
    if not pdir:
        log(f"{Y}  MTKCTL_DEVICE tidak diset: GPT tidak diverifikasi{N}")
        return 0
    ref_path = os.path.join(pdir, "partition-map.json")
    try:
        with open(ref_path) as fh:
            ref = json.load(fh)
    except FileNotFoundError:
        log(f"{Y}  {ref_path} tidak ada: GPT tidak diverifikasi{N}")
        return 0
    bad, checked = [], 0
    for name, want in ref.items():
        got = parts.get(name)
        if not got:
            bad.append(f"{name}: tidak ada di GPT perangkat")
            continue
        checked += 1
        if got["offset"] != want["offset"]:
            bad.append(f"{name}: offset GPT 0x{got['offset']:x} != profil 0x{want['offset']:x}")
    if bad:
        banner("=== GPT perangkat BEDA dari profil ===")
        for b in bad[:20]:
            log(f"{R}  {b}{N}")
        if len(bad) > 20:
            log(f"{R}  ... {len(bad) - 20} perbedaan lain{N}")
        log(f"{R}  {len(bad)} ketidakcocokan, {checked} partisi cocok{N}")
        log(f"{Y}  Jangan flash. Periksa apakah profil perangkat benar.{N}")
        return 1
    log(f"{G}  GPT cocok dengan profil {os.path.basename(pdir)} ({checked} partisi){N}")
    return 0


# --------------------------------------------------------------------------
# subcommand: info
# --------------------------------------------------------------------------
def cmd_info(opts):
    banner("=== mode USB ===")
    devs = lsusb_devices()
    mtk = [d for d in devs if d["vid"] in MTK_VIDS]
    if not mtk:
        log(f"{Y}  tidak ada perangkat MediaTek/terkait di lsusb{N}")
    for d in mtk:
        log(f"  bus {d['bus']}  {d['id']}  {classify(d):<16} {d['desc'][:70]}")

    banner("=== jejak USB di dmesg ===")
    lines = dmesg_tail(opts.dmesg_lines)
    if not lines:
        log(f"{Y}  tidak ada baris USB di dmesg (dmesg_restrict?){N}")
    for ln in lines:
        log(f"{D}  {ln}{N}")

    brom = find_mode("BROM")
    banner("=== kesimpulan mode ===")
    if brom:
        log(f"{G}  BROM terdeteksi: {brom['id']} (siap sesi mtkclient){N}")
    else:
        log(f"{Y}  BROM 0e8d:0003 tidak ada.{N}")
        log(f"{D}  Masuk BROM: cabut USB -> tahan TP -> colok USB -> jalankan perintah dengan --gate{N}")

    banner("=== firmware lokal ===")
    fws = scan_firmware()
    if not fws:
        log(f"{Y}  tidak ada set firmware terdeteksi{N}")
    for f in fws:
        log(f"  {f['path']}")
        log(f"{D}    {f['images']} image, {f['bytes'] / 1e9:.2f} GB, "
            f"marker: {', '.join(f['markers']) or '-'}{N}")

    if not opts.connect:
        return 0
    if not brom:
        die(5, "tidak bisa connect: BROM tidak ada")

    banner("=== identitas perangkat (via BROM) ===")
    with Session(auth=opts.auth, preloader=opts.preloader, loader=opts.loader,
            ptype=opts.ptype, var1=opts.var1, stock=opts.stock,
                 noreconnect=getattr(opts, "noreconnect", None),
                 gate=opts.gate, prompt=opts.prompt, trace=opts.trace,
                 logchannel=getattr(opts, "logchannel", None),
                 uartloglevel=getattr(opts, "uartloglevel", None)) as s:
        cfg = s.mtk.config
        for k in ("soc", "is_brom", "cpu", "hwcode", "hwver", "swver", "otp"):
            v = getattr(cfg, k, None)
            if v is not None:
                log(f"  {k:<10} {v}")
        # GET_HW_SW_VER (0xFC) adalah perintah PRELOADER/BROM. Setelah DA2
        # mengambil alih USB, perintah itu tidak dijawab dan usbread menggantung
        # sampai watchdog memutus perangkat (~28 s) -- persis yang terjadi di
        # run e12pl-vivo-234609: DA2 + ekstensi sukses, lalu mati di sini.
        # Dalam mode DA, hwcode/hwver/swver sudah diisi DA, jadi tidak ada yang
        # hilang dengan melewatinya.
        da_mode = bool(getattr(s.mtk, "daloader", None) is not None
                       and getattr(s.mtk.daloader, "da", None) is not None
                       and opts.loader)
        if da_mode or os.environ.get("MTKCTL_SKIP_HWSW"):
            log(f"{D}  hw/sw      dilewati (mode DA: 0xFC hanya dijawab preloader/BROM){N}")
        else:
            try:
                hw = s.mtk.preloader.get_hw_sw_ver()
                log(f"  hw/sw      {hw}")
            except Exception as exc:
                log(f"{D}  hw/sw: {exc}{N}")
        parts = s.partitions()
        if parts:
            banner(f"=== GPT perangkat: {len(parts)} partisi ===")
            total = sum(p["size"] for p in parts.values() if p["size"])
            log(f"  total {total / 1e9:.2f} GB")
            out = os.path.join(STATE, "gpt.json")
            os.makedirs(STATE, exist_ok=True)
            with open(out, "w") as fh:
                json.dump(parts, fh, indent=2, sort_keys=True)
            log(f"{G}  disimpan: {out}{N}")
            verify_gpt_against_profile(parts)
            for name in sorted(parts):
                p = parts[name]
                log(f"  {name:<18} off=0x{p['offset']:010x} size=0x{p['size']:010x}")
    return 0


# --------------------------------------------------------------------------
# subcommand: dump
# --------------------------------------------------------------------------
def cmd_dump(opts):
    outdir = opts.out or os.path.join(STATE, "dumps", time.strftime("%Y%m%d-%H%M%S"))

    with Session(auth=opts.auth, preloader=opts.preloader, loader=opts.loader,
            ptype=opts.ptype, var1=opts.var1, stock=opts.stock,
                 noreconnect=getattr(opts, "noreconnect", None),
                 gate=opts.gate, prompt=opts.prompt, trace=opts.trace,
                 logchannel=getattr(opts, "logchannel", None),
                 uartloglevel=getattr(opts, "uartloglevel", None)) as s:
        # folder dibuat setelah sesi berhasil, supaya tidak meninggalkan
        # direktori kosong ketika perangkat tidak terdeteksi
        os.makedirs(outdir, exist_ok=True)
        banner(f"=== dump -> {outdir} ===")
        parts = s.partitions()
        if parts:
            with open(os.path.join(outdir, "gpt.json"), "w") as fh:
                json.dump(parts, fh, indent=2, sort_keys=True)
            log(f"{G}  gpt.json: {len(parts)} partisi{N}")

        want = opts.partition.split(",") if opts.partition else []
        if not want and parts:
            want = [p for p in ("expdb", "boot_para", "para", "seccfg")
                    if p in parts]
        for name in [w.strip() for w in want if w.strip()]:
            p = parts.get(name) if parts else None
            if not p:
                log(f"{Y}  {name}: tidak ada di GPT, dilewati{N}")
                continue
            dst = os.path.join(outdir, f"{name}.bin")
            log(f"{C}  {name}  0x{p['offset']:x} .. 0x{p['offset'] + p['size']:x}{N}")
            if s.read(p["offset"], p["size"], dst):
                log(f"{G}    {os.path.getsize(dst) / 1e6:.1f} MB -> {dst}{N}")
            else:
                log(f"{R}    gagal baca {name}{N}")

        if opts.boot_regions:
            br = boot_region_size()
            for pt in ("boot1", "boot2"):
                dst = os.path.join(outdir, f"preloader-{pt}.bin")
                log(f"{C}  {pt} (eMMC boot region 0x0..0x{br:x}){N}")
                if s.read(0x0, br, dst, parttype=pt, secs=300):
                    data = open(dst, "rb").read()
                    errs = boot_region_layout(data)
                    if errs:
                        log(f"{Y}    layout: {'; '.join(errs)}{N}")
                    else:
                        log(f"{G}    EMMC_BOOT + BRLYT + MMM valid -> {dst}{N}")
                else:
                    log(f"{R}    gagal baca {pt}{N}")
        s.shutdown()

    with open(os.path.join(outdir, "MANIFEST.txt"), "w") as fh:
        for name in sorted(os.listdir(outdir)):
            fp = os.path.join(outdir, name)
            if os.path.isfile(fp):
                fh.write(f"{os.path.getsize(fp):>14}  {name}\n")
    log(f"\n{G}  dump selesai: {outdir}{N}")
    return 0


# --------------------------------------------------------------------------
# subcommand: flash
# --------------------------------------------------------------------------
def load_gpt(path):
    if not os.path.isfile(path):
        die(3, f"gpt.json tidak ada: {path} (jalankan `info --connect` dulu)")
    with open(path) as fh:
        return json.load(fh)


def resolve_targets(parts, specs):
    """spec: 'name' atau 'name=path'. Offset selalu dari GPT perangkat."""
    out = []
    for spec in specs:
        if "=" in spec:
            name, path = spec.split("=", 1)
        else:
            name, path = spec, None
        name = name.strip()
        if name in BOOT_PARTTYPES:
            die(2, f"{name} bukan partisi GPT; pakai `preloader` untuk boot region")
        if name in PROTECTED and not ALLOW_PROTECTED:
            die(2, f"{name} partisi identitas/keamanan; dilarang tanpa izin eksplisit")
        p = parts.get(name)
        if not p:
            die(2, f"{name} tidak ada di GPT perangkat")
        if p["offset"] is None:
            die(2, f"{name} tidak punya offset valid di GPT")
        out.append((name, p["offset"], p["size"], path))
    return out


def cmd_flash(opts):
    # --dry-run tidak menulis apa pun, jadi boleh tanpa izin.
    if not ALLOW_FLASH and not opts.dry_run:
        die(2, "penulisan diblokir: butuh konfirmasi user (lihat SKILL.md)")
    parts = load_gpt(opts.gpt)
    if not getattr(opts, "skip_profile_check", False):
        if verify_gpt_against_profile(parts):
            die(3, "GPT tidak cocok dengan profil perangkat; tulis dibatalkan")
    plan = resolve_targets(parts, opts.partition)
    work = opts.work or os.path.join(STAGING, "raw")
    os.makedirs(work, exist_ok=True)

    banner("=== rencana tulis ===")
    prepared = []
    for name, off, size, path in plan:
        if path is None:
            path = os.path.join(opts.fw, f"{name}.img")
        elif not os.path.isabs(path) and not os.path.isfile(path):
            # 'name=file.img' relatif terhadap folder firmware
            cand = os.path.join(opts.fw, path)
            if os.path.isfile(cand):
                path = cand
        if not os.path.isfile(path):
            die(3, f"{name}: image tidak ada {path}")
        raw, made = ensure_raw(path, work)
        n = os.path.getsize(raw)
        if n > size:
            die(3, f"{name}: image {n} > partisi {size}")
        log(f"  {name:<14} off=0x{off:010x} len=0x{size:010x} "
            f"img={n:>12} {'(raw baru)' if made else ''}")
        prepared.append((name, off, size, raw))

    if opts.dry_run:
        log(f"\n{D}dry-run: tidak ada yang ditulis{N}")
        return 0

    with Session(auth=opts.auth, preloader=opts.preloader, loader=opts.loader,
            ptype=opts.ptype, var1=opts.var1, stock=opts.stock,
                 noreconnect=getattr(opts, "noreconnect", None),
                 gate=opts.gate, prompt=opts.prompt, trace=opts.trace,
                 logchannel=getattr(opts, "logchannel", None),
                 uartloglevel=getattr(opts, "uartloglevel", None)) as s:
        if not opts.no_probe:
            probe = os.path.join(work, "probe.bin")
            probe_len = 0x10000
            ok = False
            for name, off, size, _ in prepared:
                if off + probe_len > off + size:
                    continue
                if s.read(off, probe_len, probe, secs=120):
                    log(f"{G}  probe {name} @0x{off:x}: {os.path.getsize(probe)} byte{N}")
                    ok = True
                    break
                log(f"{Y}  probe {name}: gagal{N}")
            if not ok:
                die(5, "DA tidak bisa membaca satu pun alamat uji; eMMC tidak merespons")

        failed = []
        t0 = time.time()
        for name, off, size, raw in prepared:
            n = os.path.getsize(raw)
            log(f"{C}  tulis {name} ({n / 1e6:.1f} MB) @0x{off:x} ...{N}")
            tb = time.time()
            if not s.write(off, n, raw):
                log(f"{R}    GAGAL {name}{N}")
                failed.append(name)
                break
            dt = time.time() - tb
            log(f"{G}    ok {dt / 60:.1f} menit ({n / 1e6 / max(dt, 1):.2f} MB/s){N}")
            if opts.verify:
                chk = os.path.join(work, f"{name}-readback.bin")
                if s.read(off, n, chk):
                    a = open(raw, "rb").read()
                    b = open(chk, "rb").read()
                    if a == b:
                        log(f"{G}    baca balik identik{N}")
                    else:
                        d = sum(1 for x, y in zip(a, b) if x != y)
                        log(f"{R}    baca balik beda {d} byte{N}")
                        failed.append(name)
                        break
                else:
                    log(f"{Y}    baca balik gagal{N}")

        log("")
        banner("=== ringkasan ===")
        log(f"  waktu total {(time.time() - t0) / 60:.1f} menit")
        if failed:
            log(f"{R}  gagal: {', '.join(failed)}{N}")
        else:
            log(f"{G}  {len(prepared)} partisi tertulis{N}")
        if not opts.no_reboot:
            banner("=== reboot ===")
            s.shutdown()
        return 1 if failed else 0


# --------------------------------------------------------------------------
# subcommand: verify
# --------------------------------------------------------------------------
def cmd_verify(opts):
    parts = load_gpt(opts.gpt)
    if verify_gpt_against_profile(parts):
        die(3, "GPT tidak cocok dengan profil perangkat; verifikasi dibatalkan")
    work = opts.work or os.path.join(STAGING, "raw")
    os.makedirs(work, exist_ok=True)
    items = []
    for name in [x.strip() for x in opts.partition.split(",") if x.strip()]:
        p = parts.get(name)
        if not p:
            die(2, f"{name} tidak ada di GPT")
        if opts.image:
            src = opts.image
        elif opts.fw:
            src = os.path.join(opts.fw, f"{name}.img")
        else:
            die(2, f"{name}: butuh --fw <dir> atau --image <file> sebagai pembanding")
        if not os.path.isfile(src):
            die(3, f"{name}: pembanding tidak ada {src}")
        raw, _ = ensure_raw(src, work)
        items.append((name, p["offset"], raw))

    bad = []
    with Session(auth=opts.auth, preloader=opts.preloader, loader=opts.loader,
            ptype=opts.ptype, var1=opts.var1, stock=opts.stock,
                 noreconnect=getattr(opts, "noreconnect", None),
                 gate=opts.gate, prompt=opts.prompt, trace=opts.trace,
                 logchannel=getattr(opts, "logchannel", None),
                 uartloglevel=getattr(opts, "uartloglevel", None)) as s:
        for name, off, raw in items:
            n = os.path.getsize(raw)
            dst = os.path.join(work, f"{name}-readback.bin")
            log(f"{C}  {name} @0x{off:x} ({n / 1e6:.2f} MB){N}")
            if not s.read(off, n, dst):
                log(f"{R}    gagal baca{N}")
                bad.append(name)
                continue
            a = open(raw, "rb").read()
            b = open(dst, "rb").read()
            if a == b:
                log(f"{G}    IDENTIK{N}")
            else:
                d = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
                log(f"{R}    BEDA {len(d)} byte, pertama 0x{d[0]:x}{N}")
                bad.append(name)
        s.shutdown()
    return 1 if bad else 0


# --------------------------------------------------------------------------
# subcommand: preloader
# --------------------------------------------------------------------------
def preloader_dir(opts):
    d = opts.dir or os.path.join(STATE, "preloader")
    os.makedirs(d, exist_ok=True)
    return d


def cmd_preloader(opts):
    d = preloader_dir(opts)
    action = opts.action

    if action == "dump":
        banner(f"=== dump preloader boot1/boot2 -> {d} ===")
        br = boot_region_size()
        with Session(auth=opts.auth, preloader=opts.preloader, loader=opts.loader,
            ptype=opts.ptype, var1=opts.var1, stock=opts.stock,
                     noreconnect=getattr(opts, "noreconnect", None),
                     gate=opts.gate, prompt=opts.prompt, trace=opts.trace,
                 logchannel=getattr(opts, "logchannel", None),
                 uartloglevel=getattr(opts, "uartloglevel", None)) as s:
            for pt in ("boot1", "boot2"):
                dst = os.path.join(d, f"preloader-{pt}.bin")
                log(f"{C}  {pt}{N}")
                if not s.read(0x0, br, dst, parttype=pt, secs=300):
                    log(f"{R}    gagal{N}")
                    continue
                errs = boot_region_layout(open(dst, "rb").read())
                log(f"{G}    {os.path.getsize(dst)} byte{N}"
                    if not errs else f"{Y}    layout: {'; '.join(errs)}{N}")
            s.shutdown()
        log(f"{Y}  Simpan folder ini di luar /tmp: {d}{N}")
        return 0

    if action == "write":
        if not ALLOW_PRELOADER:
            die(2, "tulis preloader diblokir: butuh izin eksplisit (lihat SKILL.md)")
        if not opts.preloader_file:
            die(2, "--preloader-file wajib untuk write")
        raw = open(opts.preloader_file, "rb").read()
        if raw[:3] != b"MMM":
            die(3, f"{opts.preloader_file} bukan preloader MTK (magic bukan MMM)")
        banner("=== TULIS preloader ke boot1 + boot2 ===")
        br = boot_region_size()
        log(f"  boot region 0x{br:x}, preloader: {opts.preloader_file} ({len(raw)} byte)")
        log(f"  header 0x0..0x{PRE_OFF:x} dipertahankan dari cadangan")
        with Session(auth=opts.auth, preloader=opts.preloader, loader=opts.loader,
            ptype=opts.ptype, var1=opts.var1, stock=opts.stock,
                     noreconnect=getattr(opts, "noreconnect", None),
                     gate=opts.gate, prompt=opts.prompt, trace=opts.trace,
                 logchannel=getattr(opts, "logchannel", None),
                 uartloglevel=getattr(opts, "uartloglevel", None)) as s:
            for pt in ("boot1", "boot2"):
                bak = os.path.join(d, f"preloader-{pt}.bin")
                if not os.path.isfile(bak):
                    die(3, f"cadangan {bak} tidak ada; jalankan dump dulu")
                base = open(bak, "rb").read()
                errs = boot_region_layout(base)
                if errs:
                    die(3, f"cadangan {pt} tidak valid: {'; '.join(errs)}")
                img = merge_preloader(base, raw)
                tmp = os.path.join(d, f"preloader-write-{pt}.bin")
                with open(tmp, "wb") as fh:
                    fh.write(img)
                log(f"{C}  tulis {pt} ...{N}")
                if not s.write(0x0, br, tmp, parttype=pt, secs=900):
                    die(6, f"gagal tulis {pt}")
                back = os.path.join(d, f"preloader-back-{pt}.bin")
                if not s.read(0x0, br, back, parttype=pt, secs=300):
                    die(6, f"gagal baca balik {pt}")
                if open(back, "rb").read()[:len(img)] == img:
                    log(f"{G}    baca balik identik{N}")
                else:
                    die(6, f"baca balik {pt} beda")
            s.shutdown()
        log(f"{G}  preloader tertulis di boot1 + boot2{N}")
        return 0

    if action == "restore":
        if not ALLOW_PRELOADER:
            die(2, "restore preloader diblokir: butuh izin eksplisit")
        banner("=== pulihkan preloader dari cadangan ===")
        br = boot_region_size()
        with Session(auth=opts.auth, preloader=opts.preloader, loader=opts.loader,
            ptype=opts.ptype, var1=opts.var1, stock=opts.stock,
                     noreconnect=getattr(opts, "noreconnect", None),
                     gate=opts.gate, prompt=opts.prompt, trace=opts.trace,
                 logchannel=getattr(opts, "logchannel", None),
                 uartloglevel=getattr(opts, "uartloglevel", None)) as s:
            for pt in ("boot1", "boot2"):
                src = os.path.join(d, f"preloader-{pt}.bin")
                if not os.path.isfile(src):
                    die(3, f"cadangan {src} tidak ada")
                data = open(src, "rb").read()
                errs = boot_region_layout(data)
                if errs:
                    die(3, f"cadangan {pt} tidak valid: {'; '.join(errs)}")
                log(f"{C}  tulis {pt} dari cadangan{N}")
                if not s.write(0x0, br, src, parttype=pt, secs=900):
                    die(6, f"gagal pulihkan {pt}")
            s.shutdown()
        log(f"{G}  dipulihkan{N}")
        return 0

    die(2, f"action tidak dikenal: {action}")


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def add_common(ap):
    ap.add_argument("--gate", action="store_true",
                    help="jeda setelah payload BROM untuk lepas pinset TP")
    ap.add_argument("--no-prompt", dest="prompt", action="store_false",
                    help="gate tanpa menunggu ENTER (unattended)")
    ap.add_argument("--trace", action="store_true", help="log paket USB/DA")
    ap.add_argument("--auth", default=None, help="auth_sv5.auth device")
    ap.add_argument("--preloader", default=None,
                    help="preloader device (untuk DA config)")
    ap.add_argument("--loader", default=None,
                    help="DA file pengganti bawaan (mis. MTK_AllInOne_DA vivo)")
    ap.add_argument("--ptype", default=None,
                    help="brom exploit: kamakiri|kamakiri2|amonet|hashimoto|carbonara")
    ap.add_argument("--var1", default=None, help="override var1 BROM (mis. 0x25)")
    ap.add_argument("--logchannel", default=None,
                    choices=["UART", "USB", "BOTH"],
                    help="kanal log DA (default UART; USB agar log DA terlihat di host)")
    ap.add_argument("--uartloglevel", type=int, default=None,
                    help="level log DA 0..5 (default 2)")
    ap.add_argument("--stock", dest="stock", action="store_true", default=None,
                    help="pakai stock DA (tanpa patch)")
    ap.add_argument("--noreconnect", dest="noreconnect", action="store_true",
                    default=None,
                    help="jangan reconnect USB antar-stage (kadang memperbaiki stage 2)")
    ap.set_defaults(prompt=True)


def cmd_ramdump(opts):
    """Dump preloader (dan sekitarnya) dari RAM lewat BROM, tanpa DA.

    Alasan: DA2 selalu gagal, jadi satu-satunya sumber data nyata dari
    perangkat adalah memori yang bisa dibaca BROM setelah exploit kamakiri.
    BROM memuat preloader di 0x200000; isinya bisa dibandingkan dengan
    preloader firmware untuk melihat build apa yang sebenarnya ada di HP.
    Read-only: tidak menulis apa pun ke perangkat.
    """
    outdir = opts.out or os.path.join(STATE, "ramdump")
    os.makedirs(outdir, exist_ok=True)
    base = int(opts.addr, 0)
    total = int(opts.length, 0)

    MtkConfig, Mtk, DaHandler, ArgHandler = mtk_imports()
    os.makedirs(STATE, exist_ok=True)
    args = build_args(preloader=opts.preloader, loader=opts.loader,
                      ptype=opts.ptype, var1=opts.var1, stock=opts.stock,
                      directory=STATE)
    config = MtkConfig(loglevel=logging.INFO, gui=None, guiprogress=None)
    ArgHandler(args, config)
    config.cert = None
    if opts.preloader and os.path.isfile(opts.preloader):
        config.preloader_filename = opts.preloader
        config.preloader = open(opts.preloader, "rb").read()
    config.write_preloader_to_file = False

    banner("=== ramdump: baca RAM lewat BROM (tanpa DA) ===")
    mtk = Mtk(config=config, loglevel=logging.INFO, serialportname=None)
    if not mtk.preloader.init():
        die(5, "handshake BROM gagal (cabut USB, tahan POWER 20s, ulangi)")
    if not getattr(config, "is_brom", False):
        die(5, "perangkat tidak di BROM")
    log(f"{G}  BROM tersambung, hwcode=0x{getattr(config, 'hwcode', 0):x}{N}")

    log(f"{C}  kirim payload exploit (kamakiri)...{N}")
    mtk = mtk.bypass_security()
    if mtk is None or not getattr(mtk.daloader, "patch", False):
        die(5, "exploit gagal; RAM tidak bisa dibaca")
    log(f"{G}  exploit OK, BROM bisa baca/tulis memori{N}")

    def read_block(addr, length):
        out = bytearray()
        pos = 0
        chunk = 0x1000  # 4096 byte per perintah, aman untuk USB BROM
        while pos < length:
            n = min(chunk, length - pos)
            dwords = max(1, n // 4)
            vals = mtk.preloader.read32(addr + pos, dwords)
            out.extend(b"".join(struct.pack("<I", v & 0xFFFFFFFF) for v in vals))
            pos += dwords * 4
        return bytes(out)

    if opts.probe:
        # Bukti dulu: payload kamakiri ditulis ke 0x100a00. Kalau read32
        # mengembalikan isi yang sama, jalur baca memori benar-benar bekerja
        # dan hasil "AAAA/5555" di alamat lain berarti memorinya kosong,
        # bukan pembacaan yang rusak.
        pay = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "..", "..", "..", "..", "..", ".local", "share",
                           "mediatek-recovery", "bin", "mtkclient", "mtkclient",
                           "payloads", "mt6765_payload.bin")
        if not os.path.isfile(pay) and os.environ.get("MTKCLIENT_DIR"):
            pay = os.path.join(os.environ["MTKCLIENT_DIR"], "mtkclient",
                               "payloads", "mt6765_payload.bin")
        try:
            ref = open(os.path.normpath(pay), "rb").read()
        except OSError:
            ref = b""
        log(f"\n{C}  === verifikasi read32 ==={N}")
        try:
            back = read_block(0x100a00, len(ref) if ref else 0x40)
        except Exception as exc:
            back = b""
            log(f"{R}  baca 0x100a00 gagal: {exc}{N}")
        if ref and back == ref:
            log(f"{G}  read32 TERVERIFIKASI: 0x100a00 == mt6765_payload.bin ({len(ref)} byte){N}")
        elif ref:
            diff = sum(1 for a, b in zip(ref, back) if a != b)
            log(f"{Y}  read32 0x100a00 beda {diff} byte dari payload; "
                f"head={back[:16].hex(' ')}{N}")
        else:
            log(f"{Y}  payload referensi tidak ada; head={back[:16].hex(' ')}{N}")

        regions = [
            (0x00100000, 0x40000, "SRAM/BROM"),
            (0x00200000, 0x40000, "area preloader/DA"),
            (0x00240000, 0x40000, "lanjutan area preloader"),
            (0x10000000, 0x10000, "peripheral"),
        ]
        probe_dir = os.path.join(outdir, "probe")
        os.makedirs(probe_dir, exist_ok=True)
        log(f"\n{C}  === probe peta memori ==={N}")
        for addr, length, why in regions:
            try:
                blk = read_block(addr, length)
            except Exception as exc:
                log(f"{Y}  0x{addr:08x} {why}: gagal ({exc}){N}")
                continue
            nz = sum(1 for x in blk if x)
            from collections import Counter
            top = Counter(blk[i:i + 4] for i in range(0, len(blk) - 3, 4)).most_common(1)[0]
            mmm = blk.find(b"MMM")
            binfo = blk.find(b"MTK_BLOADER_INFO")
            log(f"  0x{addr:08x} {why}: nonzero {nz}/{len(blk)} "
                f"top={top[0].hex()}x{top[1]} MMM={'0x%x' % (addr + mmm) if mmm >= 0 else '-'} "
                f"BLOADER={'0x%x' % (addr + binfo) if binfo >= 0 else '-'}")
            path = os.path.join(probe_dir, f"0x{addr:08x}.bin")
            with open(path, "wb") as fh:
                fh.write(blk)
            try:
                again = read_block(addr, 0x40)
                if again != blk[:0x40]:
                    log(f"{Y}    ! baca ulang 64 byte BEDA -> read32 tidak stabil{N}")
            except Exception:
                pass
        log(f"\n  hasil probe: {probe_dir}")
        if not opts.keep_going:
            log(f"{G}  selesai (probe){N}")
            return 0

    dst = os.path.join(outdir, f"ram-0x{base:x}-0x{total:x}.bin")
    log(f"{C}  baca 0x{base:x} .. 0x{base + total:x} ({total / 1024:.0f} KiB){N}")
    try:
        data = read_block(base, total)
    except Exception as exc:
        die(6, f"baca RAM gagal: {exc}")
    with open(dst, "wb") as fh:
        fh.write(data)
    log(f"{G}  {len(data)} byte -> {dst}{N}")

    # ringkasan isi
    mmm = data.find(b"MMM\x01\x38\x00\x00\x00")
    log(f"  header MMM  @ {'0x%x' % (base + mmm) if mmm >= 0 else 'tidak ada'}")
    idx = data.find(b"MTK_BLOADER_INFO")
    if idx >= 0:
        name = data[idx + 0x1B:idx + 0x1B + 0x30].split(b"\x00")[0].decode("utf-8", "ignore")
        log(f"  BLOADER nama: {name}")
    else:
        log(f"{Y}  MTK_BLOADER_INFO tidak ditemukan -> RAM tidak berisi preloader{N}")

    # kalau ada header, potong sesuai panjang preloader (bounded)
    if mmm >= 0 and len(data) >= mmm + 0x24:
        mlen = struct.unpack("<I", data[mmm + 0x20:mmm + 0x24])[0]
        log(f"  panjang preloader di header: 0x{mlen:x} ({mlen / 1024:.1f} KiB)")
        if 0x1000 <= mlen <= total - mmm:
            cut = os.path.join(outdir, "preloader-device.bin")
            with open(cut, "wb") as fh:
                fh.write(data[mmm:mmm + mlen])
            log(f"{G}  preloader perangkat -> {cut}{N}")
            for i in range(0, min(mlen, 0x40), 16):
                log(f"    {mmm + i:06x}  {data[mmm + i:mmm + i + 16].hex(' ')}")
            log(f"{Y}  Bandingkan dengan preloader firmware:{N}")
            log(f"    cmp -l {cut} <preloader_firmware.raw> | head")
        else:
            log(f"{Y}  panjang header tidak masuk akal; dump mentah disimpan{N}")

    log(f"\n{G}  ramdump selesai: {outdir}{N}")
    return 0


def main():
    ap = argparse.ArgumentParser(description="MediaTek BROM recovery toolkit")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("info", help="deteksi mode USB, port, dan identitas perangkat")
    add_common(p)
    p.add_argument("--connect", action="store_true", help="masuk BROM dan baca identitas")
    p.add_argument("--dmesg-lines", type=int, default=25)
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("dump", help="dump partisi/GPT/preloader (read-only)")
    add_common(p)
    p.add_argument("--out", default=None)
    p.add_argument("--partition", default=None, help="nama partisi, pisah koma")
    p.add_argument("--boot-regions", action="store_true",
                   help="ikut dump eMMC boot1/boot2")
    p.set_defaults(func=cmd_dump)

    p = sub.add_parser("flash", help="tulis image ke partisi via offset GPT")
    add_common(p)
    p.add_argument("--gpt", default=os.path.join(STATE, "gpt.json"))
    p.add_argument("--fw", required=True, help="folder firmware")
    p.add_argument("--partition", nargs="+", required=True,
                   help="'name' atau 'name=/path/image.img'")
    p.add_argument("--work", default=None, help="folder raw sementara")
    p.add_argument("--verify", action="store_true", help="baca balik setelah tulis")
    p.add_argument("--no-probe", action="store_true")
    p.add_argument("--no-reboot", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--allow-flash", action="store_true",
                   help="konfirmasi user sudah diberikan")
    p.add_argument("--skip-profile-check", action="store_true",
                   help="lewati verifikasi GPT vs devices/<dev>/partition-map.json")
    p.set_defaults(func=cmd_flash)

    p = sub.add_parser("verify", help="baca balik dan bandingkan")
    add_common(p)
    p.add_argument("--gpt", default=os.path.join(STATE, "gpt.json"))
    p.add_argument("--fw", default=None)
    p.add_argument("--image", default=None, help="satu image pembanding")
    p.add_argument("--partition", required=True, help="nama partisi, pisah koma")
    p.add_argument("--work", default=None)
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("preloader", help="dump/write/restore preloader eMMC")
    add_common(p)
    p.add_argument("action", choices=["dump", "write", "restore"])
    p.add_argument("--dir", default=None)
    p.add_argument("--preloader-file", default=None)
    p.add_argument("--allow-preloader", action="store_true")
    p.set_defaults(func=cmd_preloader)

    p = sub.add_parser("ramdump", help="baca RAM/preloader dari BROM (tanpa DA, read-only)")
    add_common(p)
    p.add_argument("--out", default=None)
    p.add_argument("--addr", default="0x200000", help="alamat awal (default 0x200000)")
    p.add_argument("--length", default="0x40000", help="jumlah byte (default 0x40000)")
    p.add_argument("--probe", action="store_true",
                   help="verifikasi read32 + pindai peta memori, lalu berhenti")
    p.add_argument("--keep-going", action="store_true",
                   help="dengan --probe: lanjut dump setelah probe")
    p.set_defaults(func=cmd_ramdump)

    opts = ap.parse_args()
    global ALLOW_FLASH, ALLOW_PRELOADER, ALLOW_PROTECTED
    ALLOW_FLASH = bool(getattr(opts, "allow_flash", False))
    ALLOW_PRELOADER = bool(getattr(opts, "allow_preloader", False))
    ALLOW_PROTECTED = bool(getattr(opts, "allow_protected", False))
    os.makedirs(LOGDIR, exist_ok=True)
    os.makedirs(STATE, exist_ok=True)
    return opts.func(opts)


if __name__ == "__main__":
    sys.exit(main())
