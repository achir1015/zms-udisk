"""虛擬行動碟範例（學習與測試用）：三支虛擬行動碟＋一支虛擬手機。

VUSB1「業務資料」16 GB exFAT：文件、表格、照片（IMG_0001…）、重複檔、大檔案、壓縮檔 → 練習檔案總管、搜尋、批次改名、找重複
VUSB2「中毒的隨身碟」8 GB FAT32：模擬常見行動碟病毒（全部是無害的文字檔，不會執行任何東西）：
        autorun.inf 自動執行、捷徑病毒（真資料夾被隱藏＋同名捷徑）、根目錄腳本、偽裝副檔名、假資源回收筒 → 練習防駭檢查與修復
VUSB3「保險箱隨身碟」32 GB exFAT：已建立加密保險箱（密碼 demo1234），已配對「虛擬 iPhone」→ 練習密碼／手機人臉解鎖
"""
import datetime
import json
import os
import random
import shutil
import subprocess

from . import drives as D
from . import protect
from . import safebox as B

BOX_PW = "demo1234"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _w(p, text, enc="utf-8"):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding=enc) as f:
        f.write(text)


def _img(p, i):
    from PIL import Image, ImageDraw
    os.makedirs(os.path.dirname(p), exist_ok=True)
    rnd = random.Random(i)
    im = Image.new("RGB", (640, 420), tuple(rnd.randint(60, 220) for _ in range(3)))
    d = ImageDraw.Draw(im)
    for _ in range(6):
        x, y = rnd.randint(0, 600), rnd.randint(0, 380)
        d.ellipse([x, y, x + rnd.randint(40, 160), y + rnd.randint(40, 160)], fill=tuple(rnd.randint(0, 255) for _ in range(3)))
    im.save(p, quality=80)


def _touch(p, days_ago):
    t = (datetime.datetime.now() - datetime.timedelta(days=days_ago)).timestamp()
    os.utime(p, (t, t))


def _shortcut(lnk, target, args, icon=""):
    """建立一個「捷徑病毒」樣式的 .lnk（目標是 cmd.exe，但參數只是 echo，不會做任何事）。"""
    if os.name != "nt":
        _write_lnk(lnk, target, args, icon or "shell32.dll,3")
        return
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s'); $s.TargetPath='%s'; $s.Arguments='%s'; "
          "$s.IconLocation='%s'; $s.Save()" % (lnk.replace("'", "''"), target, args.replace("'", "''"), icon or "shell32.dll,3"))
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, timeout=30,
                   creationflags=NO_WINDOW)


def _write_lnk(lnk, target, args, icon):
    """不是 Windows 時自己寫 .lnk（Shell Link 格式：標頭＋相對路徑、參數、圖示三段 Unicode 字串）。只是文字，不會執行。"""
    import struct
    import uuid
    flags = 0x08 | 0x20 | 0x40 | 0x80              # HasRelativePath、HasArguments、HasIconLocation、IsUnicode
    head = struct.pack("<I16sIIQQQIIIHHII", 0x4C, uuid.UUID("00021401-0000-0000-C000-000000000046").bytes_le, flags,
                       0x20, 0, 0, 0, 0, 3, 7, 0, 0, 0, 0)
    body = b"".join(struct.pack("<H", len(t)) + t.encode("utf-16-le") for t in (target, args, icon))
    with open(lnk, "wb") as f:
        f.write(head + body)


def make_drive1():
    root = D.make_virtual(1, "業務資料", 16, "exFAT", "Kingston DataTraveler（虛擬）")
    _clear(root)
    docs = os.path.join(root, "文件")
    _w(os.path.join(docs, "2026年度業務計畫.txt"), "2026 年度業務計畫\n一、目標：營收成長 15%。\n二、重點客戶：台北、台中、高雄。\n三、預算：新台幣 120 萬元。\n")
    _w(os.path.join(docs, "會議紀錄_1205.txt"), "12 月 5 日業務會議\n出席：王小明、林小華\n決議：年底前完成客戶滿意度調查。\n")
    _w(os.path.join(docs, "會議紀錄_1212.txt"), "12 月 12 日業務會議\n決議：滿意度調查問卷定稿，預算 3 萬元。\n")
    _w(os.path.join(docs, "客戶名單.csv"), "客戶,城市,電話,負責人\n大同貿易,台北,02-2345-6789,王小明\n正新企業,台中,04-2233-4455,林小華\n"
       "南港實業,高雄,07-3344-5566,陳大文\n", "utf-8-sig")
    _w(os.path.join(docs, "報價單_舊版 (1).txt"), "報價單（舊版）\n品項 A：1,200 元\n品項 B：3,400 元\n")
    _w(os.path.join(docs, "報價單_舊版 (2).txt"), "報價單（舊版）\n品項 A：1,200 元\n品項 B：3,400 元\n")
    _w(os.path.join(docs, "  產品  說明　書  .txt"), "檔名有多餘的空白（練習批次改名的「去除多餘空白」）\n")
    photos = os.path.join(root, "照片", "員工旅遊")
    for i in range(1, 13):
        p = os.path.join(photos, "IMG_%04d.JPG" % (4800 + i))
        _img(p, i)
        _touch(p, 40 - i)
    shutil.copy2(os.path.join(photos, "IMG_4801.JPG"), os.path.join(root, "照片", "IMG_4801 - 複製.JPG"))
    shutil.copy2(os.path.join(photos, "IMG_4805.JPG"), os.path.join(docs, "活動照片.jpg"))
    big = os.path.join(root, "影片")
    os.makedirs(big, exist_ok=True)
    with open(os.path.join(big, "產品介紹影片.mp4"), "wb") as f:
        f.write(random.Random(9).randbytes(6 * 1024 * 1024))
    import zipfile
    os.makedirs(os.path.join(root, "備份"), exist_ok=True)
    with zipfile.ZipFile(os.path.join(root, "備份", "2025年報表.zip"), "w") as z:
        z.writestr("2025年報表/第一季.csv", "月份,營收\n1月,100\n2月,120\n3月,135\n")
        z.writestr("2025年報表/第二季.csv", "月份,營收\n4月,140\n5月,150\n6月,160\n")
    return root


