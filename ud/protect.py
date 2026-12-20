"""防駭保護：行動碟常見的病毒手法檢查與修復、免疫、唯讀保護、檔案活動監看（勒索軟體警示）。

常見的行動碟病毒手法：
* autorun.inf 自動執行（插上就跑病毒）
* 捷徑病毒：把真的檔案、資料夾藏起來（隱藏＋系統屬性），換成同名捷徑（.lnk），點了就先跑病毒
* 根目錄的可疑程式（.exe .scr .vbs .js .bat …）、偽裝成資料夾的程式（「文件.exe」配資料夾圖示）
* 雙副檔名（照片.jpg.exe）、檔名反轉字元
* RECYCLER／$RECYCLE.BIN 裡藏程式
修復都會先把可疑檔案放進隔離區（可還原），不會直接刪除。
"""
import os
import sys
import re
import struct
import subprocess
import threading
import time

from . import scanner as S

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
FILE_ATTRIBUTE_HIDDEN, FILE_ATTRIBUTE_SYSTEM, FILE_ATTRIBUTE_READONLY = 0x2, 0x4, 0x1
SCRIPT_EXT = {".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta", ".bat", ".cmd", ".ps1", ".scr", ".pif", ".com"}
EXE_EXT = {".exe"} | SCRIPT_EXT
LNK_BAD = re.compile(r"(cmd(\.exe)?|wscript|cscript|rundll32|powershell|mshta|regsvr32)\b", re.I)
SAFE_ROOT = {"system volume information", "$recycle.bin", "autorun.inf"}


UF_HIDDEN = 0x8000          # macOS：FAT／exFAT 的「隱藏」屬性對應到這個旗標


def _attrs(p):
    """回傳 Windows 樣式的屬性位元（1 唯讀、2 隱藏、4 系統、0x10 資料夾）；Mac 用 st_flags 與寫入權限換算。"""
    if os.name != "nt":
        try:
            st = os.lstat(p)
        except OSError:
            return 0
        a = 0x10 if os.path.isdir(p) else 0
        if getattr(st, "st_flags", 0) & UF_HIDDEN:
            a |= 2
        if not st.st_mode & 0o200:
            a |= 1
        return a
    import ctypes
    a = ctypes.windll.kernel32.GetFileAttributesW(p)
    return 0 if a == 0xFFFFFFFF else a


def _set_attrs(p, a):
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(p, a)
        return
    try:                                        # Mac：隱藏＝UF_HIDDEN；唯讀＝拿掉寫入權限；系統屬性沒有對應
        st = os.lstat(p)
        fl = getattr(st, "st_flags", 0)
        os.chflags(p, (fl | UF_HIDDEN) if a & 2 else (fl & ~UF_HIDDEN))
        mode = st.st_mode & 0o7777
        os.chmod(p, (mode & ~0o222) if a & 1 else (mode | 0o200))
    except (OSError, AttributeError):
        pass


def lnk_target(path):
    """讀 .lnk 捷徑的目標與參數（只解析必要欄位，不執行任何東西）。"""
    try:
        with open(path, "rb") as f:
            data = f.read(64 * 1024)
    except OSError:
        return ""
    if len(data) < 76 or data[:4] != b"L\0\0\0":
        return ""
    flags = struct.unpack_from("<I", data, 20)[0]
    pos = 76
    texts = []
    if flags & 0x01:                               # HasLinkTargetIDList
        pos += 2 + struct.unpack_from("<H", data, pos)[0]
    if flags & 0x02 and pos + 28 <= len(data):     # HasLinkInfo
        size = struct.unpack_from("<I", data, pos)[0]
        info = data[pos:pos + size]
        try:
            off = struct.unpack_from("<I", info, 16)[0]
            texts.append(info[off:info.index(b"\0", off)].decode("mbcs" if os.name == "nt" else "latin1", "ignore"))
        except Exception:
            pass
        pos += size
    uni = bool(flags & 0x80)
    for bit in (0x04, 0x08, 0x10, 0x20, 0x40):     # Name, RelativePath, WorkingDir, Arguments, IconLocation
        if flags & bit and pos + 2 <= len(data):
            n = struct.unpack_from("<H", data, pos)[0]
            pos += 2
            raw = data[pos:pos + n * (2 if uni else 1)]
            pos += n * (2 if uni else 1)
            texts.append(raw.decode("utf-16-le" if uni else "latin1", "ignore"))
    s = " ".join(t for t in texts if t)
    if not s:                                      # 目標只在 IDList 裡：抓看得懂的字串
        s = " ".join(re.findall(r"[\x20-\x7e]{4,}", data[:4096].decode("latin1")))
    return s


