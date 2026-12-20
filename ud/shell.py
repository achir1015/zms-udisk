"""Windows 檔案總管右鍵選單（只寫目前使用者 HKCU，不需要系統管理員權限）。

* 壓縮檔（.zip .7z .rar …）：「資料助秘：解壓縮」→ 用行動碟管家開啟、智慧解壓縮、解壓縮到這裡、解壓縮到…、檢查完整性、病毒掃描
* 所有檔案與資料夾：「資料助秘：壓縮與掃毒」→ 加入壓縮檔…、壓縮成 ZIP、壓縮成 7Z、病毒掃描、計算校驗碼
* 磁碟（行動碟、記憶卡）：「資料助秘：行動碟管家」→ 開啟、防駭檢查、病毒掃描、保險箱、搜尋、批次改名、格式化、安全退出
* 資料夾與資料夾空白處：「資料助秘：行動碟管家」→ 開啟、搜尋這裡、批次改名這裡、解鎖保險箱
Windows 11 的新右鍵選單要「顯示其他選項」（或 Shift＋右鍵）才看得到傳統選單項目；這是 Windows 對未封裝程式的限制。
選多個檔案時，檔案總管會每個檔案各叫一次程式；程式會把 1.5 秒內的呼叫合併成同一個工作。
"""
import os
import sys

from . import APP_ID

ROOT = r"Software\Classes"
ARCHIVE_EXTS = [".zip", ".zipx", ".7z", ".rar", ".tar", ".tgz", ".gz", ".bz2", ".tbz2", ".xz", ".txz", ".zst", ".tzst",
                ".lz4", ".wim", ".cab", ".iso", ".arj", ".lzh", ".alz", ".egg", ".001", ".xar", ".cpio", ".z01"]
EXTRACT_ITEMS = [
    ("01open", "用行動碟管家開啟（瀏覽內容）", "open"),
    ("02smart", "智慧解壓縮（自動建立資料夾）", "extract_smart"),
    ("03here", "解壓縮到這裡", "extract_here"),
    ("04to", "解壓縮到…（選擇資料夾）", "extract_to"),
    ("05test", "檢查完整性", "test"),
    ("06conv", "轉換格式…", "convert"),
    ("07scan", "病毒掃描", "scan"),
]
ADD_ITEMS = [
    ("01add", "加入壓縮檔…（選格式、密碼）", "add"),
    ("02zip", "壓縮成 ZIP", "add_zip"),
    ("03sevenz", "壓縮成 7Z", "add_7z"),
    ("04scan", "病毒掃描", "scan"),
    ("05hash", "計算校驗碼（SHA-256）", "hash"),
]
DRIVE_ITEMS = [
    ("01open", "用行動碟管家開啟", "drive_open"),
    ("02prot", "防駭檢查（autorun、捷徑病毒）", "drive_protect"),
    ("03scan", "病毒掃描", "scan"),
    ("04box", "加密保險箱（手機人臉解鎖）", "drive_box"),
    ("05search", "搜尋資料", "drive_search"),
    ("06rename", "批次改名", "drive_rename"),
    ("07format", "格式化…", "drive_format"),
    ("08eject", "安全退出", "drive_eject"),
]
FOLDER_ITEMS = [
    ("01open", "用行動碟管家開啟", "drive_open"),
    ("02search", "搜尋這裡", "search_here"),
    ("03rename", "批次改名這裡", "rename_here"),
    ("04box", "解鎖保險箱（加密資料夾）", "box_open"),
]
KEY_EXTRACT = "ZMSUDisk.Extract"
KEY_ADD = "ZMSUDisk.Add"
KEY_DRIVE = "ZMSUDisk.Drive"
KEY_FOLDER = "ZMSUDisk.Folder"


