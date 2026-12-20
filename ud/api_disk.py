"""行動碟管家的 API：行動碟清單與插拔事件、檔案總管、搜尋、批次改名、防駭保護、加密保險箱＋手機人臉解鎖、格式化。

server.py 會把這裡的 api_* 併進 ROUTES（同一套金鑰、登入、權限）；MCP 也呼叫這裡的函式。
"""
import base64
import json
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import time

from . import drives as D
from . import finder, formatter, protect, renamer
from . import safebox as B
from .core import Base, BizError

EVENTS = []              # 給畫面的事件（插入、拔出、警示、保險箱）
_ev_lock = threading.Lock()
PAIR = {}                # 配對中的手機：token → dict(box_id, secret, exp)
ACT_Q = queue.Queue()
WATCH = {"w": None, "act": None}


def _srv():
    from . import server
    return server


def _sess(h, q):
    a = _srv()._sess(h, q)
    _srv().STATE["active"] = a
    return a


def _db():
    return _srv().STATE["db"]


def _base():
    """背景執行緒用的身分（插拔自動處理）：最近在用的登入者，沒有就用「系統」。"""
    a = _srv().STATE.get("active")
    if a and a.user:
        return a
    b = Base(_db())
    b.user = dict(uid="", name="自動保護", role="", dept="", is_admin=1, active=1)
    return b


def push(kind, **kw):
    item = dict(kw, kind=kind, t=time.time(), id="%s-%d-%s" % (kind, int(time.time() * 1000), secrets.token_hex(2)))
    with _ev_lock:
        EVENTS.append(item)
        del EVENTS[:-80]
    return item


def dlog(serial, label, event, level="", detail="", uid=""):
    try:
        _db().exec("INSERT INTO ud_drive_log (uid, serial, label, event, level, detail) VALUES (%s,%s,%s,%s,%s,%s)",
                   (uid, serial or "", (label or "")[:80], event, level, str(detail)[:4000]))
    except Exception:
        pass


def _ts(r, *keys):
    for k in keys:
        if r.get(k) and hasattr(r[k], "strftime"):
            r[k] = r[k].strftime("%Y-%m-%d %H:%M:%S")
    return r


# ================================================================== 插拔事件
def _known(serial):
    return _db().row("SELECT * FROM ud_drive WHERE serial=%s", (serial,)) if serial else None


def _upsert(d):
    if not d.get("serial"):
        return None
    _db().exec("INSERT INTO ud_drive (serial, label, model, fs, total, times, last_seen, demo) VALUES (%s,%s,%s,%s,%s,1,NOW(),%s) "
               "ON DUPLICATE KEY UPDATE label=VALUES(label), model=VALUES(model), fs=VALUES(fs), total=VALUES(total), "
               "times=times+1, last_seen=NOW()",
               (d["serial"], d["label"][:80], (d.get("model") or "")[:120], d["fs"], d["total"], int(bool(d.get("virtual")))))
    return _known(d["serial"])


def on_change(ev, d, item):
    st = _srv().STATE
    if not st.get("ready") or d.get("empty"):
        return
    b = _base()
    o = b.options()
    if ev == "remove":
        dlog(d["serial"], d["label"], "remove", "info", "拔出 %s" % d["root"])
        if WATCH["act"]:
            WATCH["act"].unwatch(d["id"])
        for ob in B.OPEN.values():
            if os.path.normcase(ob.folder).startswith(os.path.normcase(d["root"])):
                ob.missing = True
        push("remove", drive=d)
        return
    row = _upsert(d) or {}
    info = dict(drive=d, unknown=row.get("times") == 1 and not row.get("trusted"), untrusted=row.get("trusted") == -1,
                trusted=row.get("trusted") == 1, findings=[], boxes=[])
    dlog(d["serial"], d["label"], "insert", "info", "插入 %s（%s，%s）" % (d["root"], d.get("model") or d["fs"], _gb(d["total"])))
    if o.get("insert_check", True) and not info["trusted"]:
        try:
            f = protect.check(d["root"], deep=False)
            info["findings"] = f
            lvl = "danger" if any(x["level"] == "danger" for x in f) else "warn" if any(x["level"] == "warn" for x in f) else "clean"
            _db().exec("UPDATE ud_drive SET last_check=%s WHERE serial=%s", (lvl, d["serial"]))
            if f:
                dlog(d["serial"], d["label"], "check", lvl, "插入時自動檢查：%d 個問題" % len(f))
        except Exception as e:
            info["check_error"] = str(e)
    if o.get("auto_immunize") and not protect.immunized(d["root"]):
        try:
            protect.immunize(d["root"])
            dlog(d["serial"], d["label"], "immunize", "info", "自動建立 autorun 免疫資料夾")
        except Exception:
            pass
    if o.get("activity_monitor", True) and WATCH["act"]:
        WATCH["act"].watch(d["id"], d["root"])
    try:
        info["boxes"] = [B.public_info(p) for p in B.find_boxes(d["root"], depth=1)]
    except Exception:
        pass
    B.on_drive_back()
    if o.get("insert_scan") and b.uid:
        try:
            from .jobs import MANAGER
            MANAGER.submit(b, "scan", dict(paths=[d["root"]], title="插入時掃描 %s" % _dname(d)))
        except Exception:
            pass
    info["box_prompt"] = bool(o.get("box_prompt", True) and info["boxes"])
    info["open"] = bool(o.get("insert_open", True))
    push("insert", **info)
    if info["open"] and st.get("native"):
        try:
            st["native"].bring_front()
        except Exception:
            pass