def make_drive2():
    root = D.make_virtual(2, "中毒的隨身碟", 8, "FAT32", "Generic USB Flash（虛擬）")
    _clear(root)
    note = "' 資料助秘行動碟管家：練習用的假病毒（純文字），不會執行任何動作。\r\n"
    _w(os.path.join(root, "autorun.inf"), "[autorun]\r\nopen=wscript.exe 系統更新.vbs\r\nshell\\open\\command=wscript.exe 系統更新.vbs\r\n"
       "; 練習用：真的病毒會用這個檔案在插入時自動執行\r\n")
    _w(os.path.join(root, "系統更新.vbs"), note + "' 真的捷徑病毒會在這裡複製自己、把資料夾藏起來\r\n")
    hid = os.path.join(root, "我的文件")
    _w(os.path.join(hid, "畢業專題.txt"), "這是被捷徑病毒「藏起來」的真資料，修復後會重新出現。\n")
    _w(os.path.join(hid, "履歷表.txt"), "姓名：（範例）\n學歷：（範例）\n")
    _img(os.path.join(hid, "合照.jpg"), 77)
    protect._set_attrs(hid, 0x2 | 0x4)
    _shortcut(os.path.join(root, "我的文件.lnk"), r"C:\Windows\System32\cmd.exe",
              "/c echo 練習用捷徑病毒：這裡本來會執行 系統更新.vbs 再打開資料夾", "shell32.dll,3")
    _w(os.path.join(root, "照片.jpg.exe"), "練習用：偽裝成照片的程式（純文字，不是真的程式）\n")
    _w(os.path.join(root, "RECYCLER", "S-1-5-21", "svchost.exe"), "練習用：藏在假資源回收筒裡的程式（純文字）\n")
    _w(os.path.join(root, "正常的筆記.txt"), "這個檔案是正常的，修復時不會被動到。\n")
    protect._set_attrs(os.path.join(root, "系統更新.vbs"), 0x2 | 0x4)
    return root


def make_drive3():
    root = D.make_virtual(3, "保險箱隨身碟", 32, "exFAT", "SanDisk Ultra（虛擬）")
    _clear(root)
    _w(os.path.join(root, "公開資料", "公司簡介.txt"), "這個資料夾沒有加密，任何人插上都看得到。\n")
    r = B.create(os.path.join(root, "資料助秘保險箱"), "人事機密", BOX_PW, "aes256")
    ob = B.open_box(r["info"]["path"], "password", map_letter=False, password=BOX_PW)
    _w(os.path.join(ob.work, "薪資表_2026年12月.csv"), "姓名,本薪,加給\n王小明,52000,3000\n林小華,46000,2000\n", "utf-8-sig")
    _w(os.path.join(ob.work, "合約", "保密協議.txt"), "保密協議（範例）\n雙方同意對業務機密負保密義務。\n")
    _img(os.path.join(ob.work, "身分證影本（範例）.jpg"), 31)
    sec = os.urandom(32)
    ob.add_phone("vphone-demo", "虛擬 iPhone（練習用）", sec, "模擬 Face ID")
    ob.sync()
    B.close_box(ob.id)
    import base64
    return root, dict(box_id=r["info"]["id"], box_name="人事機密", phone_id="vphone-demo", phone_name="虛擬 iPhone（練習用）",
                      secret=base64.b64encode(sec).decode(), recovery=r["recovery"], path=r["info"]["path"])


def _clear(root):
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


def make_all():
    for bid in list(B.OPEN):
        B.close_box(bid, force=True)
    r1 = make_drive1()
    r2 = make_drive2()
    r3, phone = make_drive3()
    for n in (1, 2, 3):
        D.set_virtual("%s%d" % (D.VIRTUAL_PREFIX, n), ejected=False)
    return dict(drives=[r1, r2, r3], phone=phone, box_pw=BOX_PW)


def clear_all():
    for bid in list(B.OPEN):
        try:
            B.close_box(bid, force=True)
        except Exception:
            pass
    root = D.virtual_root()
    for n in os.listdir(root):
        p = os.path.join(root, n)
        if os.path.isdir(p):
            _clear(p)
            shutil.rmtree(p, ignore_errors=True)
    return True


def info():
    return json.dumps([d["label"] for d in D.virtual_drives()], ensure_ascii=False)