def command_base():
    """安裝版：程式本身；開發時：pythonw main.py。"""
    if getattr(sys, "frozen", False):
        return '"%s"' % sys.executable, sys.executable
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    main = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
    icon = os.path.join(os.path.dirname(main), "packaging", "icon.ico")
    return '"%s" "%s"' % (w if os.path.isfile(w) else exe, main), icon


def _set(winreg, path, values):
    k = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_WRITE)
    for name, val in values.items():
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
    winreg.CloseKey(k)


def _delete_tree(winreg, path):
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_ALL_ACCESS)
    except OSError:
        return
    while True:
        try:
            sub = winreg.EnumKey(k, 0)
        except OSError:
            break
        _delete_tree(winreg, path + "\\" + sub)
    winreg.CloseKey(k)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
    except OSError:
        pass


def install():
    if sys.platform == "darwin":
        return mac_install()
    if os.name != "nt":
        raise RuntimeError("右鍵選單只支援 Windows 與 macOS")
    import winreg
    cmd, icon = command_base()
    # 子選單本體（放在共用位置，各副檔名用 ExtendedSubCommandsKey 指過來）
    for key, items in ((KEY_EXTRACT, EXTRACT_ITEMS), (KEY_ADD, ADD_ITEMS), (KEY_DRIVE, DRIVE_ITEMS), (KEY_FOLDER, FOLDER_ITEMS)):
        _delete_tree(winreg, ROOT + "\\" + key)
        for sub, label, action in items:
            base = r"%s\%s\shell\%s" % (ROOT, key, sub)
            _set(winreg, base, {"MUIVerb": label, "Icon": icon})
            _set(winreg, base + r"\command", {"": '%s --shell %s "%%1"' % (cmd, action)})
    for ext in ARCHIVE_EXTS:
        p = r"%s\SystemFileAssociations\%s\shell\%s" % (ROOT, ext, APP_ID)
        _set(winreg, p, {"MUIVerb": "資料助秘：解壓縮", "Icon": icon, "ExtendedSubCommandsKey": KEY_EXTRACT})
    for base in (r"%s\*\shell\%s" % (ROOT, APP_ID + "Add"), r"%s\Directory\shell\%s" % (ROOT, APP_ID + "Add")):
        _set(winreg, base, {"MUIVerb": "資料助秘：壓縮與掃毒", "Icon": icon, "ExtendedSubCommandsKey": KEY_ADD})
    # 磁碟（行動碟、記憶卡）：「資料助秘：行動碟管家」
    _set(winreg, r"%s\Drive\shell\%s" % (ROOT, APP_ID), {"MUIVerb": "資料助秘：行動碟管家", "Icon": icon, "ExtendedSubCommandsKey": KEY_DRIVE})
    # 資料夾（含資料夾空白處）：搜尋、批次改名、保險箱
    _set(winreg, r"%s\Directory\shell\%s" % (ROOT, APP_ID + "Folder"), {"MUIVerb": "資料助秘：行動碟管家", "Icon": icon, "ExtendedSubCommandsKey": KEY_FOLDER})
    # 資料夾空白處：命令要用 %V（目前資料夾），所以另外一組子選單
    _delete_tree(winreg, ROOT + "\\" + KEY_FOLDER + "Bg")
    for sub, label, action in FOLDER_ITEMS[:3]:
        base = r"%s\%s\shell\%s" % (ROOT, KEY_FOLDER + "Bg", sub)
        _set(winreg, base, {"MUIVerb": label, "Icon": icon})
        _set(winreg, base + r"\command", {"": '%s --shell %s "%%V"' % (cmd, action)})
    _set(winreg, r"%s\Directory\Background\shell\%s" % (ROOT, APP_ID + "Folder"), {"MUIVerb": "資料助秘：行動碟管家", "Icon": icon, "ExtendedSubCommandsKey": KEY_FOLDER + "Bg"})
    _notify()
    return True