def _gb(n):
    return "%.1f GB" % (n / 1024 ** 3) if n >= 1024 ** 3 else "%d MB" % (n / 1024 ** 2)


def _dname(d):
    return "%s（%s）" % (d["label"] or "行動碟", d["letter"] if not d.get("virtual") else "虛擬")


def _on_activity(drive_id, kind, src, dest, is_dir):
    ACT_Q.put((drive_id, kind, src, dest))


def _on_alert(drive_id, msg):
    d = next((x for x in D.list_drives() if x["id"] == drive_id), None) or dict(serial="", label=drive_id)
    dlog(d.get("serial"), d.get("label"), "alert", "danger", msg)
    push("alert", drive=d, msg=msg)
    st = _srv().STATE
    if st.get("native"):
        try:
            st["native"].bring_front()
        except Exception:
            pass


def _activity_writer():
    serials = {}
    while True:
        items = [ACT_Q.get()]
        time.sleep(1.0)
        while not ACT_Q.empty() and len(items) < 500:
            items.append(ACT_Q.get())
        try:
            for did, kind, src, dest in items:
                if did not in serials:
                    d = D.find(did)
                    serials[did] = d["serial"] if d else ""
            _db().exec_many("INSERT INTO ud_activity (serial, kind, path, dest) VALUES (%s,%s,%s,%s)",
                            [(serials.get(did, ""), k[:10], s[:500], (dd or "")[:500]) for did, k, s, dd in items])
            _db().exec("DELETE FROM ud_activity WHERE id < (SELECT m FROM (SELECT MAX(id)-50000 AS m FROM ud_activity) t)")
        except Exception:
            pass


def start_watch():
    if WATCH["w"]:
        return
    WATCH["act"] = protect.Activity(_on_activity, _on_alert)
    w = D.Watcher(on_change)
    WATCH["w"] = w
    w.start()
    threading.Thread(target=_activity_writer, daemon=True).start()
    try:                                       # 開程式時已經插著的行動碟也監看
        o = _base().options()
        if o.get("activity_monitor", True):
            for d in w.known.values():
                if not d.get("empty"):
                    WATCH["act"].watch(d["id"], d["root"])
    except Exception:
        pass


def stop_watch():
    if WATCH["w"]:
        WATCH["w"].stop.set()
    if WATCH["act"]:
        WATCH["act"].stop_all()
    B.close_all()


# ================================================================== 行動碟
def _drive_rows(include_fixed=False):
    rows = D.list_drives(include_fixed)
    known = {r["serial"]: r for r in _db().rows("SELECT serial, trusted, note, times, last_check FROM ud_drive")}
    for d in rows:
        k = known.get(d["serial"]) or {}
        d.update(trusted=k.get("trusted", 0), note=k.get("note", ""), times=k.get("times", 0), last_check=k.get("last_check", ""))
        d["immunized"] = protect.immunized(d["root"]) if not d.get("empty") else False
        d["watching"] = bool(WATCH["act"] and d["id"] in WATCH["act"].obs)
        d["boxes"] = []
        if not d.get("empty"):
            try:
                d["boxes"] = [B.public_info(p) for p in B.find_boxes(d["root"], depth=1)]
            except Exception:
                pass
    return rows


