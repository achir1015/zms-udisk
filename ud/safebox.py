"""加密保險箱（行動碟上的加密資料夾）＋手機人臉解鎖。

參考 iSUDisk（冰雲安全 U 盤，AGPL）的概念：把行動碟的一部分變成「要密碼才看得到」的加密區，解鎖後對應成一個磁碟機代號。
這裡不用驅動程式（一般人裝不了、也不跨平台），改成：
* 保險箱＝行動碟上的一個資料夾：box.zmsv（標頭）＋ index.bin（加密的檔案清單）＋ data/（每個檔案各自加密）
* 演算法可選：AES-256-GCM（預設）、AES-128-GCM、ChaCha20-Poly1305、國密 SM4-GCM；每 1 MB 一段，各段獨立驗證
* 主金鑰隨機產生，用好幾把「鑰匙」各包一份（任一把都能打開）：
    password  解鎖密碼（scrypt 衍生）
    recovery  復原碼（建立時只顯示一次；手機掉了、忘記密碼時用）
    phone     配對過的手機：手機保管一組 32 位元組的祕密，要通過手機內建 Face ID／臉部解鎖才會交出來
  require_phone＝只允許手機人臉解鎖（密碼鑰匙停用，只剩復原碼備援）
* 解鎖＝解密到這台電腦的工作區（%LOCALAPPDATA%\\ZMSUDisk\\mount\\<代號>）並用 subst 對應成磁碟機代號；
  鎖上＝把新增／修改／刪除寫回行動碟、清除工作區（先覆寫再刪除）、取消代號。開著時每 30 秒自動寫回一次。
"""
import base64
import hashlib
import json
import os
import secrets
import shutil
import string
import subprocess
import threading
import time
import uuid

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .settings import data_dir

MAGIC = "ZMSV1"
HEADER = "box.zmsv"
INDEX = "index.bin"
CHUNK = 1024 * 1024
ALGS = {
    "aes256": "AES-256-GCM（預設，最通用）",
    "aes128": "AES-128-GCM（較快）",
    "chacha": "ChaCha20-Poly1305（手機、舊電腦較快）",
    "sm4": "國密 SM4-GCM",
}
ALG_ID = {"aes256": 1, "aes128": 2, "chacha": 3, "sm4": 4}
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SCRYPT_N = 2 ** 15


class BoxError(Exception):
    pass


def b64(b):
    return base64.b64encode(b).decode("ascii")


def unb64(s):
    return base64.b64decode(s)


# ------------------------------------------------------------------ 加解密小工具
def _kdf(secret: bytes, salt: bytes, n=SCRYPT_N):
    return Scrypt(salt=salt, length=32, n=n, r=8, p=1).derive(secret)


def _hkdf(key, info, length=32):
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=None, info=info.encode()).derive(key)


def _wrap(kek, data, aad=b""):
    n = os.urandom(12)
    return b64(n + AESGCM(kek).encrypt(n, data, aad))


def _unwrap(kek, s, aad=b""):
    raw = unb64(s)
    return AESGCM(kek).decrypt(raw[:12], raw[12:], aad)


class _Sm4Gcm:
    def __init__(self, key):
        self.key = key[:16]

    def encrypt(self, nonce, data, aad):
        e = Cipher(algorithms.SM4(self.key), modes.GCM(nonce)).encryptor()
        e.authenticate_additional_data(aad)
        return e.update(data) + e.finalize() + e.tag

    def decrypt(self, nonce, data, aad):
        d = Cipher(algorithms.SM4(self.key), modes.GCM(nonce, data[-16:])).decryptor()
        d.authenticate_additional_data(aad)
        return d.update(data[:-16]) + d.finalize()


def _aead(alg, master):
    k = _hkdf(master, "zms-udisk file key " + alg)
    if alg == "aes128":
        return AESGCM(k[:16])
    if alg == "chacha":
        return ChaCha20Poly1305(k)
    if alg == "sm4":
        return _Sm4Gcm(k)
    return AESGCM(k)


def encrypt_file(aead, alg, src, dst, fid):
    """來源檔 → 加密檔。格式：b'ZV' + 演算法 1 byte + 8 byte 隨機前綴，之後每段 = 密文＋16 byte 驗證碼。"""
    pre = os.urandom(8)
    tmp = dst + ".part"
    with open(src, "rb") as r, open(tmp, "wb") as w:
        w.write(b"ZV" + bytes([ALG_ID[alg]]) + pre)
        i = 0
        buf = r.read(CHUNK)
        while True:
            nxt = r.read(CHUNK) if buf else b""
            last = not nxt
            aad = ("%s:%d:%d" % (fid, i, int(last))).encode()
            w.write(aead.encrypt(pre + i.to_bytes(4, "big"), buf, aad))
            if last:
                break
            buf, i = nxt, i + 1
    os.replace(tmp, dst)