def check(root, deep=True):
    """檢查一個行動碟（或資料夾），回傳發現的問題清單。"""
    root = os.path.abspath(root)
    out = []
    add = lambda level, kind, path, msg, fix: out.append(dict(level=level, kind=kind, path=path, msg=msg, fix=fix))  # noqa: E731
    try:
        names = os.listdir(root)
    except OSError as e:
        return [dict(level="error", kind="read", path=root, msg="無法讀取：%s" % e, fix="")]
    lower = {n.lower(): n for n in names}
    # autorun.inf
    ar = os.path.join(root, lower.get("autorun.inf", "autorun.inf"))
    if os.path.isfile(ar):
        try:
            txt = open(ar, "rb").read(8192).decode("utf-8", "ignore")
        except OSError:
            txt = ""
        bad = re.search(r"^\s*(open|shellexecute|shell\\\w+\\command)\s*=.*$", txt, re.I | re.M)
        add("danger" if bad else "warn", "autorun", ar,
            "發現自動執行設定檔 autorun.inf" + ("，插上就會自動執行「%s」" % bad.group(0).split("=", 1)[1].strip()[:120] if bad else "（沒有執行指令，但建議移除）"),
            "quarantine")
    elif os.path.isdir(ar):
        pass                                       # 免疫資料夾
    hidden_dirs = set()
    for n in names:
        p = os.path.join(root, n)
        a = _attrs(p)
        ext = os.path.splitext(n)[1].lower()
        if n.lower() in SAFE_ROOT or n.startswith(".zms") or n == "資料助秘保險箱":
            continue
        if a & FILE_ATTRIBUTE_HIDDEN and a & FILE_ATTRIBUTE_SYSTEM and os.path.isdir(p):
            hidden_dirs.add(n.lower())
            add("warn", "hidden", p, "資料夾「%s」被設成隱藏＋系統（捷徑病毒常見手法，你的資料可能被藏在這裡）" % n, "unhide")
        elif a & FILE_ATTRIBUTE_HIDDEN and os.path.isfile(p) and ext not in EXE_EXT and n.lower() not in ("desktop.ini", "thumbs.db"):
            add("info", "hidden", p, "檔案「%s」被隱藏" % n, "unhide")
        if ext == ".lnk":
            tg = lnk_target(p)
            stem = os.path.splitext(n)[0].lower()
            if LNK_BAD.search(tg) or stem in hidden_dirs or stem in lower:
                add("danger", "lnk", p, "可疑捷徑「%s」→ %s" % (n, (tg or "（無法讀取目標）")[:160]), "quarantine")
        elif ext in EXE_EXT and os.path.isfile(p):
            lvl = "danger" if ext in SCRIPT_EXT or a & FILE_ATTRIBUTE_HIDDEN or S.name_risks(n) else "warn"
            add(lvl, "exe", p, "行動碟根目錄有%s程式「%s」%s" % ("隱藏的" if a & FILE_ATTRIBUTE_HIDDEN else "", n,
                                                    "（腳本病毒常見）" if ext in SCRIPT_EXT else "（不認識的話建議隔離）"), "quarantine")
        if n.lower() in ("recycler", "recycled") and os.path.isdir(p):
            for dp, dn, fn in os.walk(p):
                for f in fn:
                    if os.path.splitext(f)[1].lower() in EXE_EXT:
                        add("danger", "recycler", os.path.join(dp, f), "假的資源回收筒裡藏了程式「%s」" % f, "quarantine")
    # 名稱風險（雙副檔名、反轉字元）：深入檢查
    if deep:
        n_files = 0
        seen = {os.path.normcase(x["path"]) for x in out}
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d.lower() not in ("system volume information", "$recycle.bin") and not d.startswith(".zms")
                     and not os.path.isfile(os.path.join(dp, d, "box.zmsv"))]
            for f in fn:
                n_files += 1
                if n_files > 50000:
                    break
                if os.path.normcase(os.path.join(dp, f)) in seen:
                    continue
                for r in S.name_risks(f):
                    if "自動執行" in r:
                        continue
                    macro = "巨集" in r
                    add("info" if macro else "danger", "name", os.path.join(dp, f), "「%s」：%s" % (f, r),
                        "" if macro else "quarantine")
    for x in out:
        x["file"] = os.path.relpath(x["path"], root) if x["path"].startswith(root) else x["path"]
    return out