def api_drives(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    return dict(drives=_drive_rows(bool((body or {}).get("all") or q.get("all"))), open=[ob.info() for ob in B.OPEN.values()],
                usb_readonly=protect.usb_write_policy())


def api_disk_events(h, q, body):
    _sess(h, q)
    t = float(q.get("since") or 0)
    with _ev_lock:
        return [e for e in EVENTS if e["t"] > t]


def api_drive_usage(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    d = D.find(body.get("id"))
    if not d:
        raise BizError("找不到這個行動碟")
    return finder.usage_by_kind(d["root"])


def api_drive_trust(h, q, body):
    a = _sess(h, q)
    a.need("PROT", 2)
    s = body.get("serial") or ""
    d = next((x for x in D.list_drives(True) if x["serial"] == s), None)
    if d:
        _upsert(d) if not _known(s) else None
    if not _known(s):
        raise BizError("找不到這個行動碟的紀錄")
    _db().exec("UPDATE ud_drive SET trusted=%s, note=%s WHERE serial=%s",
               (int(body.get("trusted") or 0), (body.get("note") or "")[:200], s))
    a.log("drive_trust", s, "trusted=%s" % body.get("trusted"))
    return {}


def api_drive_known(h, q, body):
    a = _sess(h, q)
    a.need("PROT", 1)
    rows = _db().rows("SELECT * FROM ud_drive ORDER BY last_seen DESC")
    return [_ts(r, "first_seen", "last_seen") for r in rows]


def api_drive_forget(h, q, body):
    a = _sess(h, q)
    a.need("PROT", 2)
    _db().exec("DELETE FROM ud_drive WHERE serial=%s", (body.get("serial"),))
    return {}


def api_drive_log(h, q, body):
    a = _sess(h, q)
    a.need("PROT", 1)
    p = dict(q, **(body or {}))
    where, args = [], []
    if p.get("serial"):
        where.append("serial=%s")
        args.append(p["serial"])
    if p.get("event"):
        where.append("event=%s")
        args.append(p["event"])
    rows = _db().rows("SELECT * FROM ud_drive_log %s ORDER BY id DESC LIMIT %d"
                      % ("WHERE " + " AND ".join(where) if where else "", min(1000, int(p.get("limit") or 300))), args)
    return [_ts(r, "at") for r in rows]


def api_activity(h, q, body):
    a = _sess(h, q)
    a.need("PROT", 1)
    p = dict(q, **(body or {}))
    args = []
    w = ""
    if p.get("serial"):
        w = "WHERE serial=%s"
        args.append(p["serial"])
    rows = _db().rows("SELECT * FROM ud_activity %s ORDER BY id DESC LIMIT %d" % (w, min(2000, int(p.get("limit") or 300))), args)
    return [_ts(r, "at") for r in rows]


def api_drive_eject(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    d = D.find(body.get("id"))
    if not d:
        raise BizError("找不到這個行動碟")
    for ob in list(B.OPEN.values()):
        if os.path.normcase(ob.folder).startswith(os.path.normcase(d["root"])):
            B.close_box(ob.id)
            _unlog(a, ob.id, ob.h["name"], "lock", detail="退出前自動鎖上")
    if WATCH["act"]:
        WATCH["act"].unwatch(d["id"])
    try:
        r = D.eject(d["id"])
    except RuntimeError as e:
        raise BizError(str(e))
    dlog(d["serial"], d["label"], "eject", "info", r["msg"], a.uid)
    return r


def api_drive_label(h, q, body):
    """改磁碟區名稱（不用格式化）。"""
    a = _sess(h, q)
    a.need("DRV", 2)
    d = D.find(body.get("id"))
    if not d:
        raise BizError("找不到這個行動碟")
    lab = (body.get("label") or "").strip()[:32]
    if d["virtual"]:
        D.set_virtual(d["id"], label=lab)
    elif os.name == "nt":
        import ctypes
        if not ctypes.windll.kernel32.SetVolumeLabelW(d["root"], lab):
            raise BizError("無法修改名稱（FAT32 最多 11 個英數字；或需要系統管理員權限）")
    elif sys.platform == "darwin":
        r = subprocess.run(["diskutil", "rename", d.get("device") or d["root"], lab or "UNTITLED"], capture_output=True, text=True)
        if r.returncode != 0:
            raise BizError("無法修改名稱：" + (r.stderr or r.stdout).strip()[-200:])
        D._MAC_INFO.clear()
    dlog(d["serial"], lab, "label", "info", "名稱 %s → %s" % (d["label"], lab), a.uid)
    return {}


# ================================================================== 檔案總管
def _attrs(p):
    a = protect._attrs(p)
    return dict(hidden=bool(a & 2), system=bool(a & 4), readonly=bool(a & 1))


def api_ex_list(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    p = body.get("path") or ""
    hidden = bool(body.get("hidden"))
    if not os.path.isdir(p):
        raise BizError("找不到資料夾：%s" % p)
    try:
        names = os.listdir(p)
    except PermissionError:
        raise BizError("沒有權限開啟這個資料夾")
    from . import engine as E
    items = []
    n_hidden = 0
    for n in names:
        fp = os.path.join(p, n)
        try:
            st = os.stat(fp)
        except OSError:
            continue
        at = _attrs(fp)
        if n.startswith((".zms", ".zc-")) or n.lower() in ("system volume information", "$recycle.bin"):
            continue
        if at["hidden"] and not hidden:
            n_hidden += 1
            continue
        isdir = os.path.isdir(fp)
        box = isdir and B.is_box(fp)
        items.append(dict(name=n, path=fp, type="box" if box else "dir" if isdir else ("archive" if E.is_archive_name(n) else "file"),
                          size=0 if isdir else st.st_size, mtime=time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
                          ext=os.path.splitext(n)[1].lower() if not isdir else "", **at))
    items.sort(key=lambda x: (x["type"] not in ("dir", "box"), x["name"].lower()))
    d = D.drive_of_path(p)
    parent = os.path.dirname(p.rstrip("\\/"))
    if d and os.path.normcase(p.rstrip("\\/")) == os.path.normcase(d["root"].rstrip("\\/")):
        parent = ""
    if parent == p:
        parent = ""
    return dict(path=p, parent=parent, items=items, hidden_count=n_hidden, drive=d)


def _guard_path(p):
    if not p or not os.path.exists(p):
        raise BizError("找不到：%s" % p)
    norm = os.path.normcase(os.path.abspath(p))
    sysroot = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows"))
    if norm.startswith(sysroot) or norm.rstrip("\\") in (os.path.normcase(os.environ.get("SystemDrive", "C:")),):
        raise BizError("為了安全，不能修改系統資料夾")
    d = D.drive_of_path(p)
    if d and os.path.normcase(p.rstrip("\\/")) == os.path.normcase(d["root"].rstrip("\\/")):
        raise BizError("不能刪除或改名整個磁碟")


def api_ex_mkdir(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    p = os.path.join(body.get("path") or "", renamer._clean(body.get("name") or "新資料夾"))
    if os.path.exists(p):
        raise BizError("已經有同名的資料夾")
    os.makedirs(p)
    return dict(path=p)


def api_ex_rename(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 2)
    p = body.get("path") or ""
    _guard_path(p)
    new = renamer._clean(body.get("name") or "")
    if not new:
        raise BizError("名稱不能空白")
    np = os.path.join(os.path.dirname(p.rstrip("\\/")), new)
    if os.path.exists(np) and os.path.normcase(np) != os.path.normcase(p):
        raise BizError("已經有同名的檔案")
    os.rename(p, np)
    a.log("ex_rename", os.path.basename(p), new)
    return dict(path=np)


def _recycle(paths):
    """丟到資源回收筒（Windows）；行動碟沒有資源回收筒 → 直接刪除。"""
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p),
                    ("lpszProgressTitle", wintypes.LPCWSTR)]
    op = SHFILEOPSTRUCTW(None, 3, "\0".join(paths) + "\0\0", None, 0x40 | 0x10 | 0x400 | 0x4, False, None, None)
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0


def api_ex_delete(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 2)
    paths = body.get("paths") or []
    for p in paths:
        _guard_path(p)
        if os.path.isdir(p) and B.is_box(p):
            raise BizError("「%s」是加密保險箱，請到保險箱頁面刪除" % os.path.basename(p))
    d = D.drive_of_path(paths[0]) if paths else None
    removable = d and (d["usb"] or d["virtual"])
    if os.name == "nt" and not removable:
        _recycle(paths)
        how = "已移到資源回收筒"
    else:
        for p in paths:
            protect._set_attrs(p, 0x80)
            if os.path.isdir(p):
                for dp, dn, fn in os.walk(p):
                    for x in dn + fn:
                        protect._set_attrs(os.path.join(dp, x), 0x80)
                shutil.rmtree(p)
            else:
                os.remove(p)
        how = "已刪除（行動碟沒有資源回收筒）"
    a.log("ex_delete", "%d 項" % len(paths), "；".join(paths)[:900])
    return dict(n=len(paths), msg=how)


def api_ex_open(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    p = body.get("path") or ""
    ext = os.path.splitext(p)[1].lower()
    from . import scanner as S
    if ext in S.EXEC_EXT and not body.get("force"):
        d = D.drive_of_path(p)
        if d and (d["usb"] or d["virtual"]):
            raise BizError("NEED_CONFIRM:這是行動碟上的程式（%s）。行動碟上的程式常是病毒，確定要執行嗎？建議先掃毒。" % ext)
    _open_native(p)
    return {}


def _open_native(p):
    if os.name == "nt":
        os.startfile(p)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])


def api_ex_props(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    p = body.get("path") or ""
    st = os.stat(p)
    out = dict(path=p, name=os.path.basename(p), size=st.st_size, mtime=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
               ctime=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_ctime)), **_attrs(p))
    if os.path.isdir(p):
        n, s = 0, 0
        for dp, dn, fn in os.walk(p):
            for f in fn:
                n += 1
                try:
                    s += os.path.getsize(os.path.join(dp, f))
                except OSError:
                    pass
        out.update(files=n, size=s)
    elif p.lower().endswith(".lnk"):
        out["target"] = protect.lnk_target(p)
    return out


def api_ex_attr(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 2)
    for p in body.get("paths") or []:
        at = protect._attrs(p)
        for k, bit in (("hidden", 2), ("readonly", 1)):
            if k in body:
                at = at | bit if body[k] else at & ~bit
        protect._set_attrs(p, at or 0x80)
    return {}


def api_ex_copy(h, q, body):
    """複製／搬移（背景任務）：{sources, dest, move, conflict: rename/skip/overwrite}"""
    from .jobs import MANAGER
    a = _sess(h, q)
    a.need("DRV", 2 if body.get("move") else 1)
    if not body.get("sources") or not os.path.isdir(body.get("dest") or ""):
        raise BizError("請選擇來源與目的資料夾")
    return dict(id=MANAGER.submit(a, "copy", dict(sources=body["sources"], dest=body["dest"], move=bool(body.get("move")),
                                                 conflict=body.get("conflict") or "rename", scan=body.get("scan", True))))


# ================================================================== 搜尋
def api_find(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    roots = [r for r in body.get("roots") or [] if os.path.isdir(r)]
    if not roots:
        raise BizError("請選擇要搜尋的行動碟或資料夾")
    mode = body.get("mode") or "text"
    try:
        if mode == "dupes":
            return dict(groups=finder.duplicates(roots))
        if mode == "big":
            return dict(rows=finder.big_files(roots))
        mb = lambda k: int(float(body.get(k) or 0) * 1024 * 1024)  # noqa: E731
        return finder.search(roots, body.get("q") or "", body.get("match") or "text", body.get("content") or "",
                             body.get("kind") or "", mb("min_mb"), mb("max_mb"), body.get("after") or "", body.get("before") or "",
                             body.get("in_archives", True), True, int(body.get("limit") or 2000))
    except ValueError as e:
        raise BizError(str(e))


# ================================================================== 批次改名
def _rename_files(body):
    files = list(body.get("files") or [])
    folder = body.get("folder") or ""
    if folder and not files:
        if not os.path.isdir(folder):
            raise BizError("找不到資料夾")
        want = (body.get("filter") or "").strip().lower()
        import fnmatch
        for dp, dn, fn in os.walk(folder):
            dn[:] = [x for x in dn if not x.startswith(".zms") and not B.is_box(os.path.join(dp, x))]
            for f in fn:
                if f.startswith(".zms") or (want and not any(fnmatch.fnmatch(f.lower(), w) for w in want.split())):
                    continue
                files.append(os.path.join(dp, f))
            if not body.get("recursive"):
                break
    return files


def api_rename_preview(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    files = _rename_files(body)
    if len(files) > 20000:
        raise BizError("檔案太多（%d 個），請縮小範圍" % len(files))
    try:
        rows = renamer.preview(files, body.get("rules") or [], body.get("sort") or "name")
    except ValueError as e:
        raise BizError(str(e))
    return dict(rows=rows, changed=sum(r["status"] == "ok" for r in rows), bad=sum(r["status"] == "bad" for r in rows))


def api_rename_apply(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 2)
    files = _rename_files(body)
    try:
        rows = renamer.preview(files, body.get("rules") or [], body.get("sort") or "name")
        done = renamer.execute(rows)
    except ValueError as e:
        raise BizError(str(e))
    folder = body.get("folder") or (os.path.dirname(files[0]) if files else "")
    rid = _db().exec("INSERT INTO ud_rename (uid, folder, cnt, rules, pairs) VALUES (%s,%s,%s,%s,%s)",
                     (a.uid, folder[:500], len(done), json.dumps(body.get("rules") or [], ensure_ascii=False),
                      json.dumps(done, ensure_ascii=False)))
    a.log("rename_batch", folder[-80:], "%d 個" % len(done))
    return dict(n=len(done), id=rid)


def api_rename_history(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    rows = _db().rows("SELECT id, at, uid, folder, cnt, rules, undone FROM ud_rename ORDER BY id DESC LIMIT 100")
    for r in rows:
        _ts(r, "at")
        r["rules"] = json.loads(r["rules"] or "[]")
    return rows


def api_rename_undo(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 2)
    r = _db().row("SELECT * FROM ud_rename WHERE id=%s", (body.get("id"),))
    if not r or r["undone"]:
        raise BizError("找不到這一批，或已經復原過")
    try:
        done = renamer.undo(json.loads(r["pairs"]))
    except ValueError as e:
        raise BizError(str(e))
    _db().exec("UPDATE ud_rename SET undone=1 WHERE id=%s", (r["id"],))
    a.log("rename_undo", str(r["id"]), "%d 個" % len(done))
    return dict(n=len(done))


# ================================================================== 防駭保護
def api_prot_check(h, q, body):
    a = _sess(h, q)
    a.need("PROT", 1)
    root = body.get("root") or ""
    if not os.path.isdir(root):
        raise BizError("找不到行動碟")
    f = protect.check(root, deep=body.get("deep", True))
    d = D.drive_of_path(root) or {}
    lvl = "danger" if any(x["level"] == "danger" for x in f) else "warn" if any(x["level"] == "warn" for x in f) else "clean"
    if d.get("serial"):
        _db().exec("UPDATE ud_drive SET last_check=%s WHERE serial=%s", (lvl, d["serial"]))
    dlog(d.get("serial"), d.get("label"), "check", lvl, "防駭檢查：%d 個問題" % len(f), a.uid)
    return dict(findings=f, level=lvl, immunized=protect.immunized(root), readonly=protect.volume_readonly(root))


def api_prot_fix(h, q, body):
    a = _sess(h, q)
    a.need("PROT", 2)
    res = protect.fix(body.get("items") or [])
    root = body.get("root") or ""
    d = D.drive_of_path(root) if root else {}
    dlog((d or {}).get("serial"), (d or {}).get("label"), "fix", "info",
         "修復 %d 項：%s" % (len(res), "；".join("%s %s" % (os.path.basename(x["path"]), x["msg"]) for x in res))[:3000], a.uid)
    return dict(done=res)


def api_prot_immunize(h, q, body):
    a = _sess(h, q)
    a.need("PROT", 2)
    try:
        p = protect.immunize(body.get("root") or "")
    except (RuntimeError, OSError) as e:
        raise BizError(str(e))
    d = D.drive_of_path(p) or {}
    dlog(d.get("serial"), d.get("label"), "immunize", "info", "建立 autorun 免疫資料夾", a.uid)
    return dict(path=p)


def api_prot_readonly(h, q, body):
    """單一行動碟唯讀（需要系統管理員）。"""
    a = _sess(h, q)
    a.need("PROT", 2)
    d = D.find(body.get("id"))
    if not d:
        raise BizError("找不到這個行動碟")
    on = bool(body.get("on"))
    if d["virtual"]:
        root = d["root"].rstrip("\\/")
        for dp, dn, fn in os.walk(root):
            for x in fn:
                if x != ".zms-virtual.json":
                    p = os.path.join(dp, x)
                    at = protect._attrs(p)
                    protect._set_attrs(p, (at | 1) if on else (at & ~1) or 0x80)
        D.set_virtual(d["id"], readonly=on)
        msg = "虛擬行動碟的檔案已%s唯讀（模擬）" % ("設為" if on else "取消")
    else:
        try:
            protect.set_volume_readonly(d.get("device") if sys.platform == "darwin" else d["letter"], on)
        except RuntimeError as e:
            raise BizError(str(e))
        msg = ("「%s」已%s唯讀（拔掉再插回會恢復可寫入）" % (d["label"], "重新掛載成" if on else "取消")) if sys.platform == "darwin" \
            else "%s: 已%s唯讀保護" % (d["letter"], "開啟" if on else "關閉")
        D._MAC_INFO.clear()
    dlog(d["serial"], d["label"], "readonly", "info", msg, a.uid)
    return dict(msg=msg)


def api_prot_policy(h, q, body):
    """這台電腦所有 USB 儲存裝置唯讀（系統政策，需要系統管理員）。"""
    a = _sess(h, q)
    if "usb_readonly" in (body or {}):
        a.need("PROT", 2)
        try:
            v = protect.set_usb_write_policy(bool(body["usb_readonly"]))
        except RuntimeError as e:
            raise BizError(str(e))
        a.log("usb_readonly", "", str(v))
    o = a.options()
    return dict(usb_readonly=protect.usb_write_policy(),
                options={k: o.get(k) for k in ("insert_check", "insert_scan", "insert_open", "alert_unknown", "auto_immunize",
                                               "activity_monitor", "box_prompt", "show_hidden")},
                can_edit=a.can("PROT", 2))


def api_prot_options(h, q, body):
    a = _sess(h, q)
    a.need("PROT", 2)
    keys = ("insert_check", "insert_scan", "insert_open", "alert_unknown", "auto_immunize", "activity_monitor", "box_prompt",
            "show_hidden")
    patch = {k: bool(body[k]) for k in keys if k in body}
    o = a.options()
    o.update(patch)
    a.db.exec("UPDATE sys_company SET options=%s WHERE id=1", (json.dumps(o, ensure_ascii=False),))
    a.log("prot_options", "", json.dumps(patch, ensure_ascii=False))
    return {}


# ================================================================== 加密保險箱
def _unlog(a, box_id, name, how, phone="", ok=1, detail=""):
    try:
        _db().exec("INSERT INTO ud_unlock_log (uid, box_id, box_name, how, phone, ok, detail) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                   (a.uid if a else "", box_id, (name or "")[:80], how, (phone or "")[:80], int(bool(ok)), (detail or "")[:1000]))
    except Exception:
        pass


def _box_db(info, a=None, opened=False):
    d = D.drive_of_path(info["path"]) or {}
    _db().exec("INSERT INTO ud_box (box_id, name, serial, path, alg, owner) VALUES (%s,%s,%s,%s,%s,%s) "
               "ON DUPLICATE KEY UPDATE name=VALUES(name), serial=VALUES(serial), path=VALUES(path)",
               (info["id"], info["name"][:80], d.get("serial", ""), info["path"][:500], info["alg"], a.uid if a else ""))
    if opened:
        _db().exec("UPDATE ud_box SET open_count=open_count+1, last_open=NOW() WHERE box_id=%s", (info["id"],))


def api_box_list(h, q, body):
    a = _sess(h, q)
    a.need("BOX", 1)
    out = []
    seen = set()
    for d in D.list_drives():
        if d.get("empty"):
            continue
        for p in B.find_boxes(d["root"], depth=2):
            try:
                info = B.public_info(p)
            except B.BoxError:
                continue
            info["drive"] = _dname(d)
            info["drive_id"] = d["id"]
            out.append(info)
            seen.add(info["id"])
    for p in (body or {}).get("extra") or []:
        if B.is_box(p):
            info = B.public_info(p)
            if info["id"] not in seen:
                out.append(info)
    known = _db().rows("SELECT box_id, name, path, open_count, last_open FROM ud_box ORDER BY last_open DESC")
    for k in known:
        _ts(k, "last_open")
        k["here"] = k["box_id"] in seen
    return dict(boxes=out, open=[ob.info() for ob in B.OPEN.values()], known=known, algs=B.ALGS)


def api_box_create(h, q, body):
    a = _sess(h, q)
    a.need("BOX", 2)
    parent = body.get("parent") or ""
    if not os.path.isdir(parent):
        raise BizError("請選擇要放保險箱的行動碟")
    name = renamer._clean(body.get("name") or "我的保險箱")
    folder = os.path.join(parent, body.get("folder") or "資料助秘保險箱")
    if os.path.exists(folder):
        folder = folder + "-" + time.strftime("%H%M%S")
    try:
        r = B.create(folder, name, body.get("password") or "", body.get("alg") or "aes256", bool(body.get("require_phone")))
    except B.BoxError as e:
        raise BizError(str(e))
    _box_db(r["info"], a)
    _unlog(a, r["info"]["id"], name, "create", detail="建立於 %s，%s" % (folder, B.ALGS[r["info"]["alg"]]))
    return dict(info=r["info"], recovery=r["recovery"])


def _open(a, path, how, phone_name="", **keys):
    from .jobs import MANAGER  # noqa: F401
    try:
        ob = B.open_box(path, how, map_letter=True, **keys)
    except B.BoxError as e:
        try:
            info = B.public_info(path)
            _unlog(a, info["id"], info["name"], how, phone_name, 0, str(e))
        except Exception:
            pass
        raise BizError(str(e))
    info = B.public_info(path)
    _box_db(info, a, opened=True)
    _unlog(a, ob.id, info["name"], how, phone_name, 1, "對應到 %s:" % ob.letter if ob.letter else "")
    push("box_open", box=ob.info())
    return dict(box=ob.info(), info=info)


def api_box_unlock(h, q, body):
    a = _sess(h, q)
    a.need("BOX", 1)
    path = body.get("path") or ""
    if body.get("recovery"):
        return _open(a, path, "recovery", recovery=body["recovery"])
    return _open(a, path, "password", password=body.get("password") or "")


def api_box_unlock_phone(h, q, body):
    """手機通過 Face ID／臉部解鎖後交出的鑰匙（經畫面轉來）。"""
    a = _sess(h, q)
    a.need("BOX", 1)
    path = body.get("path") or ""
    if not path:
        bid = body.get("box_id")
        path = next((p for d in D.list_drives() if not d.get("empty") for p in B.find_boxes(d["root"], 2)
                     if B.read_header(p)["id"] == bid), "")
    if not path:
        raise BizError("找不到這個保險箱（行動碟插著嗎？）")
    try:
        sec = base64.b64decode(body.get("secret") or "")
    except Exception:
        raise BizError("手機鑰匙格式不正確")
    return _open(a, path, "phone", body.get("phone_name") or "", phone_id=body.get("phone_id"), phone_secret=sec)


def api_box_lock(h, q, body):
    a = _sess(h, q)
    a.need("BOX", 1)
    bid = body.get("id")
    ob = B.OPEN.get(bid)
    if not ob:
        return dict(msg="保險箱已經是鎖上的")
    name = ob.h["name"]
    try:
        r = B.close_box(bid, force=bool(body.get("force")))
    except B.BoxError as e:
        raise BizError(str(e))
    _unlog(a, bid, name, "lock", detail="寫回：新增 %d、修改 %d、刪除 %d" % (r.get("added", 0), r.get("modified", 0), r.get("removed", 0)))
    push("box_lock", box_id=bid)
    return dict(result=r)


def api_box_sync(h, q, body):
    a = _sess(h, q)
    ob = B.OPEN.get(body.get("id"))
    if not ob:
        raise BizError("保險箱沒有開著")
    try:
        return ob.sync()
    except B.BoxError as e:
        raise BizError(str(e))


def api_box_browse(h, q, body):
    a = _sess(h, q)
    ob = B.OPEN.get(body.get("id"))
    if not ob:
        raise BizError("保險箱沒有開著")
    if sys.platform == "darwin":
        _open_native(ob.work)                     # Mac 沒有磁碟機代號：直接在 Finder 打開解鎖後的資料夾
    else:
        _srv().STATE["native"] and _srv().STATE["native"].reveal(ob.work if not ob.letter else ob.letter + ":\\")
    return {}


def _ob(body, lvl=2, a=None):
    ob = B.OPEN.get(body.get("id"))
    if not ob:
        raise BizError("請先解鎖保險箱，才能變更設定")
    return ob


def api_box_pair_begin(h, q, body):
    """開始配對手機：產生 32 位元組的手機鑰匙（只在記憶體，交給手機後就丟掉）。"""
    a = _sess(h, q)
    a.need("BOX", 2)
    ob = _ob(body)
    token = secrets.token_urlsafe(12)
    sec = os.urandom(32)
    now = time.time()
    for k in [k for k, v in PAIR.items() if v["exp"] < now]:
        PAIR.pop(k, None)
    PAIR[token] = dict(box_id=ob.id, secret=sec, exp=now + 600)
    return dict(token=token, secret=base64.b64encode(sec).decode(), box_id=ob.id, box_name=ob.h["name"],
                fingerprint=B.fingerprint(sec))


def api_box_pair_finish(h, q, body):
    a = _sess(h, q)
    a.need("BOX", 2)
    p = PAIR.pop(body.get("token") or "", None)
    if not p or p["exp"] < time.time():
        raise BizError("配對逾時，請重新開始")
    ob = B.OPEN.get(p["box_id"])
    if not ob:
        raise BizError("保險箱已經鎖上了，請重新解鎖後再配對")
    pid = (body.get("phone_id") or "")[:40] or secrets.token_hex(6)
    name = (body.get("phone_name") or "我的手機")[:60]
    ob.add_phone(pid, name, p["secret"], body.get("verify") or "")
    _unlog(a, ob.id, ob.h["name"], "pair", name, 1, "%s，驗證方式：%s" % (body.get("platform") or "", body.get("verify") or ""))
    return dict(info=B.public_info(ob.folder))


def api_box_phone_remove(h, q, body):
    a = _sess(h, q)
    a.need("BOX", 2)
    ob = _ob(body)
    name = next((s.get("name") for s in ob.h["slots"] if s.get("phone_id") == body.get("phone_id")), "")
    ob.remove_phone(body.get("phone_id"))
    _unlog(a, ob.id, ob.h["name"], "revoke", name, 1, "撤銷手機")
    return dict(info=B.public_info(ob.folder))


def api_box_set(h, q, body):
    a = _sess(h, q)
    a.need("BOX", 2)
    ob = _ob(body)
    try:
        if "password" in body:
            ob.set_password(body.get("password") or "")
        if "require_phone" in body:
            ob.set_require_phone(bool(body["require_phone"]))
    except B.BoxError as e:
        raise BizError(str(e))
    a.log("box_set", ob.id, json.dumps({k: (k != "password" and body[k]) or "***" for k in body if k != "id"}, ensure_ascii=False))
    return dict(info=B.public_info(ob.folder))


def api_box_recovery(h, q, body):
    a = _sess(h, q)
    a.need("BOX", 2)
    ob = _ob(body)
    code = ob.new_recovery()
    _unlog(a, ob.id, ob.h["name"], "recovery", detail="產生新的復原碼（舊的作廢）")
    return dict(recovery=code)


def api_box_log(h, q, body):
    a = _sess(h, q)
    a.need("BOX", 1)
    rows = _db().rows("SELECT * FROM ud_unlock_log ORDER BY id DESC LIMIT 300")
    return [_ts(r, "at") for r in rows]


def api_qr(h, q, body):
    """產生 QR 碼（SVG）：配對、解鎖用的網址。"""
    _sess(h, q)
    import io
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(body.get("text") or "", image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return dict(svg=buf.getvalue().decode("utf-8"))


# ================================================================== 格式化
def api_fmt_options(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 2)
    return dict(fs=formatter.options(), drives=[d for d in _drive_rows() if not d.get("empty")])


def api_fmt_check(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 2)
    try:
        d, lab, boxes = formatter.check(body.get("id"), body.get("fs"), body.get("label"), body.get("unit") or "預設")
    except RuntimeError as e:
        raise BizError(str(e))
    n = 0
    if os.path.isdir(d["root"]):
        for dp, dn, fn in os.walk(d["root"]):
            n += len(fn)
            if n > 100000:
                break
    return dict(drive=d, files=n, boxes=[B.public_info(p) for p in boxes])


def api_fmt_run(h, q, body):
    from .jobs import MANAGER
    a = _sess(h, q)
    a.need("DRV", 2)
    try:
        d, lab, boxes = formatter.check(body.get("id"), body.get("fs"), body.get("label"), body.get("unit") or "預設")
    except RuntimeError as e:
        raise BizError(str(e))
    if str(body.get("confirm_letter") or "").strip().upper().rstrip(":") != d["letter"].upper():
        raise BizError("確認用的磁碟機代號不正確，沒有格式化")
    spec = dict(id=d["id"], fs=body["fs"], label=lab, unit=body.get("unit") or "預設", quick=body.get("quick", True),
                confirm_letter=body.get("confirm_letter"), title="格式化 %s → %s" % (_dname(d), body["fs"]))
    return dict(id=MANAGER.submit(a, "format", spec))


# ================================================================== 背景任務：複製、格式化
def run_copy(ctx, spec):
    from . import engine as E
    from . import scanner as S
    srcs, dest, move = spec["sources"], spec["dest"], spec.get("move")
    files = []
    for s in srcs:
        if os.path.isdir(s):
            for dp, dn, fn in os.walk(s):
                for f in fn:
                    files.append((os.path.join(dp, f), os.path.join(dest, os.path.basename(s.rstrip("\\/")),
                                                                    os.path.relpath(os.path.join(dp, f), s))))
        elif os.path.isfile(s):
            files.append((s, os.path.join(dest, os.path.basename(s))))
    if not files and not any(os.path.isdir(s) for s in srcs):
        raise BizError("找不到要複製的檔案（可能已經被移走或行動碟拔掉了）")
    if spec.get("scan", True) and ctx.b.options().get("scan_before_compress", True):
        res = S.scan(srcs, tuple(ctx.b.options().get("engines") or ()), phase="manual")
        ctx.b.scan_log("manual", "複製前檢查：" + "；".join(srcs)[:400], res, ctx.job_id)
        if res["status"] == "infected":
            raise BizError("要複製的檔案裡發現病毒或木馬（%s），已停止" % "、".join(t["name"] for t in res["threats"][:3]))
    total = sum(os.path.getsize(f) for f, _ in files if os.path.isfile(f)) or 1
    done_b, n_ok, n_skip = 0, 0, 0
    for src, dst in files:
        if ctx.cancel.is_set():
            raise E.Cancelled()
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst):
            c = spec.get("conflict", "rename")
            if c == "skip":
                n_skip += 1
                done_b += os.path.getsize(src)
                continue
            if c == "rename":
                dst = E.unique_path(dst)
        sz = os.path.getsize(src)
        with open(src, "rb") as r, open(dst + ".zms-part", "wb") as w:
            while True:
                if ctx.cancel.is_set():
                    w.close()
                    os.remove(dst + ".zms-part")
                    raise E.Cancelled()
                c = r.read(4 * 1024 * 1024)
                if not c:
                    break
                w.write(c)
                done_b += len(c)
                ctx.progress(done_b, total, os.path.basename(src))
        os.replace(dst + ".zms-part", dst)
        shutil.copystat(src, dst)
        n_ok += 1
        if move:
            os.remove(src)
    if move:
        for s in srcs:
            if os.path.isdir(s):
                shutil.rmtree(s, ignore_errors=True)
    return ("%s %d 個檔案" % ("搬移" if move else "複製", n_ok) + ("，略過同名 %d 個" % n_skip if n_skip else ""),
            dict(dest=dest, count=n_ok, skipped=n_skip))


def run_format(ctx, spec):
    d = D.find(spec["id"]) or {}
    try:
        r = formatter.run(spec["id"], spec["fs"], spec["label"], spec.get("unit") or "預設", spec.get("quick", True),
                          spec.get("confirm_letter"), None, ctx.progress)
    except RuntimeError as e:
        dlog(d.get("serial"), d.get("label"), "format", "warn", "格式化失敗：%s" % e, ctx.b.uid)
        raise BizError(str(e))
    dlog(d.get("serial"), d.get("label"), "format", "info", r["msg"], ctx.b.uid)
    return r["msg"], r


def register_jobs():
    from . import jobs
    jobs.RUNNERS.update(copy=run_copy, format=run_format)
    jobs.KIND_NAMES.update(copy="複製／搬移", format="格式化")
    jobs.NEED.update(copy=("DRV", 1), format=("DRV", 2))


ROUTES = {n[4:]: f for n, f in list(globals().items()) if n.startswith("api_") and callable(f)}
GET_OK = {"drives", "disk_events", "drive_known", "drive_log", "activity", "rename_history", "box_log", "fmt_options"}


def api_vdrive_insert(h, q, body):
    """虛擬行動碟：重新插入（已退出的）。"""
    a = _sess(h, q)
    a.need("DRV", 1)
    return dict(n=D.reinsert_virtual(body.get("id")))


def api_vdrives(h, q, body):
    a = _sess(h, q)
    a.need("DRV", 1)
    return D.all_virtual()


ROUTES["vdrive_insert"] = api_vdrive_insert
ROUTES["vdrives"] = api_vdrives
GET_OK.add("vdrives")
