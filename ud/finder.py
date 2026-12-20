"""搜尋資料：在行動碟（或資料夾）裡找檔名、檔案內容；可篩選類型、大小、日期；也能找重複檔案、大檔案。

* 檔名：一般文字（不分大小寫、空白分開＝全部都要有）、萬用字元（*.jpg、報告??.docx）、正規表示式
* 內容：純文字（txt csv md log json xml html …，自動判斷 UTF-8／Big5）、Word／Excel／PowerPoint（docx xlsx pptx 的 XML）、PDF（pikepdf 抽文字）
* 也會找壓縮檔裡面的檔名（zip）
"""
import fnmatch
import hashlib
import os
import re
import time
import zipfile

TEXT_EXT = {".txt", ".csv", ".md", ".log", ".json", ".xml", ".html", ".htm", ".ini", ".py", ".js", ".css", ".srt", ".tsv",
            ".bat", ".cmd", ".ps1", ".sql", ".yaml", ".yml"}
OFFICE_EXT = {".docx": "word/", ".xlsx": "xl/", ".pptx": "ppt/"}
KINDS = {
    "doc": {".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".pdf", ".xls", ".xlsx", ".csv", ".ods", ".ppt", ".pptx", ".odp"},
    "image": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".tif", ".tiff", ".svg"},
    "video": {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".m4v", ".webm"},
    "audio": {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg"},
    "archive": {".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".iso"},
    "program": {".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".scr", ".lnk"},
}
SKIP_DIRS = {"system volume information", "$recycle.bin"}


def _name_matcher(q, mode):
    q = (q or "").strip()
    if not q:
        return lambda n: True
    if mode == "regex":
        try:
            r = re.compile(q, re.I)
        except re.error as e:
            raise ValueError("正規表示式有錯：%s" % e)
        return lambda n: bool(r.search(n))
    if mode == "wild" or any(c in q for c in "*?"):
        pats = q.lower().split()
        return lambda n: any(fnmatch.fnmatch(n.lower(), p) for p in pats)
    words = q.lower().split()
    return lambda n: all(w in n.lower() for w in words)


def _read_text(p, limit=8 * 1024 * 1024):
    ext = os.path.splitext(p)[1].lower()
    try:
        if ext in TEXT_EXT:
            raw = open(p, "rb").read(limit)
            for enc in ("utf-8", "cp950", "utf-16"):
                try:
                    return raw.decode(enc)
                except UnicodeDecodeError:
                    continue
            return raw.decode("utf-8", "ignore")
        if ext in OFFICE_EXT:
            out = []
            with zipfile.ZipFile(p) as z:
                for n in z.namelist():
                    if n.startswith(OFFICE_EXT[ext]) and n.endswith(".xml"):
                        out.append(re.sub(r"<[^>]+>", " ", z.read(n).decode("utf-8", "ignore")))
            return " ".join(out)
        if ext == ".pdf":
            import pikepdf
            out = []
            with pikepdf.open(p) as pdf:
                for page in list(pdf.pages)[:200]:
                    try:
                        for op in pikepdf.parse_content_stream(page):
                            for x in op.operands:
                                if isinstance(x, pikepdf.String):
                                    out.append(str(x))
                                elif isinstance(x, pikepdf.Array):
                                    out.extend(str(y) for y in x if isinstance(y, pikepdf.String))
                    except Exception:
                        continue
            return " ".join(out)
    except Exception:
        return ""
    return ""


def search(roots, q="", mode="text", content="", kind="", min_size=0, max_size=0, after="", before="",
           in_archives=True, hidden=True, limit=2000, timeout=120, cancel=None):
    match = _name_matcher(q, mode)
    words = [w.lower() for w in (content or "").split() if w]
    exts = KINDS.get(kind)
    t_after = time.mktime(time.strptime(after, "%Y-%m-%d")) if after else 0
    t_before = time.mktime(time.strptime(before, "%Y-%m-%d")) + 86400 if before else 0
    out, scanned, t0 = [], 0, time.time()
    truncated = False
    for root in roots:
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d.lower() not in SKIP_DIRS and not d.startswith(".zms")
                     and not os.path.isfile(os.path.join(dp, d, "box.zmsv"))]
            if cancel and cancel.is_set():
                return dict(rows=out, scanned=scanned, truncated=True, seconds=round(time.time() - t0, 1))
            if time.time() - t0 > timeout or len(out) >= limit:
                truncated = True
                break
            for d in dn:
                if not words and not exts and not (min_size or max_size) and q and match(d):
                    p = os.path.join(dp, d)
                    out.append(dict(path=p, name=d, dir=True, size=0, mtime=_mt(p), where="資料夾"))
            for f in fn:
                scanned += 1
                p = os.path.join(dp, f)
                ext = os.path.splitext(f)[1].lower()
                if f.startswith(".zms"):
                    continue
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if exts and ext not in exts:
                    continue
                if min_size and st.st_size < min_size or max_size and st.st_size > max_size:
                    continue
                if t_after and st.st_mtime < t_after or t_before and st.st_mtime > t_before:
                    continue
                name_ok = match(f)
                if name_ok and words:
                    txt = _read_text(p).lower()
                    if not all(w in txt for w in words):
                        name_ok = False
                    else:
                        i = txt.find(words[0])
                        snip = re.sub(r"\s+", " ", txt[max(0, i - 40):i + 80])
                        out.append(dict(path=p, name=f, dir=False, size=st.st_size, mtime=_mt(p), where="內容", snippet=snip))
                        continue
                if name_ok:
                    out.append(dict(path=p, name=f, dir=False, size=st.st_size, mtime=_mt(p), where="檔名"))
                elif in_archives and q and ext == ".zip" and not words:
                    try:
                        with zipfile.ZipFile(p) as z:
                            for n in z.namelist()[:20000]:
                                if match(os.path.basename(n.rstrip("/"))):
                                    out.append(dict(path=p, name=n, dir=False, size=0, mtime=_mt(p), where="壓縮檔內", inner=n))
                    except Exception:
                        pass
                if len(out) >= limit:
                    truncated = True
                    break
            if truncated:
                break
    return dict(rows=out, scanned=scanned, truncated=truncated, seconds=round(time.time() - t0, 1))


def _mt(p):
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(p)))
    except OSError:
        return ""


