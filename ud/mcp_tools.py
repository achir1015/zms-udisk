"""MCP 工具的實作（在行動碟管家程式裡執行；mcp_server.py 透過 /mcp/call 轉進來）。

身分是虛擬使用者「AI 助理（MCP）」：可以看、搜尋、防駭檢查與修復（隔離可還原）、掃毒、複製、批次改名（可復原）、鎖上保險箱；
不能刪除、格式化、解鎖保險箱。所有動作寫進操作紀錄（uid＝mcp）。直接呼叫畫面用的同一套 API，權限檢查也一樣。
"""
from . import api_disk as AD

PERMS = {"DRV": 2, "PROT": 2, "BOX": 1, "SCAN": 1, "ARC": 1}


class _H:
    def __init__(self, sid):
        self.headers = {"X-Session": sid}


def _session(server):
    from .core import Base
    sid = "mcp-" + server.MCP_TOKEN
    a = server.SESSIONS.get(sid)
    if not a:
        a = Base(server.STATE["db"])
        a.user = dict(uid="mcp", name="AI 助理（MCP）", is_admin=0, active=1, role="MCP", dept="")
        a.perms = dict(PERMS)
        server.SESSIONS[sid] = a
    return sid


def call(tool, args, server):
    sid = _session(server)
    h = _H(sid)
    q = {}
    ap = lambda name, body: server.ROUTES[name](h, dict(q), body)  # noqa: E731
    a = args or {}
    if tool == "list_drives":
        r = ap("drives", {})
        return [dict(id=d["id"], letter=d["letter"], root=d["root"], label=d["label"], fs=d["fs"], total_gb=round(d["total"] / 1024 ** 3, 2),
                     free_gb=round(d["free"] / 1024 ** 3, 2), usb=d["usb"], virtual=d["virtual"], empty=d.get("empty"), trusted=d.get("trusted"),
                     last_check=d.get("last_check"), immunized=d.get("immunized"), boxes=[b["name"] for b in d.get("boxes") or []])
                for d in r["drives"]]
    if tool == "list_files":
        r = ap("ex_list", dict(path=a.get("path"), hidden=a.get("hidden")))
        return dict(path=r["path"], hidden_count=r["hidden_count"],
                    items=[dict(name=i["name"], type=i["type"], size=i["size"], mtime=i["mtime"], hidden=i["hidden"]) for i in r["items"]])
    if tool == "search_files":
        return ap("find", dict(a, mode="text"))
    if tool == "find_duplicates":
        return ap("find", dict(roots=a.get("roots"), mode="dupes"))
    if tool == "big_files":
        return ap("find", dict(roots=a.get("roots"), mode="big"))
    if tool == "drive_usage":
        return ap("drive_usage", dict(id=a.get("drive_id")))
    if tool == "protect_check":
        return ap("prot_check", dict(root=a.get("root")))
    if tool == "protect_fix":
        r = ap("prot_check", dict(root=a.get("root")))
        lv = set(a.get("levels") or ["danger", "warn"])
        items = [f for f in r["findings"] if f.get("fix") and f["level"] in lv]
        if not items:
            return dict(done=[], msg="沒有需要修復的項目")
        return ap("prot_fix", dict(root=a.get("root"), items=items))
    if tool == "immunize":
        return ap("prot_immunize", dict(root=a.get("root")))
    if tool == "scan_virus":
        return ap("job_submit", dict(kind="scan", spec=dict(paths=a.get("paths") or [], title="AI 助理要求的掃毒")))
    if tool == "job_status":
        js = server.ROUTES["jobs"](h, dict(q), {})
        if a.get("id"):
            j = next((x for x in js if int(x.get("id", 0)) == int(a["id"])), None)
            return j or dict(msg="找不到這個任務（可能已經清除）")
        return js[:10]
    if tool == "copy_files":
        return ap("ex_copy", dict(sources=a.get("sources"), dest=a.get("dest"), move=bool(a.get("move")), conflict="rename"))
    if tool == "rename_preview":
        r = ap("rename_preview", a)
        r["rows"] = r["rows"][:300]
        return r
    if tool == "rename_apply":
        return ap("rename_apply", a)
    if tool == "rename_history":
        return server.ROUTES["rename_history"](h, dict(q), {})
    if tool == "rename_undo":
        return ap("rename_undo", dict(id=a.get("id")))
    if tool == "list_safeboxes":
        r = ap("box_list", {})
        return dict(boxes=[dict(id=b["id"], name=b["name"], drive=b.get("drive"), alg=b["alg_name"], files=b["count"],
                                phones=[p["name"] for p in b["phones"]], require_phone=b["require_phone"], unlocked=b["unlocked"]) for b in r["boxes"]],
                    open=[dict(id=o["id"], name=o["name"], letter=o["letter"], pending=o["pending"]) for o in r["open"]])
    if tool == "lock_safebox":
        return ap("box_lock", dict(id=a.get("id")))
    if tool == "drive_log":
        return server.ROUTES["drive_log"](h, dict(limit=str(int(a.get("limit") or 50))), {})
    if tool == "activity":
        return server.ROUTES["activity"](h, dict(limit=str(int(a.get("limit") or 100))), {})
    if tool == "eject_drive":
        return ap("drive_eject", dict(id=a.get("drive_id")))
    raise AD.BizError("沒有這個工具：%s" % tool)
