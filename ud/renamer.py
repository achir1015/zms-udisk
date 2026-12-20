"""批次更改名稱：規則可以疊加，先預覽、檢查衝突，再一次改名；每一批都記錄下來，可以復原。

規則（依序套用在「主檔名」上，副檔名另外處理）：
  replace  取代文字（可用正規表示式、可不分大小寫）
  prefix   加前置文字　　suffix 加後置文字
  number   編號（起始、間隔、位數、放前面／後面／取代整個檔名、分隔符號）
  date     加上日期（檔案修改日期或今天，格式 YYYYMMDD 等）
  case     大小寫（upper 全大寫、lower 全小寫、title 字首大寫）
  remove   從第幾個字開始刪除幾個字
  trim     去頭尾空白、把連續空白變一個、全形空白也算
  ext      副檔名：keep 不變、lower 小寫、upper 大寫、set 改成指定副檔名
排序：name 名稱、mtime 修改時間、size 大小（影響編號順序）
"""
import datetime
import os
import re
import uuid

BAD = '<>:"/\\|?*'


def _natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def _clean(name):
    name = "".join("_" if ch in BAD or ord(ch) < 32 else ch for ch in name)
    return name.rstrip(" .")


def apply_rules(files, rules, sort="name"):
    """files：完整路徑清單 → [(舊路徑, 新檔名)]。"""
    items = []
    for p in files:
        try:
            st = os.stat(p)
        except OSError:
            continue
        items.append(dict(path=p, name=os.path.basename(p.rstrip("\\/")), mtime=st.st_mtime, size=st.st_size,
                          isdir=os.path.isdir(p)))
    if sort == "mtime":
        items.sort(key=lambda x: x["mtime"])
    elif sort == "size":
        items.sort(key=lambda x: x["size"])
    elif sort != "keep":
        items.sort(key=lambda x: (os.path.dirname(x["path"]).lower(), _natural(x["name"])))
    out = []
    for i, it in enumerate(items):
        stem, ext = (it["name"], "") if it["isdir"] else os.path.splitext(it["name"])
        for r in rules or []:
            k = r.get("type")
            if k == "replace" and r.get("find"):
                flags = 0 if r.get("case") else re.I
                pat = r["find"] if r.get("regex") else re.escape(r["find"])
                try:
                    stem = re.sub(pat, r.get("to", ""), stem, flags=flags)
                except re.error as e:
                    raise ValueError("正規表示式有錯：%s" % e)
            elif k == "prefix":
                stem = r.get("text", "") + stem
            elif k == "suffix":
                stem = stem + r.get("text", "")
            elif k == "number":
                n = int(r.get("start", 1)) + i * int(r.get("step", 1))
                num = str(n).zfill(int(r.get("digits", 3)))
                sep = r.get("sep", "_")
                pos = r.get("pos", "prefix")
                stem = num if pos == "replace" else (num + sep + stem if pos == "prefix" else stem + sep + num)
            elif k == "date":
                d = datetime.datetime.fromtimestamp(it["mtime"]) if r.get("source", "mtime") == "mtime" else datetime.datetime.now()
                fmt = (r.get("format") or "YYYYMMDD").replace("YYYY", "%Y").replace("MM", "%m").replace("DD", "%d") \
                    .replace("hh", "%H").replace("mm", "%M").replace("ss", "%S")
                ds = d.strftime(fmt)
                sep = r.get("sep", "_")
                stem = ds + sep + stem if r.get("pos", "prefix") == "prefix" else stem + sep + ds
            elif k == "case":
                c = r.get("mode", "lower")
                stem = stem.upper() if c == "upper" else stem.lower() if c == "lower" else stem.title()
            elif k == "remove":
                s0 = max(0, int(r.get("start", 1)) - 1)
                stem = stem[:s0] + stem[s0 + int(r.get("count", 1)):]
            elif k == "trim":
                stem = re.sub(r"[ \u3000]+", " ", stem.replace("\u3000", " ")).strip()
            elif k == "ext" and not it["isdir"]:
                m = r.get("mode", "keep")
                if m == "lower":
                    ext = ext.lower()
                elif m == "upper":
                    ext = ext.upper()
                elif m == "set":
                    e = (r.get("text") or "").strip().lstrip(".")
                    ext = "." + e if e else ""
        out.append((it["path"], _clean(stem + ext) or it["name"], it["isdir"]))
    return out


def preview(files, rules, sort="name"):
    pairs = apply_rules(files, rules, sort)
    olds = {os.path.normcase(p) for p, _, _ in pairs}
    seen = {}
    rows = []
    for p, new, isdir in pairs:
        d = os.path.dirname(p)
        np = os.path.join(d, new)
        key = os.path.normcase(np)
        st = "same" if os.path.basename(p) == new else "ok"
        msg = ""
        if not new:
            st, msg = "bad", "新檔名是空的"
        elif key in seen:
            st, msg = "bad", "和「%s」改成一樣的名稱" % os.path.basename(seen[key])
        elif st == "ok" and os.path.exists(np) and key not in olds and os.path.normcase(p) != key:
            st, msg = "bad", "資料夾裡已經有同名的檔案"
        elif len(np) > 255:
            st, msg = "bad", "路徑太長"
        seen[key] = p
        rows.append(dict(path=p, old=os.path.basename(p), new=new, status=st, msg=msg, dir=isdir))
    return rows


def execute(rows):
    """依預覽結果改名（兩階段：先改成暫存名稱，避免 a→b、b→a 互相撞名）。回傳 [(舊, 新)]。"""
    todo = [r for r in rows if r["status"] == "ok"]
    if any(r["status"] == "bad" for r in rows):
        raise ValueError("還有衝突沒有解決，請修改規則")
    tmp = []
    done = []
    try:
        for r in todo:
            t = os.path.join(os.path.dirname(r["path"]), ".zms-ren-%s" % uuid.uuid4().hex[:8])
            os.rename(r["path"], t)
            tmp.append((r, t))
        for r, t in tmp:
            dst = os.path.join(os.path.dirname(r["path"]), r["new"])
            os.rename(t, dst)
            done.append((r["path"], dst))
    except OSError as e:
        for r, t in tmp:                          # 失敗：還沒改好的改回原名
            if os.path.exists(t):
                try:
                    os.rename(t, r["path"])
                except OSError:
                    pass
        for old, new in reversed(done):
            try:
                os.rename(new, old)
            except OSError:
                pass
        raise ValueError("改名失敗（%s），已全部復原" % (e.strerror or e))
    return done


def undo(pairs):
    """pairs：[(舊, 新)] → 把新改回舊。"""
    rows = [dict(path=new, old=os.path.basename(new), new=os.path.basename(old), status="ok", msg="")
            for old, new in pairs if os.path.exists(new)]
    for r in rows:
        if os.path.exists(os.path.join(os.path.dirname(r["path"]), r["new"])):
            r["status"] = "bad"
    if any(r["status"] == "bad" for r in rows):
        raise ValueError("有些原本的名稱已經被別的檔案使用，無法復原")
    return execute(rows)