def duplicates(roots, min_size=1, cancel=None):
    """找內容完全相同的檔案（先比大小，再比前 64KB，最後比 SHA-256）。"""
    by_size = {}
    for root in roots:
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d.lower() not in SKIP_DIRS and not d.startswith(".zms")
                     and not os.path.isfile(os.path.join(dp, d, "box.zmsv"))]
            for f in fn:
                p = os.path.join(dp, f)
                try:
                    s = os.path.getsize(p)
                except OSError:
                    continue
                if s >= min_size:
                    by_size.setdefault(s, []).append(p)
    groups = []
    for s, ps in by_size.items():
        if len(ps) < 2:
            continue
        if cancel and cancel.is_set():
            break
        heads = {}
        for p in ps:
            try:
                with open(p, "rb") as f:
                    heads.setdefault(f.read(65536), []).append(p)
            except OSError:
                pass
        for hs in heads.values():
            if len(hs) < 2:
                continue
            full = {}
            for p in hs:
                h = hashlib.sha256()
                try:
                    with open(p, "rb") as f:
                        for c in iter(lambda: f.read(1024 * 1024), b""):
                            h.update(c)
                except OSError:
                    continue
                full.setdefault(h.hexdigest(), []).append(p)
            for g in full.values():
                if len(g) > 1:
                    groups.append(dict(size=s, files=[dict(path=p, mtime=_mt(p)) for p in g]))
    groups.sort(key=lambda g: -g["size"] * (len(g["files"]) - 1))
    return groups


def big_files(roots, top=100):
    out = []
    for root in roots:
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d.lower() not in SKIP_DIRS]
            for f in fn:
                p = os.path.join(dp, f)
                try:
                    out.append((os.path.getsize(p), p))
                except OSError:
                    pass
    out.sort(reverse=True)
    return [dict(path=p, name=os.path.basename(p), size=s, mtime=_mt(p)) for s, p in out[:top]]


def usage_by_kind(root):
    """空間分析：各類型佔多少。"""
    tot = {k: 0 for k in list(KINDS) + ["other"]}
    cnt = {k: 0 for k in tot}
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d.lower() not in SKIP_DIRS]
        for f in fn:
            try:
                s = os.path.getsize(os.path.join(dp, f))
            except OSError:
                continue
            ext = os.path.splitext(f)[1].lower()
            k = next((k for k, v in KINDS.items() if ext in v), "other")
            tot[k] += s
            cnt[k] += 1
    return dict(size=tot, count=cnt)
