"""MCP 伺服器（stdio，JSON-RPC 2.0）：讓 Claude 等 AI 助理用自然語言管理行動碟。

概念參考 iSUDisk（wecooperate/iSUDisk）的 SDK 介面：把行動碟的列舉、檢查、保護做成可以被其他程式呼叫的介面；
這裡改用 MCP 標準，工具清單見 TOOLS。讀資料夾的 mcp.json（程式開著時寫入：連接埠＋MCP 權杖）轉給程式執行；
程式沒開會自動打開。為了安全，MCP 不提供刪除、格式化、解鎖保險箱（解鎖一定要本人輸入密碼或手機人臉）。
只用 Python 標準函式庫。
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

from . import APP_NAME, APP_VERSION
from .settings import data_dir, program_dir

PROTOCOL = "2025-06-18"


def _p(req=None, **props):
    d = {"type": "object", "properties": props, "additionalProperties": False}
    if req:
        d["required"] = req
    return d


S = lambda d, **k: dict(type="string", description=d, **k)  # noqa: E731
N = lambda d: dict(type="number", description=d)  # noqa: E731
B = lambda d: dict(type="boolean", description=d)  # noqa: E731
A = lambda d: dict(type="array", description=d, items=dict(type="string"))  # noqa: E731
RULES = dict(type="array", description="改名規則（由上往下套用），每一項例如 {\"type\":\"number\",\"start\":1,\"digits\":3,\"pos\":\"prefix\",\"sep\":\"_\"}。"
             "type：replace(find,to,regex,case)／prefix(text)／suffix(text)／number(start,step,digits,pos=prefix|suffix|replace,sep)／"
             "date(source=mtime|now,format=YYYYMMDD…,pos,sep)／case(mode=lower|upper|title)／remove(start,count)／trim／ext(mode=keep|lower|upper|set,text)",
             items=dict(type="object"))

TOOLS = [
    ("list_drives", "列出插著的行動碟（USB 隨身碟、記憶卡、外接硬碟、虛擬練習碟）：代號、名稱、容量、檔案系統、是否信任、上次防駭檢查結果、保險箱。其他工具前先呼叫。", _p()),
    ("list_files", "列出資料夾內容（行動碟或電腦上的完整路徑）。", _p(["path"], path=S("完整路徑，例如 E:\\ 或 E:\\照片"), hidden=B("包含隱藏檔"))),
    ("search_files", "搜尋檔案：檔名（一般文字、萬用字元 *?、正規表示式）、內容（txt、csv、Word、Excel、PowerPoint、PDF）、類型、大小、日期，也會找壓縮檔裡的檔名。",
     _p(["roots"], roots=A("搜尋範圍（行動碟根目錄或資料夾）"), q=S("檔名關鍵字"), match=S("text／wild／regex", enum=["text", "wild", "regex"]),
        content=S("內容包含的文字"), kind=S("doc／image／video／audio／archive／program"), min_mb=N("最小 MB"), max_mb=N("最大 MB"),
        after=S("修改日期起 YYYY-MM-DD"), before=S("修改日期迄 YYYY-MM-DD"))),
    ("find_duplicates", "找內容完全相同的重複檔案（會列出每組檔案，可省下的空間）。", _p(["roots"], roots=A("範圍"))),
    ("big_files", "列出最大的檔案。", _p(["roots"], roots=A("範圍"))),
    ("drive_usage", "某支行動碟的空間分析（文件、圖片、影片、音樂、壓縮檔、程式各佔多少）。", _p(["drive_id"], drive_id=S("list_drives 的 id"))),
    ("protect_check", "防駭檢查：autorun.inf、捷徑病毒（資料夾被藏起來換成捷徑）、根目錄腳本與程式、偽裝副檔名、假資源回收筒、雙副檔名。", _p(["root"], root=S("行動碟根目錄"))),
    ("protect_fix", "修復 protect_check 找到的問題：可疑檔放進隔離區（可還原）、被藏起來的資料夾取消隱藏。請先把要修的項目告訴使用者並取得同意。",
     _p(["root"], root=S("行動碟根目錄"), levels=A("要修哪些等級，預設 [\"danger\",\"warn\"]"))),
    ("immunize", "建立 autorun.inf 免疫資料夾（唯讀、隱藏、系統），讓病毒沒辦法在這支行動碟放 autorun.inf。", _p(["root"], root=S("行動碟根目錄"))),
    ("scan_virus", "病毒掃描（Microsoft Defender＋KicomAV＋內建規則），回傳任務編號；用 job_status 查結果。", _p(["paths"], paths=A("要掃描的完整路徑"))),
    ("job_status", "查任務進度與結果（掃毒、複製、壓縮…）；不給 id 就列最近 10 個。", _p(id=N("任務編號"))),
    ("copy_files", "把檔案或資料夾複製（或搬移）到另一個資料夾（例如備份行動碟到電腦）；同名自動改名；複製前會先掃毒。回傳任務編號。",
     _p(["sources", "dest"], sources=A("來源完整路徑"), dest=S("目的資料夾"), move=B("搬移（預設複製）"))),
    ("rename_preview", "批次改名預覽（不會真的改）：回傳每個檔案改前改後、衝突。", _p(["rules"], files=A("檔案完整路徑清單"), folder=S("或給資料夾"), recursive=B("含子資料夾"),
                                                                   filter=S("只改符合的，例如 *.jpg *.png"), rules=RULES, sort=S("編號順序 name／mtime／size"))),
    ("rename_apply", "批次改名（先用 rename_preview 給使用者看過）；可以用 rename_undo 復原。", _p(["rules"], files=A("檔案完整路徑清單"), folder=S("或給資料夾"), recursive=B("含子資料夾"),
                                                                                 filter=S("只改符合的"), rules=RULES, sort=S("編號順序"))),
    ("rename_history", "最近的批次改名紀錄。", _p()),
    ("rename_undo", "把一批改名改回原本的名稱。", _p(["id"], id=N("rename_history 的 id"))),
    ("list_safeboxes", "列出行動碟上的加密保險箱（名稱、加密方式、配對的手機、是否解鎖中）。解鎖必須由本人在程式裡輸入密碼或用手機人臉解鎖，MCP 不能代為解鎖。", _p()),
    ("lock_safebox", "鎖上解鎖中的保險箱（會先把變更寫回行動碟）。", _p(["id"], id=S("保險箱 id"))),
    ("drive_log", "行動碟事件紀錄（插入、拔出、檢查、修復、退出、格式化、警示）。", _p(limit=N("筆數，預設 50"))),
    ("activity", "行動碟檔案活動紀錄（新增、修改、刪除、改名）。", _p(limit=N("筆數，預設 100"))),
    ("eject_drive", "安全退出行動碟。", _p(["drive_id"], drive_id=S("list_drives 的 id"))),
]


def _info():
    try:
        with open(os.path.join(data_dir(), "mcp.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _alive(info):
    try:
        r = urllib.request.urlopen("http://127.0.0.1:%d/api/state?k=%s" % (info["port"], info["key"]), timeout=3)
        return r.status == 200
    except Exception:
        return False


def _launch():
    if getattr(sys, "frozen", False) and sys.platform == "darwin":
        app = os.path.abspath(os.path.join(program_dir(), "..", ".."))
        cmd = ["open", app] if app.endswith(".app") else [os.path.join(program_dir(), "ZMSUDisk")]
    elif getattr(sys, "frozen", False):
        cmd = [os.path.join(program_dir(), "ZMSUDisk.exe")]
    else:
        w = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        cmd = [w if os.path.isfile(w) else sys.executable, os.path.join(program_dir(), "main.py")]
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0
    subprocess.Popen(cmd, cwd=program_dir(), creationflags=flags, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)


def _connect(wait=90):
    info = _info()
    if info and _alive(info):
        return info
    _launch()
    t = time.time()
    while time.time() - t < wait:
        time.sleep(1)
        info = _info()
        if info and _alive(info):
            return info
    raise RuntimeError("無法打開「%s」，請手動打開程式後再試一次" % APP_NAME)


def call_app(tool, args):
    for k in range(30):
        info = _connect()
        req = urllib.request.Request("http://127.0.0.1:%d/mcp/call" % info["port"],
                                     data=json.dumps({"tool": tool, "args": args}).encode("utf-8"),
                                     headers={"Content-Type": "application/json", "X-MCP-Token": info["token"]})
        with urllib.request.urlopen(req, timeout=600) as r:
            j = json.loads(r.read().decode("utf-8"))
        if j.get("ok"):
            return j.get("data")
        if "資料庫啟動中" in (j.get("error") or "") and k < 29:
            time.sleep(2)
            continue
        raise RuntimeError(j.get("error") or "失敗")


def _result(data):
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=1, default=str)}]}


def handle(msg):
    m, mid, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if m == "initialize":
        return {"protocolVersion": params.get("protocolVersion") or PROTOCOL,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "zms-udisk", "title": APP_NAME, "version": APP_VERSION},
                "instructions": "資料助秘行動碟管家：管理 USB 隨身碟、記憶卡。流程：list_drives → protect_check（發現問題先告訴使用者，同意後才 protect_fix）"
                                "→ search_files／rename_preview → rename_apply。病毒掃描用 scan_virus 再 job_status。"
                                "MCP 不能刪除、格式化或解鎖保險箱（這些要使用者本人在程式裡操作）。所有文字請用繁體中文。"}
    if m == "tools/list":
        return {"tools": [{"name": n, "description": d, "inputSchema": s} for n, d, s in TOOLS]}
    if m == "tools/call":
        name = params.get("name")
        if name not in {t[0] for t in TOOLS}:
            return {"content": [{"type": "text", "text": "沒有這個工具：%s" % name}], "isError": True}
        try:
            return _result(call_app(name, params.get("arguments") or {}))
        except Exception as e:
            return {"content": [{"type": "text", "text": str(e)}], "isError": True}
    if m == "ping":
        return {}
    if mid is not None:
        raise KeyError(m)
    return None


def main():
    stdin = sys.stdin.buffer
    out = sys.stdout.buffer
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode("utf-8"))
        except ValueError:
            continue
        mid = msg.get("id")
        try:
            res = handle(msg)
            if mid is None:
                continue
            resp = {"jsonrpc": "2.0", "id": mid, "result": res}
        except KeyError as e:
            resp = {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found: %s" % e}}
        except Exception as e:
            resp = {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(e)}}
        out.write((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))
        out.flush()
