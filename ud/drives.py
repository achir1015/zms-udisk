"""行動碟偵測：列出磁碟機、判斷是不是 USB 行動碟、容量、序號、安全退出；虛擬行動碟（練習用）。

* Windows：GetLogicalDrives＋GetDriveTypeW＋GetVolumeInformationW＋IOCTL_STORAGE_QUERY_PROPERTY（BusType＝USB）
* 虛擬行動碟：資料夾 data/virtual/<代號>，代號像 "VUSB1"，畫面上顯示成「虛擬行動碟」，所有功能（瀏覽、搜尋、掃毒、
  改名、壓縮、保險箱、格式化）都可以用，格式化只會清空這個資料夾，不會碰到真的磁碟。
* 監看執行緒每 2 秒比對一次，插入／拔出時寫事件給畫面，並交給 protect 模組做自動掃描與防駭檢查。
"""
import json
import os
import shutil
import string
import subprocess
import threading
import time

from .settings import data_dir

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
VIRTUAL_PREFIX = "VUSB"


def virtual_root():
    d = os.path.normpath(os.path.join(data_dir(), "virtual"))
    os.makedirs(d, exist_ok=True)
    return d


def _vmeta(path):
    try:
        with open(os.path.join(path, ".zms-virtual.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _dir_size(p):
    n = 0
    for dp, dn, fn in os.walk(p):
        for f in fn:
            try:
                n += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    return n


def virtual_drives():
    out = []
    root = virtual_root()
    for n in sorted(os.listdir(root)):
        p = os.path.join(root, n)
        if not (os.path.isdir(p) and n.startswith(VIRTUAL_PREFIX)):
            continue
        m = _vmeta(p)
        if m.get("ejected"):
            continue
        cap = int(m.get("capacity") or 8 * 1024 ** 3)
        used = _dir_size(p)
        out.append(dict(id=n, letter=n, root=p + os.sep, label=m.get("label") or "虛擬行動碟", fs=m.get("fs") or "exFAT",
                        total=cap, free=max(0, cap - used), serial=m.get("serial") or "VIRT-" + n[-1], removable=True,
                        usb=True, virtual=True, bus="虛擬", system=False, model=m.get("model") or "資料助秘虛擬行動碟"))
    return out


def make_virtual(n, label, capacity_gb=8, fs="exFAT", model=""):
    p = os.path.join(virtual_root(), "%s%d" % (VIRTUAL_PREFIX, n))
    os.makedirs(p, exist_ok=True)
    meta = dict(label=label, capacity=int(capacity_gb * 1024 ** 3), fs=fs, serial="VIRT-%04X" % (0x1A2B + n * 0x111),
                model=model or "資料助秘虛擬行動碟 %d" % n)
    _write_meta(p, meta)
    return p


def _write_meta(p, meta):
    fp = os.path.join(p, ".zms-virtual.json")
    if os.path.exists(fp):
        from . import protect
        protect._set_attrs(fp, 0x80)                            # 隱藏檔不能用 "w" 覆寫
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)
    _hide(fp)


def set_virtual(drive_id, **kw):
    p = os.path.join(virtual_root(), os.path.basename(drive_id))
    m = _vmeta(p)
    m.update(kw)
    _write_meta(p, m)


def _hide(path):
    try:
        from . import protect
        protect._set_attrs(path, 0x2)
    except Exception:
        pass


# ------------------------------------------------------------------ Windows 真的磁碟機
def _win_bus(letter):
    """IOCTL_STORAGE_QUERY_PROPERTY → STORAGE_DEVICE_DESCRIPTOR：回傳 (BusType, 型號)。"""
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.CreateFileW.restype = wintypes.HANDLE
    h = k.CreateFileW("\\\\.\\%s:" % letter, 0, 3, None, 3, 0, None)
    if h in (None, wintypes.HANDLE(-1).value):
        return 0, ""
    try:
        q = (ctypes.c_ubyte * 12)()                 # PropertyId=0 StorageDeviceProperty, QueryType=0
        buf = (ctypes.c_ubyte * 1024)()
        n = wintypes.DWORD()
        ok = k.DeviceIoControl(h, 0x002D1400, q, 12, buf, 1024, ctypes.byref(n), None)
        if not ok:
            return 0, ""
        raw = bytes(buf[:n.value])
        bus = int.from_bytes(raw[28:32], "little")

        def s(off):
            off = int.from_bytes(raw[off:off + 4], "little")
            if not off or off >= len(raw):
                return ""
            return raw[off:raw.index(b"\0", off)].decode("ascii", "ignore").strip()
        model = " ".join(x for x in (s(12), s(16)) if x)
        return bus, model
    finally:
        k.CloseHandle(h)


BUS_NAMES = {7: "USB", 12: "SD 卡", 17: "NVMe", 11: "SATA", 3: "ATA", 9: "iSCSI", 13: "MMC", 14: "虛擬", 15: "虛擬"}


def real_drives():
    if os.name != "nt":
        return _mac_drives()
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    mask = k.GetLogicalDrives()
    sysdrive = (os.environ.get("SystemDrive") or "C:")[0].upper()
    out = []
    old = k.SetErrorMode(1)                       # 沒插卡的讀卡機不要跳「沒有磁片」視窗
    try:
        for i, L in enumerate(string.ascii_uppercase):
            if not mask >> i & 1:
                continue
            root = L + ":\\"
            t = k.GetDriveTypeW(root)
            if t not in (2, 3):                   # 2 可移除、3 固定（USB 外接硬碟也是 3）
                continue
            label = ctypes.create_unicode_buffer(261)
            fsn = ctypes.create_unicode_buffer(261)
            serial = wintypes.DWORD()
            if not k.GetVolumeInformationW(root, label, 261, ctypes.byref(serial), None, None, fsn, 261):
                if t == 2:
                    out.append(dict(id=L, letter=L, root=root, label="", fs="", total=0, free=0, serial="", removable=True,
                                    usb=True, virtual=False, empty=True, bus="", system=False, model=""))
                continue
            free, total = ctypes.c_ulonglong(), ctypes.c_ulonglong()
            k.GetDiskFreeSpaceExW(root, None, ctypes.byref(total), ctypes.byref(free))
            bus, model = _win_bus(L)
            usb = bus in (7, 12, 13) or t == 2
            out.append(dict(id=L, letter=L, root=root, label=label.value, fs=fsn.value, total=total.value, free=free.value,
                            serial="%04X-%04X" % (serial.value >> 16, serial.value & 0xFFFF), removable=t == 2, usb=usb,
                            virtual=False, bus=BUS_NAMES.get(bus, ""), system=L == sysdrive, model=model))
    finally:
        k.SetErrorMode(old)
    return out


_MAC_INFO = {}      # 掛載點 → (裝置代號, diskutil 資訊)；diskutil 每次要 0.2 秒，插拔時才重新查


def _mac_info(p):
    import plistlib
    try:
        dev = os.stat(p).st_dev
    except OSError:
        return {}
    c = _MAC_INFO.get(p)
    if c and c[0] == dev:
        return c[1]
    try:
        r = subprocess.run(["diskutil", "info", "-plist", p], capture_output=True, timeout=15)
        info = plistlib.loads(r.stdout) if r.returncode == 0 else {}
    except Exception:
        info = {}
    _MAC_INFO[p] = (dev, info)
    return info


MAC_BUS = {"USB": "USB", "Secure Digital": "SD 卡", "SD": "SD 卡", "Thunderbolt": "Thunderbolt", "SATA": "SATA",
           "PCI-Express": "NVMe", "Apple Fabric": "內接", "Disk Image": "磁碟映像"}


def _mac_drives():
    out = []
    base = "/Volumes"
    if not os.path.isdir(base):
        return out
    for n in sorted(os.listdir(base)):
        p = os.path.join(base, n)
        if not os.path.ismount(p) or os.path.realpath(p) == "/":
            continue
        try:
            du = shutil.disk_usage(p)
        except OSError:
            continue
        i = _mac_info(p)
        proto = i.get("BusProtocol") or ""
        internal = bool(i.get("Internal")) or proto in ("Apple Fabric", "PCI-Express")
        image = proto == "Disk Image" or i.get("VirtualOrPhysical") == "Virtual" and proto != "USB"
        usb = not internal and not image and (proto in ("USB", "Secure Digital", "SD", "Thunderbolt")
                                              or bool(i.get("Removable") or i.get("RemovableMedia") or i.get("Ejectable")))
        fs = i.get("FilesystemUserVisibleName") or i.get("FilesystemName") or i.get("FilesystemType") or ""
        fs = {"ExFAT": "exFAT", "MS-DOS FAT32": "FAT32", "MS-DOS (FAT32)": "FAT32", "Windows NT File System (NTFS)": "NTFS"}.get(fs, fs)
        out.append(dict(id=n, letter=n, root=p + "/", label=i.get("VolumeName") or n, fs=fs, total=du.total, free=du.free,
                        serial=i.get("VolumeUUID") or i.get("DiskUUID") or n, removable=usb, usb=usb, virtual=False,
                        bus=MAC_BUS.get(proto, proto), system=bool(i.get("Internal")) and not usb, model=i.get("MediaName") or "",
                        device=i.get("DeviceIdentifier") or "", whole=i.get("ParentWholeDisk") or ""))
    return out


def list_drives(include_fixed=False):
    """行動碟清單（USB／可移除＋虛擬）；include_fixed 也列出內接硬碟（格式化時不會列出）。"""
    out = [d for d in real_drives() if include_fixed or (d["usb"] and not d["system"])]
    return out + virtual_drives()


def find(drive_id):
    for d in list_drives(include_fixed=True):
        if d["id"] == drive_id or d["root"].rstrip("\\/") == str(drive_id).rstrip("\\/"):
            return d
    return None


def drive_of_path(path):
    p = os.path.normcase(os.path.abspath(path)).rstrip("\\/") + os.sep
    best = None
    for d in list_drives(include_fixed=True):
        r = os.path.normcase(os.path.abspath(d["root"])).rstrip("\\/") + os.sep
        if p.startswith(r) and (best is None or len(r) > best[0]):
            best = (len(r), d)
    return best[1] if best else None


def eject(drive_id):
    d = find(drive_id)
    if not d:
        raise RuntimeError("找不到這個行動碟")
    if d["virtual"]:
        set_virtual(d["id"], ejected=True)
        return dict(ok=True, msg="虛擬行動碟已安全退出（到「系統 → 虛擬範例」可以重新插入）")
    if d["system"]:
        raise RuntimeError("系統磁碟不能退出")
    if os.name == "nt":
        ps = ("$s=New-Object -ComObject Shell.Application; $i=$s.Namespace(17).ParseName('%s:'); "
              "if($i){$i.InvokeVerb('Eject')}" % d["letter"])
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, timeout=30,
                       creationflags=NO_WINDOW)
        for _ in range(20):
            time.sleep(0.5)
            if not os.path.exists(d["root"]):
                return dict(ok=True, msg="%s 已安全退出，可以拔除了" % d["letter"])
        raise RuntimeError("還有程式正在使用這個行動碟（例如開著裡面的檔案），請關閉後再試一次")
    r = subprocess.run(["diskutil", "eject", d.get("whole") or d["root"]], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        r = subprocess.run(["diskutil", "unmount", d["root"]], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError("還有程式正在使用這個行動碟（例如開著裡面的檔案），請關閉後再試一次")
    _MAC_INFO.pop(d["root"].rstrip("/"), None)
    return dict(ok=True, msg="「%s」已安全退出，可以拔除了" % d["label"])


def all_virtual():
    """全部虛擬行動碟（含已退出的），給「系統 → 虛擬範例」用。"""
    out = []
    for name in sorted(os.listdir(virtual_root())):
        p = os.path.join(virtual_root(), name)
        if os.path.isdir(p) and name.startswith(VIRTUAL_PREFIX):
            m = _vmeta(p)
            out.append(dict(id=name, label=m.get("label") or name, ejected=bool(m.get("ejected"))))
    return out


def reinsert_virtual(only=None):
    n = 0
    for name in os.listdir(virtual_root()):
        p = os.path.join(virtual_root(), name)
        if only and name != only:
            continue
        if os.path.isdir(p) and _vmeta(p).get("ejected"):
            set_virtual(name, ejected=False)
            n += 1
    return n


# ------------------------------------------------------------------ 插拔監看
class Watcher:
    """每 2 秒比對行動碟清單；插入／拔出時呼叫 on_change(event, drive)。"""

    def __init__(self, on_change):
        self.on_change = on_change
        self.stop = threading.Event()
        self.known = {}
        self.events = []          # 給畫面拿的最近事件
        self.lock = threading.Lock()

    def start(self):
        try:
            self.known = {d["id"]: d for d in list_drives()}
        except Exception:
            self.known = {}
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while not self.stop.wait(2.0):
            try:
                now = {d["id"]: d for d in list_drives()}
            except Exception:
                continue
            for k, d in now.items():
                if k not in self.known or (self.known[k].get("empty") and not d.get("empty")):
                    self._emit("insert", d)
            for k, d in self.known.items():
                if k not in now:
                    self._emit("remove", d)
            self.known = now

    def _emit(self, ev, d):
        item = dict(event=ev, drive=d, t=time.time(), id="%s-%s-%d" % (ev, d["id"], int(time.time() * 1000)))
        with self.lock:
            self.events.append(item)
            self.events = self.events[-50:]
        try:
            self.on_change(ev, d, item)
        except Exception:
            import traceback
            with open(os.path.join(data_dir(), "watch-error.log"), "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + traceback.format_exc() + "\n")

    def since(self, t):
        with self.lock:
            return [e for e in self.events if e["t"] > t]