def decrypt_file(aead, src, dst, fid):
    with open(src, "rb") as r, open(dst, "wb") as w:
        head = r.read(11)
        if head[:2] != b"ZV":
            raise BoxError("加密檔格式不正確：%s" % os.path.basename(src))
        pre = head[3:11]
        i = 0
        buf = r.read(CHUNK + 16)
        while True:
            nxt = r.read(CHUNK + 16)
            last = not nxt
            aad = ("%s:%d:%d" % (fid, i, int(last))).encode()
            try:
                w.write(aead.decrypt(pre + i.to_bytes(4, "big"), buf, aad))
            except Exception:
                raise BoxError("檔案已損壞或被竄改：%s" % os.path.basename(src))
            if last:
                break
            buf, i = nxt, i + 1


def encrypt_blob(aead, data, label):
    n = os.urandom(12)
    return n + aead.encrypt(n, data, label.encode())


def decrypt_blob(aead, raw, label):
    return aead.decrypt(raw[:12], raw[12:], label.encode())


def recovery_code():
    al = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    s = "".join(secrets.choice(al) for _ in range(24))
    return "-".join(s[i:i + 4] for i in range(0, 24, 4))


def _norm_code(c):
    return "".join(ch for ch in str(c or "").upper() if ch.isalnum())


# ------------------------------------------------------------------ 保險箱
def is_box(folder):
    return os.path.isfile(os.path.join(folder, HEADER))


def find_boxes(root, depth=2):
    """在行動碟（或資料夾）裡找保險箱（最多往下 2 層）。"""
    out = []
    root = os.path.abspath(root)
    for dp, dn, fn in os.walk(root):
        rel = os.path.relpath(dp, root)
        lvl = 0 if rel == "." else rel.count(os.sep) + 1
        if HEADER in fn:
            out.append(dp)
            dn[:] = []
            continue
        if lvl >= depth:
            dn[:] = []
        dn[:] = [d for d in dn if not d.startswith(("$", "System Volume Information"))]
    return out


def read_header(folder):
    try:
        with open(os.path.join(folder, HEADER), encoding="utf-8") as f:
            h = json.load(f)
    except (OSError, ValueError):
        raise BoxError("這不是保險箱，或標頭檔損壞")
    if h.get("magic") != MAGIC:
        raise BoxError("不認得的保險箱格式")
    return h


