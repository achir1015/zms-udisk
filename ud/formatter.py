"""行動碟格式化：選檔案系統（FAT32／exFAT／NTFS）、磁碟區名稱、配置單位大小、快速或完整格式化。

安全規則（不能被畫面繞過）：
* 只能格式化「USB／可移除」的行動碟；系統磁碟、內接硬碟一律拒絕
* 呼叫前要輸入磁碟機代號與目前的磁碟區名稱確認；有保險箱或開著的保險箱會先擋下
* 真的格式化要系統管理員權限：會跳出 Windows 的「使用者帳戶控制」由使用者自己按「是」
* 虛擬行動碟：只清空那個練習資料夾、改名稱與檔案系統標記（模擬，完全不碰真的磁碟）
"""
import os
import shutil
import subprocess
import sys

from . import drives, protect, safebox

FS = {
    "exFAT": dict(name="exFAT（建議）", desc="Windows、Mac、手機、相機都能讀寫，單一檔案可超過 4 GB", max_gb=0,
                  units=["預設", "32K", "64K", "128K", "256K", "512K", "1M"]),
    "FAT32": dict(name="FAT32（最相容）", desc="老電腦、車用音響、電視都讀得到；單一檔案不能超過 4 GB；Windows 只能格式化 32 GB 以下",
                  max_gb=32, units=["預設", "4K", "8K", "16K", "32K"]),
    "NTFS": dict(name="NTFS（Windows 專用）", desc="支援權限、大檔案、較不怕斷電；Mac 只能讀不能寫", max_gb=0,
                 units=["預設", "4K", "8K", "16K", "32K", "64K"]),
}
UNIT_BYTES = {"4K": 4096, "8K": 8192, "16K": 16384, "32K": 32768, "64K": 65536, "128K": 131072, "256K": 262144,
              "512K": 524288, "1M": 1048576}


MAC_FS = {
    "exFAT": dict(FS["exFAT"], units=["預設"], dk="ExFAT"),
    "FAT32": dict(FS["FAT32"], desc="老電腦、車用音響、電視都讀得到；單一檔案不能超過 4 GB", max_gb=0, units=["預設"], dk="MS-DOS FAT32"),
    "APFS": dict(name="APFS（Mac 專用）", desc="新版 macOS 的格式，速度快、支援加密快照；Windows 讀不到", max_gb=0, units=["預設"], dk="APFS"),
    "HFS+": dict(name="Mac OS 擴充格式", desc="舊版 Mac 與 Time Machine 備份用；Windows 讀不到", max_gb=0, units=["預設"], dk="JHFS+"),
}
IS_MAC = sys.platform == "darwin"


def options():
    return MAC_FS if IS_MAC else FS


def check(drive_id, fs, label, unit):
    d = drives.find(drive_id)
    if not d:
        raise RuntimeError("找不到這個行動碟（已經拔掉了？）")
    if d["system"] or not d["usb"]:
        raise RuntimeError("為了安全，只能格式化 USB 行動碟或記憶卡，不能格式化電腦的系統或內接硬碟")
    table = options()
    if fs not in table and not (d["virtual"] and fs in FS):
        raise RuntimeError("不支援的檔案系統" + ("（Mac 不能格式化成 NTFS）" if IS_MAC and fs == "NTFS" else ""))
    table = table if fs in table else FS
    if unit not in table[fs]["units"]:
        raise RuntimeError("這個檔案系統不能用 %s 的配置單位" % unit)
    if table[fs]["max_gb"] and d["total"] > table[fs]["max_gb"] * 1024 ** 3 and not d["virtual"]:
        raise RuntimeError("Windows 內建工具不能把超過 32 GB 的行動碟格式化成 FAT32，請改選 exFAT")
    lab = (label or "").strip()
    limit = 11 if fs == "FAT32" else 32
    if len(lab.encode("utf-16-le")) // 2 > limit:
        raise RuntimeError("%s 的磁碟區名稱最多 %d 個字" % (fs, limit))
    if fs == "FAT32" and any(ord(c) > 127 for c in lab) and not d["virtual"]:
        raise RuntimeError("FAT32 的磁碟區名稱建議只用英文與數字（中文在部分裝置會變亂碼），請改用英文或改選 exFAT")
    for ob in safebox.OPEN.values():
        if os.path.normcase(ob.folder).startswith(os.path.normcase(d["root"])):
            raise RuntimeError("這個行動碟上有開著的保險箱「%s」，請先鎖上" % ob.h["name"])
    boxes = safebox.find_boxes(d["root"]) if os.path.isdir(d["root"]) else []
    return d, lab, boxes