def uninstall():
    if sys.platform == "darwin":
        return mac_uninstall()
    if os.name != "nt":
        return False
    import winreg
    for ext in ARCHIVE_EXTS:
        _delete_tree(winreg, r"%s\SystemFileAssociations\%s\shell\%s" % (ROOT, ext, APP_ID))
    _delete_tree(winreg, r"%s\*\shell\%s" % (ROOT, APP_ID + "Add"))
    _delete_tree(winreg, r"%s\Directory\shell\%s" % (ROOT, APP_ID + "Add"))
    _delete_tree(winreg, r"%s\Drive\shell\%s" % (ROOT, APP_ID))
    _delete_tree(winreg, r"%s\Directory\shell\%s" % (ROOT, APP_ID + "Folder"))
    _delete_tree(winreg, r"%s\Directory\Background\shell\%s" % (ROOT, APP_ID + "Folder"))
    for k in (KEY_EXTRACT, KEY_ADD, KEY_DRIVE, KEY_FOLDER, KEY_FOLDER + "Bg"):
        _delete_tree(winreg, ROOT + "\\" + k)
    _notify()
    return True


def installed():
    if sys.platform == "darwin":
        return mac_installed()
    if os.name != "nt":
        return False
    import winreg
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"%s\SystemFileAssociations\.zip\shell\%s" % (ROOT, APP_ID))
        winreg.CloseKey(k)
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"%s\%s\shell\02smart\command" % (ROOT, KEY_EXTRACT))
        val = winreg.QueryValue(k, "")
        winreg.CloseKey(k)
        return command_base()[0] in val
    except OSError:
        return False


def _notify():
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)     # SHCNE_ASSOCCHANGED
    except Exception:
        pass



# ================================================================== macOS：Finder「快速動作」
# 每一項是 ~/Library/Services/行動碟管家：XXX.workflow（Automator 的「執行 Shell 工序指令」），
# 在 Finder 對磁碟、資料夾或檔案按右鍵 →「快速動作」就看得到。
MAC_ITEMS = [
    ("開啟", "drive_open", "public.folder"),
    ("防駭檢查", "drive_protect", "public.folder"),
    ("病毒掃描", "scan", "public.item"),
    ("加密保險箱", "drive_box", "public.folder"),
    ("搜尋這裡", "search_here", "public.folder"),
    ("批次改名", "rename_here", "public.item"),
    ("安全退出", "drive_eject", "public.folder"),
    ("解壓縮", "extract_smart", "public.archive"),
    ("壓縮成 ZIP", "add_zip", "public.item"),
]
MAC_PREFIX = "行動碟管家："


def _services_dir():
    return os.path.join(os.path.expanduser("~"), "Library", "Services")


def _mac_exe():
    if getattr(sys, "frozen", False):
        return sys.executable                       # …/資料助秘行動碟管家線上版.app/Contents/MacOS/ZMSUDisk
    return None


def _mac_script(action):
    exe = _mac_exe()
    if exe:
        run = '"%s" --shell %s "$f"' % (exe, action)
    else:
        main = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
        run = '"%s" "%s" --shell %s "$f"' % (sys.executable, main, action)
    # 磁碟根目錄（/Volumes/名稱）補上結尾斜線，和程式裡的行動碟根目錄一致
    return ('for f in "$@"; do\n'
            '  [ "$(dirname "$f")" = "/Volumes" ] && f="$f/"\n'
            '  nohup %s >/dev/null 2>&1 &\n'
            '  sleep 0.3\n'
            'done\n' % run)