def _write_header(folder, h):
    tmp = os.path.join(folder, HEADER + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(h, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(folder, HEADER))


def public_info(folder):
    h = read_header(folder)
    return dict(id=h["id"], name=h["name"], alg=h["alg"], alg_name=ALGS.get(h["alg"], h["alg"]), path=folder,
                created=h.get("created", ""), require_phone=bool(h.get("require_phone")),
                phones=[dict(id=s["phone_id"], name=s.get("name", ""), created=s.get("created", ""),
                             verify=s.get("verify", ""))
                        for s in h["slots"] if s["type"] == "phone"],
                has_password=any(s["type"] == "password" for s in h["slots"]),
                count=h.get("count", 0), size=h.get("size", 0), unlocked=h["id"] in OPEN)


def create(folder, name, password, alg="aes256", require_phone=False):
    if alg not in ALGS:
        raise BoxError("不支援的演算法")
    if len(password or "") < 6 and not require_phone:
        raise BoxError("解鎖密碼至少 6 個字")
    if os.path.exists(folder) and os.listdir(folder):
        raise BoxError("這個資料夾已經有東西了，請選一個新的資料夾名稱")
    os.makedirs(os.path.join(folder, "data"), exist_ok=True)
    master = os.urandom(32)
    bid = uuid.uuid4().hex[:12]
    code = recovery_code()
    slots = []
    if password:
        salt = os.urandom(16)
        slots.append(dict(type="password", salt=b64(salt), n=SCRYPT_N, key=_wrap(_kdf(password.encode(), salt), master, bid.encode())))
    salt = os.urandom(16)
    slots.append(dict(type="recovery", salt=b64(salt), n=SCRYPT_N, key=_wrap(_kdf(_norm_code(code).encode(), salt), master, bid.encode())))
    h = dict(magic=MAGIC, id=bid, name=name or "我的保險箱", alg=alg, created=time.strftime("%Y-%m-%d %H:%M"),
             require_phone=bool(require_phone), slots=slots, count=0, size=0,
             check=_wrap(_hkdf(master, "check"), b"ZMS-OK", bid.encode()))
    _write_header(folder, h)
    aead = _aead(alg, master)
    with open(os.path.join(folder, INDEX), "wb") as f:
        f.write(encrypt_blob(aead, b"[]", "index:" + bid))
    with open(os.path.join(folder, "這是加密保險箱-請勿修改.txt"), "w", encoding="utf-8") as f:
        f.write("這個資料夾是「資料助秘行動碟管家」的加密保險箱（%s）。\n裡面的檔案都已加密，"
                "請用行動碟管家（電腦版、線上版或手機版）以密碼、手機人臉或復原碼解鎖。\n請不要修改或刪除 data 資料夾裡的檔案，"
                "否則資料會損壞。\n" % ALGS[alg])
    return dict(info=public_info(folder), recovery=code, master=master)


def _check(h, master):
    try:
        return _unwrap(_hkdf(master, "check"), h["check"], h["id"].encode()) == b"ZMS-OK"
    except Exception:
        return False


def unwrap_master(folder, password=None, recovery=None, phone_id=None, phone_secret=None):
    h = read_header(folder)
    aad = h["id"].encode()
    if phone_id:
        s = next((x for x in h["slots"] if x["type"] == "phone" and x["phone_id"] == phone_id), None)
        if not s:
            raise BoxError("這支手機沒有配對這個保險箱（可能已被撤銷）")
        try:
            m = _unwrap(_hkdf(unb64(phone_secret) if isinstance(phone_secret, str) else phone_secret, "phone:" + h["id"]),
                        s["key"], aad)
        except Exception:
            raise BoxError("手機鑰匙不正確")
        return h, m
    if recovery:
        s = next(x for x in h["slots"] if x["type"] == "recovery")
        try:
            return h, _unwrap(_kdf(_norm_code(recovery).encode(), unb64(s["salt"]), s.get("n", SCRYPT_N)), s["key"], aad)
        except Exception:
            raise BoxError("復原碼不正確")
    if h.get("require_phone"):
        raise BoxError("這個保險箱設定為「只能用手機人臉解鎖」，請用手機解鎖，或輸入復原碼")
    s = next((x for x in h["slots"] if x["type"] == "password"), None)
    if not s:
        raise BoxError("這個保險箱沒有設定密碼，請用手機人臉或復原碼解鎖")
    try:
        return h, _unwrap(_kdf((password or "").encode(), unb64(s["salt"]), s.get("n", SCRYPT_N)), s["key"], aad)
    except Exception:
        raise BoxError("密碼不正確")


# ------------------------------------------------------------------ 開啟中的保險箱
OPEN = {}           # box_id → OpenBox
_lock = threading.Lock()


def mount_root():
    d = os.path.join(data_dir(), "mount")
    os.makedirs(d, exist_ok=True)
    return d


def _subst_free_letter():
    used = set()
    if os.name == "nt":
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        used = {L for i, L in enumerate(string.ascii_uppercase) if mask >> i & 1}
    for L in "ZYXWVUTSRQPONMLKJIHG":
        if L not in used:
            return L
    return ""


def _subst(letter, path):
    if os.name != "nt" or not letter:
        return False
    r = subprocess.run(["subst", letter + ":", path], capture_output=True, creationflags=NO_WINDOW)
    return r.returncode == 0


def _unsubst(letter):
    if os.name == "nt" and letter:
        subprocess.run(["subst", letter + ":", "/d"], capture_output=True, creationflags=NO_WINDOW)


def _wipe(path):
    """清除工作區：小於 64 MB 的檔案先用 0 覆寫再刪除（避免用救援軟體撈回）。"""
    for dp, dn, fn in os.walk(path, topdown=False):
        for f in fn:
            p = os.path.join(dp, f)
            try:
                n = os.path.getsize(p)
                if n < 64 * 1024 * 1024:
                    with open(p, "r+b") as w:
                        w.write(b"\0" * n)
                os.remove(p)
            except OSError:
                pass
        for d in dn:
            try:
                os.rmdir(os.path.join(dp, d))
            except OSError:
                pass
    shutil.rmtree(path, ignore_errors=True)


class OpenBox:
    def __init__(self, folder, h, master, how):
        self.folder, self.h, self.master, self.how = folder, h, master, how
        self.id = h["id"]
        self.aead = _aead(h["alg"], master)
        self.work = os.path.join(mount_root(), self.id)
        self.letter = ""
        self.files = {}        # rel → dict(id, size, mtime)
        self.seen = {}         # rel → (size, mtime_ns) 解開時的狀態
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.last_sync = 0
        self.missing = False   # 行動碟被拔掉了
        self.opened_at = time.strftime("%Y-%m-%d %H:%M:%S")

    # 檔案清單
    def _load_index(self):
        with open(os.path.join(self.folder, INDEX), "rb") as f:
            raw = f.read()
        try:
            items = json.loads(decrypt_blob(self.aead, raw, "index:" + self.id))
        except Exception:
            raise BoxError("保險箱的檔案清單損壞（index.bin）")
        self.files = {it["path"]: it for it in items}

    def _save_index(self):
        data = json.dumps(list(self.files.values()), ensure_ascii=False).encode("utf-8")
        tmp = os.path.join(self.folder, INDEX + ".tmp")
        with open(tmp, "wb") as f:
            f.write(encrypt_blob(self.aead, data, "index:" + self.id))
        os.replace(tmp, os.path.join(self.folder, INDEX))
        h = read_header(self.folder)
        h["count"], h["size"] = len(self.files), sum(x["size"] for x in self.files.values())
        h["updated"] = time.strftime("%Y-%m-%d %H:%M")
        _write_header(self.folder, h)
        self.h = h

    def _bin(self, fid):
        return os.path.join(self.folder, "data", fid[:2], fid + ".bin")

    def mount(self, progress=None, map_letter=True):
        self._load_index()
        if os.path.isdir(self.work):
            _wipe(self.work)
        os.makedirs(self.work, exist_ok=True)
        items = list(self.files.values())
        for i, it in enumerate(items):
            if progress:
                progress(i, len(items), it["path"])
            dst = os.path.join(self.work, *it["path"].split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if it.get("dir"):
                os.makedirs(dst, exist_ok=True)
                continue
            decrypt_file(self.aead, self._bin(it["id"]), dst, it["id"])
            try:
                os.utime(dst, (it["mtime"], it["mtime"]))
            except OSError:
                pass
        self.seen = self._scan()
        if map_letter:
            L = _subst_free_letter()
            if L and _subst(L, self.work):
                self.letter = L
        self.last_sync = time.time()
        threading.Thread(target=self._auto, daemon=True).start()

    def _scan(self):
        out = {}
        for dp, dn, fn in os.walk(self.work):
            for d in dn:
                p = os.path.join(dp, d)
                out[os.path.relpath(p, self.work).replace(os.sep, "/")] = ("dir", 0)
            for f in fn:
                p = os.path.join(dp, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out[os.path.relpath(p, self.work).replace(os.sep, "/")] = (st.st_size, st.st_mtime_ns)
        return out

    def changes(self):
        now = self._scan()
        add = [k for k in now if k not in self.files]
        mod = [k for k in now if k in self.files and now[k][0] != "dir" and self.seen.get(k) != now[k]]
        rem = [k for k in self.files if k not in now]
        return now, add, mod, rem

    def sync(self, progress=None):
        """把工作區的變更寫回行動碟。"""
        with self.lock:
            if not os.path.isdir(self.folder):
                self.missing = True
                raise BoxError("找不到行動碟上的保險箱（行動碟被拔掉了？），變更暫時保留在這台電腦，插回後會自動寫回")
            self.missing = False
            now, add, mod, rem = self.changes()
            todo = add + mod
            for i, rel in enumerate(todo):
                if progress:
                    progress(i, len(todo), rel)
                p = os.path.join(self.work, *rel.split("/"))
                if now[rel][0] == "dir":
                    self.files[rel] = dict(id="", path=rel, dir=True, size=0, mtime=0)
                    continue
                old = self.files.get(rel)
                fid = (old or {}).get("id") or uuid.uuid4().hex
                os.makedirs(os.path.dirname(self._bin(fid)), exist_ok=True)
                try:
                    encrypt_file(self.aead, self.h["alg"], p, self._bin(fid), fid)
                except PermissionError:
                    continue                     # 檔案正在被編輯（Word 開著）→ 下次再存
                st = os.stat(p)
                self.files[rel] = dict(id=fid, path=rel, size=st.st_size, mtime=st.st_mtime)
                self.seen[rel] = (st.st_size, st.st_mtime_ns)
            for rel in rem:
                it = self.files.pop(rel)
                self.seen.pop(rel, None)
                if it.get("id"):
                    try:
                        os.remove(self._bin(it["id"]))
                    except OSError:
                        pass
            if todo or rem:
                self._save_index()
            self.last_sync = time.time()
            return dict(added=len(add), modified=len(mod), removed=len(rem))

    def _auto(self):
        while not self.stop.wait(30):
            try:
                self.sync()
            except Exception:
                pass

    def close(self, progress=None, force=False):
        self.stop.set()
        res = {}
        try:
            res = self.sync(progress)
        except BoxError:
            if not force:
                raise
        _unsubst(self.letter)
        time.sleep(0.2)
        _wipe(self.work)
        return res

    def info(self):
        _, add, mod, rem = self.changes() if os.path.isdir(self.work) else ({}, [], [], [])
        return dict(id=self.id, name=self.h["name"], folder=self.folder, work=self.work, letter=self.letter,
                    how=self.how, opened_at=self.opened_at, pending=len(add) + len(mod) + len(rem),
                    last_sync=time.strftime("%H:%M:%S", time.localtime(self.last_sync)) if self.last_sync else "",
                    missing=self.missing, count=len(self.files))

    # 手機配對
    def add_phone(self, phone_id, name, secret: bytes, verify=""):
        h = read_header(self.folder)
        h["slots"] = [s for s in h["slots"] if not (s["type"] == "phone" and s["phone_id"] == phone_id)]
        h["slots"].append(dict(type="phone", phone_id=phone_id, name=name, created=time.strftime("%Y-%m-%d %H:%M"),
                               verify=verify, key=_wrap(_hkdf(secret, "phone:" + h["id"]), self.master, h["id"].encode())))
        _write_header(self.folder, h)
        self.h = h

    def remove_phone(self, phone_id):
        h = read_header(self.folder)
        h["slots"] = [s for s in h["slots"] if not (s["type"] == "phone" and s["phone_id"] == phone_id)]
        if h.get("require_phone") and not any(s["type"] == "phone" for s in h["slots"]):
            h["require_phone"] = False
        _write_header(self.folder, h)
        self.h = h

    def set_password(self, password):
        h = read_header(self.folder)
        h["slots"] = [s for s in h["slots"] if s["type"] != "password"]
        if password:
            if len(password) < 6:
                raise BoxError("解鎖密碼至少 6 個字")
            salt = os.urandom(16)
            h["slots"].append(dict(type="password", salt=b64(salt), n=SCRYPT_N,
                                   key=_wrap(_kdf(password.encode(), salt), self.master, h["id"].encode())))
        _write_header(self.folder, h)
        self.h = h

    def set_require_phone(self, on):
        h = read_header(self.folder)
        if on and not any(s["type"] == "phone" for s in h["slots"]):
            raise BoxError("請先配對至少一支手機，才能設定「只能用手機人臉解鎖」")
        h["require_phone"] = bool(on)
        _write_header(self.folder, h)
        self.h = h

    def new_recovery(self):
        h = read_header(self.folder)
        code = recovery_code()
        salt = os.urandom(16)
        h["slots"] = [s for s in h["slots"] if s["type"] != "recovery"]
        h["slots"].append(dict(type="recovery", salt=b64(salt), n=SCRYPT_N,
                               key=_wrap(_kdf(_norm_code(code).encode(), salt), self.master, h["id"].encode())))
        _write_header(self.folder, h)
        self.h = h
        return code


def open_box(folder, how, progress=None, map_letter=True, **keys):
    h, master = unwrap_master(folder, **keys)
    if not _check(h, master):
        raise BoxError("鑰匙不正確")
    with _lock:
        if h["id"] in OPEN:
            return OPEN[h["id"]]
        ob = OpenBox(folder, h, master, how)
        ob.mount(progress, map_letter)
        OPEN[h["id"]] = ob
        return ob


def close_box(box_id, progress=None, force=False):
    ob = OPEN.get(box_id)
    if not ob:
        return {}
    res = ob.close(progress, force)
    OPEN.pop(box_id, None)
    return res


def close_all():
    for bid in list(OPEN):
        try:
            close_box(bid, force=True)
        except Exception:
            pass


def on_drive_back():
    """行動碟插回來：之前因為拔掉而沒寫回的保險箱，自動寫回。"""
    for ob in list(OPEN.values()):
        if ob.missing and os.path.isdir(ob.folder):
            try:
                ob.sync()
            except Exception:
                pass


def fingerprint(secret: bytes):
    return hashlib.sha256(b"zms-phone" + secret).hexdigest()[:8].upper()