def run(drive_id, fs, label, unit="預設", quick=True, confirm_letter="", confirm_label=None, progress=None):
    d, lab, boxes = check(drive_id, fs, label, unit)
    if str(confirm_letter or "").strip().upper().rstrip(":") != d["letter"].upper():
        raise RuntimeError("確認用的磁碟機代號不正確，沒有格式化")
    if confirm_label is not None and (confirm_label or "") != (d["label"] or ""):
        raise RuntimeError("確認用的目前名稱不正確，沒有格式化")
    if progress:
        progress(0, 100, "準備格式化…")
    if d["virtual"]:
        root = d["root"].rstrip("\\/")
        for n in os.listdir(root):
            if n == ".zms-virtual.json":
                continue
            p = os.path.join(root, n)
            protect._set_attrs(p, 0x80)
            if os.path.isdir(p):
                for dp, dn, fn in os.walk(p):
                    for x in dn + fn:
                        protect._set_attrs(os.path.join(dp, x), 0x80)
                shutil.rmtree(p, ignore_errors=True)
            else:
                os.remove(p)
        drives.set_virtual(d["id"], label=lab or "新增磁碟區", fs=fs)
        if progress:
            progress(100, 100, "完成")
        return dict(ok=True, msg="虛擬行動碟已格式化成 %s（模擬，只清空了練習資料夾）" % fs, boxes=len(boxes))
    if IS_MAC:
        return _mac_format(d, fs, lab, quick, progress, len(boxes))
    unit_arg = " -AllocationUnitSize %d" % UNIT_BYTES[unit] if unit in UNIT_BYTES else ""
    lab_ps = lab.replace("'", "''")
    script = ("Format-Volume -DriveLetter %s -FileSystem %s -NewFileSystemLabel '%s'%s%s -Force -Confirm:$false | Out-Null"
              % (d["letter"], fs, lab_ps, unit_arg, "" if quick else " -Full"))
    if progress:
        progress(10, 100, "請在 Windows 跳出的視窗按「是」允許格式化…")
    protect._runas_ps(script, wait=6 * 3600 if not quick else 900)
    if progress:
        progress(100, 100, "完成")
    return dict(ok=True, msg="%s: 已格式化成 %s（%s）" % (d["letter"], fs, "快速" if quick else "完整"), boxes=len(boxes))


def _mac_format(d, fs, lab, quick, progress, nboxes):
    """macOS：diskutil eraseVolume 只清除這個磁碟區（不動同一顆碟的其他分割區）。"""
    dev = d.get("device") or ""
    if not dev.startswith("disk") or d.get("system") or not d.get("usb"):
        raise RuntimeError("找不到這個行動碟的裝置代號，沒有格式化")
    name = lab or ("UNTITLED" if fs == "FAT32" else "未命名")
    if fs == "FAT32":
        name = name.upper()
    cmd = ["diskutil", "eraseVolume", MAC_FS[fs]["dk"], name, "/dev/" + dev]
    if progress:
        progress(10, 100, "格式化中（%s）…" % MAC_FS[fs]["name"])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=6 * 3600)
    if r.returncode != 0 and ("permission" in (r.stderr + r.stdout).lower() or "privilege" in (r.stderr + r.stdout).lower()):
        if progress:
            progress(15, 100, "請在 Mac 跳出的視窗輸入登入密碼允許格式化…")
        q = " ".join("'" + x.replace("'", "'\\''") + "'" for x in cmd)
        r = subprocess.run(["osascript", "-e", 'do shell script "%s" with administrator privileges' % q.replace('"', '\\"')],
                           capture_output=True, text=True, timeout=6 * 3600)
    if r.returncode != 0:
        raise RuntimeError("格式化失敗：" + ((r.stderr or r.stdout).strip().splitlines() or ["未知錯誤"])[-1])
    drives._MAC_INFO.clear()
    if progress:
        progress(100, 100, "完成")
    return dict(ok=True, msg="「%s」已格式化成 %s" % (name, MAC_FS[fs]["name"]), boxes=nboxes)