def fix(items):
    """依問題清單修復：quarantine 隔離、unhide 取消隱藏。回傳結果。"""
    done = []
    for it in items:
        p, how = it.get("path"), it.get("fix")
        try:
            if how == "quarantine" and os.path.exists(p):
                if os.path.isdir(p):
                    continue
                _set_attrs(p, 0x80)
                q = S.quarantine(p)
                done.append(dict(path=p, ok=True, msg="已隔離", q=q))
            elif how == "unhide":
                _unhide_tree(p)
                done.append(dict(path=p, ok=True, msg="已取消隱藏"))
        except Exception as e:
            done.append(dict(path=p, ok=False, msg=str(e)))
    return done


def _unhide_tree(p):
    a = _attrs(p)
    _set_attrs(p, a & ~(FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM) or 0x80)
    if os.path.isdir(p):
        for dp, dn, fn in os.walk(p):
            for x in dn + fn:
                q = os.path.join(dp, x)
                a = _attrs(q)
                if a & FILE_ATTRIBUTE_HIDDEN and a & FILE_ATTRIBUTE_SYSTEM:
                    _set_attrs(q, a & ~(FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM) or 0x80)


def immunize(root):
    """免疫：建立唯讀＋隱藏＋系統的「autorun.inf」資料夾，病毒就寫不進 autorun.inf 檔案。"""
    p = os.path.join(root, "autorun.inf")
    if os.path.isfile(p):
        raise RuntimeError("行動碟上已經有 autorun.inf 檔案，請先執行防駭檢查把它隔離")
    os.makedirs(os.path.join(p, "資料助秘免疫-請勿刪除"), exist_ok=True)
    with open(os.path.join(p, "資料助秘免疫-請勿刪除", "說明.txt"), "w", encoding="utf-8") as f:
        f.write("這個資料夾是行動碟管家建立的免疫資料夾，讓病毒無法建立 autorun.inf 自動執行檔。\n")
    _set_attrs(os.path.join(p, "資料助秘免疫-請勿刪除"), FILE_ATTRIBUTE_READONLY | FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)
    _set_attrs(p, FILE_ATTRIBUTE_READONLY | FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)
    return p


def immunized(root):
    return os.path.isdir(os.path.join(root, "autorun.inf"))


# ------------------------------------------------------------------ 唯讀保護（需要系統管理員）
def _runas_ps(script, wait=60):
    """用系統管理員身分執行 PowerShell（會跳出 Windows 的使用者帳戶控制視窗，由使用者自己按「是」）。"""
    import ctypes
    import tempfile
    d = tempfile.mkdtemp(prefix="ud-ps-")
    res = os.path.join(d, "result.txt")
    ps1 = os.path.join(d, "run.ps1")
    with open(ps1, "w", encoding="utf-8-sig") as f:
        f.write("$ErrorActionPreference='Stop'\ntry {\n%s\n'OK' | Out-File -Encoding utf8 '%s'\n} catch { "
                "('ERR ' + $_.Exception.Message) | Out-File -Encoding utf8 '%s' }\n" % (script, res, res))
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe",
                                            '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%s"' % ps1, None, 0)
    if r <= 32:
        raise RuntimeError("沒有取得系統管理員權限（在使用者帳戶控制視窗按了「否」？）")
    t = time.time()
    while time.time() - t < wait:
        if os.path.isfile(res):
            time.sleep(0.3)
            txt = open(res, encoding="utf-8-sig", errors="ignore").read().strip()
            if txt.startswith("ERR"):
                raise RuntimeError(txt[4:])
            return txt
        time.sleep(0.5)
    raise RuntimeError("等待逾時（使用者帳戶控制視窗沒有按「是」？）")


def usb_write_policy():
    """這台電腦的「所有 USB 儲存裝置唯讀」政策是否開啟。"""
    if os.name != "nt":
        return False
    import winreg
    try:
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\StorageDevicePolicies")
        v = winreg.QueryValueEx(k, "WriteProtect")[0]
        winreg.CloseKey(k)
        return bool(v)
    except OSError:
        return False