def _wflow(action):
    import uuid
    u = lambda: str(uuid.uuid4()).upper()       # noqa: E731
    finder = "/System/Library/CoreServices/Finder.app"
    act = {
        "AMAccepts": {"Container": "List", "Optional": True, "Types": ["com.apple.cocoa.string"]},
        "AMActionVersion": "2.0.3", "AMApplication": ["Automator"],
        "AMParameterProperties": {k: {} for k in ("COMMAND_STRING", "CheckedForUserDefaultShell", "inputMethod", "shell", "source")},
        "AMProvides": {"Container": "List", "Types": ["com.apple.cocoa.string"]},
        "ActionBundlePath": "/System/Library/Automator/Run Shell Script.action",
        "ActionName": "Run Shell Script",
        "ActionParameters": {"COMMAND_STRING": _mac_script(action), "CheckedForUserDefaultShell": True,
                             "inputMethod": 1, "shell": "/bin/bash", "source": ""},
        "BundleIdentifier": "com.apple.RunShellScript", "CFBundleVersion": "2.0.3",
        "CanShowSelectedItemsWhenRun": False, "CanShowWhenRun": True, "Category": ["AMCategoryUtilities"],
        "Class Name": "RunShellScriptAction", "InputUUID": u(), "Keywords": ["Shell", "Script"], "OutputUUID": u(),
        "UUID": u(), "UnlocalizedApplications": ["Automator"], "arguments": {}, "isViewVisible": 1,
        "location": "309.000000:253.000000",
        "nibPath": "/System/Library/Automator/Run Shell Script.action/Contents/Resources/Base.lproj/main.nib",
    }
    return {
        "AMApplicationBuild": "523", "AMApplicationVersion": "2.10", "AMDocumentVersion": "2",
        "actions": [{"action": act, "isViewVisible": 1}], "connectors": {},
        "workflowMetaData": {
            "applicationBundleID": "com.apple.finder", "applicationBundleIDsByPath": {finder: "com.apple.finder"},
            "applicationPath": finder, "applicationPaths": [finder],
            "inputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "outputTypeIdentifier": "com.apple.Automator.nothing", "presentationMode": 15, "processesInput": 0,
            "serviceApplicationBundleID": "com.apple.finder", "serviceApplicationPath": finder,
            "serviceInputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "serviceOutputTypeIdentifier": "com.apple.Automator.nothing", "serviceProcessesInput": 0,
            "systemImageName": "NSActionTemplate", "useAutomaticInputType": 0,
            "workflowTypeIdentifier": "com.apple.Automator.servicesMenu",
        },
    }


def mac_install():
    import plistlib
    import shutil
    import subprocess
    d = _services_dir()
    os.makedirs(d, exist_ok=True)
    for title, action, uti in MAC_ITEMS:
        name = MAC_PREFIX + title
        wf = os.path.join(d, name + ".workflow")
        shutil.rmtree(wf, ignore_errors=True)
        os.makedirs(os.path.join(wf, "Contents"))
        info = {"NSServices": [{"NSMenuItem": {"default": name}, "NSMessage": "runWorkflowAsService",
                                "NSRequiredContext": {"NSApplicationIdentifier": "com.apple.finder"},
                                "NSSendFileTypes": [uti]}]}
        with open(os.path.join(wf, "Contents", "Info.plist"), "wb") as f:
            plistlib.dump(info, f)
        with open(os.path.join(wf, "Contents", "document.wflow"), "wb") as f:
            plistlib.dump(_wflow(action), f)
    subprocess.run(["/System/Library/CoreServices/pbs", "-update"], capture_output=True, timeout=30)
    return True


def mac_uninstall():
    import shutil
    import subprocess
    d = _services_dir()
    for title, _, _ in MAC_ITEMS:
        shutil.rmtree(os.path.join(d, MAC_PREFIX + title + ".workflow"), ignore_errors=True)
    subprocess.run(["/System/Library/CoreServices/pbs", "-update"], capture_output=True, timeout=30)
    return True


def mac_installed():
    wf = os.path.join(_services_dir(), MAC_PREFIX + MAC_ITEMS[0][0] + ".workflow", "Contents", "document.wflow")
    if not os.path.isfile(wf):
        return False
    exe = _mac_exe()
    return not exe or exe in open(wf, encoding="utf-8", errors="ignore").read()