def set_usb_write_policy(on):
    if os.name != "nt":
        raise RuntimeError("macOS 沒有「所有 USB 行動碟唯讀」的系統設定；可以對單一行動碟使用「唯讀保護」")
    path = r"HKLM:\SYSTEM\CurrentControlSet\Control\StorageDevicePolicies"
    _runas_ps("New-Item -Path '%s' -Force | Out-Null; Set-ItemProperty -Path '%s' -Name WriteProtect -Type DWord -Value %d"
              % (path, path, 1 if on else 0))
    return usb_write_policy()


def set_volume_readonly(letter, on):
    """單一行動碟唯讀（diskpart 的磁碟區屬性；拔掉再插回仍有效，其他電腦則依該電腦而定）。
    macOS：letter 是裝置代號（disk4s1），用 diskutil 重新掛載成唯讀（拔掉再插回就恢復）。"""
    if sys.platform == "darwin":
        import subprocess
        if not letter:
            raise RuntimeError("找不到這個行動碟的裝置代號")
        r = subprocess.run(["diskutil", "unmount", "/dev/" + letter], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            raise RuntimeError("還有程式正在使用這個行動碟，請關閉裡面的檔案再試一次")
        r = subprocess.run(["diskutil", "mount"] + (["readOnly"] if on else []) + ["/dev/" + letter], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            raise RuntimeError("重新掛載失敗：" + (r.stderr or r.stdout).strip()[-200:])
        return True
    script = ("$t=[IO.Path]::GetTempFileName(); Set-Content -Path $t -Encoding ascii -Value \"select volume %s`r`n"
              "attributes volume %s readonly\"; $o = diskpart /s $t; Remove-Item $t; if ($LASTEXITCODE -ne 0) { throw ($o -join ' ') }"
              % (letter, "set" if on else "clear"))
    _runas_ps(script)
    return True


def volume_readonly(root):
    """實際試寫一個暫存檔判斷是否唯讀。"""
    p = os.path.join(root, ".zms-wtest")
    try:
        with open(p, "w") as f:
            f.write("x")
        os.remove(p)
        return False
    except OSError:
        return True


# ------------------------------------------------------------------ 檔案活動監看（勒索軟體警示）
class Activity:
    """用 watchdog 監看行動碟的檔案變更；10 秒內大量修改／改副檔名就發出警示。"""

    def __init__(self, on_event, on_alert):
        self.on_event, self.on_alert = on_event, on_alert
        self.obs = {}
        self.burst = {}
        self.lock = threading.Lock()

    def watch(self, drive_id, root):
        if drive_id in self.obs:
            return
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
        except Exception:
            return
        me = self

        class H(FileSystemEventHandler):
            def on_any_event(self, e):
                if e.event_type in ("opened", "closed", "closed_no_write"):
                    return
                p = getattr(e, "dest_path", "") or e.src_path
                if "\\.zms" in p or "/.zms" in p or "System Volume Information" in p:
                    return
                me._event(drive_id, e.event_type, e.src_path, getattr(e, "dest_path", ""), e.is_directory)

        o = Observer()
        try:
            o.schedule(H(), root, recursive=True)
            o.daemon = True
            o.start()
            self.obs[drive_id] = o
        except Exception:
            pass

    def unwatch(self, drive_id):
        o = self.obs.pop(drive_id, None)
        if o:
            try:
                o.stop()
            except Exception:
                pass

    def stop_all(self):
        for k in list(self.obs):
            self.unwatch(k)

    def _event(self, drive_id, kind, src, dest, is_dir):
        now = time.time()
        with self.lock:
            b = [t for t in self.burst.get(drive_id, []) if now - t[0] < 10]
            weird = kind == "moved" and dest and os.path.splitext(dest)[1].lower() not in ("", os.path.splitext(src)[1].lower())
            b.append((now, kind, bool(weird)))
            self.burst[drive_id] = b
            mods = sum(1 for x in b if x[1] in ("modified", "moved", "deleted"))
            ren = sum(1 for x in b if x[2])
        self.on_event(drive_id, kind, src, dest, is_dir)
        if mods >= 150 or ren >= 20:
            with self.lock:
                self.burst[drive_id] = []
            self.on_alert(drive_id, "10 秒內有 %d 個檔案被修改／刪除%s，可能是勒索軟體或病毒正在破壞資料！建議立刻安全退出行動碟。"
                          % (mods, "、%d 個被改成別的副檔名" % ren if ren else ""))
