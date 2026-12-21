import datetime
import itertools
import os
import re
from pathlib import Path

from naming import clean, dest, resolve_pdf, same
from refs import cache, fetch
from scan import ARCH, DATA, INBOX, ROOT, inspect, load, save, sha
from trash_actions import transfer

DRAFT = ROOT / "待发表"

CHECK = ROOT / "待核对"
DB = DATA / "目录.json"
DUP = ROOT / "重复与旧版本"


def relocate(p, folder):
    if p.parent == folder:
        return p
    folder.mkdir(exist_ok=True, parents=True)
    q = folder / p.name
    i = 1
    while q.exists():
        i += 1
        q = folder / (p.stem + " (" + str(i) + ").pdf")
    return p.rename(q)


def rel(p):
    return p.relative_to(ROOT).as_posix()


def stamp(p):
    v = p.stat()
    return [v.st_size, v.st_mtime_ns, v.st_ino]


def place(r, p):
    folder = p.parent.relative_to(DRAFT if p.is_relative_to(DRAFT) else ARCH)
    if not folder.parts:
        raise ValueError("已收录的 PDF 请放在馆藏下的研究方向内：" + p.name)
    r.update(group=folder.parts[0], topic="/".join(folder.parts[1:]), path=rel(p), stamp=stamp(p))
    r["tags"] = list(dict.fromkeys([*folder.parts[1:], *r.setdefault("subjectTags", r["tags"])]))
    if not r["tags"]:
        r["tags"] = [r["group"]]


def scan(folder):
    for root, dirs, files in os.walk(folder, onerror=lambda e: (_ for _ in ()).throw(e)):
        base = Path(root)
        dirs[:] = [
            d
            for d in dirs
            if base / d != DUP and not (base / d).is_junction() and not (base / d).is_symlink()
        ]
        for f in files:
            p = base / f
            if not p.is_symlink() and p.suffix.lower() == ".pdf":
                yield p


def reconcile(rows):
    indexed = {r["path"]: r for r in rows}
    missing = {r["id"]: r for r in rows}
    unknown = {}
    for p in itertools.chain(scan(ARCH), scan(DRAFT)):
        r = indexed.get(rel(p))
        if r and r.get("stamp") == stamp(p):
            missing.pop(r["id"])
            continue
        k = sha(p)
        if r and r["id"] == k:
            place(r, p)
            missing.pop(k)
        else:
            unknown[p] = k
    for p, k in list(unknown.items()):
        if k in missing:
            place(missing.pop(k), p)
            del unknown[p]
    if missing:
        raise FileNotFoundError(
            "馆藏文件丢失或内容改变，请核对：" + "，".join(r["path"] for r in missing.values())
        )
    return unknown


def rules():
    result = {}
    for p in ARCH.rglob("关键词.txt"):
        if p.parent == ARCH or not p.resolve().is_relative_to(ARCH.resolve()):
            continue
        words = [
            s.strip().casefold()
            for s in p.read_text(encoding="utf-8-sig").splitlines()
            if s.strip()
        ]
        if words:
            result[p.parent] = words
    return result


def target_folder(r, p, old, custom):
    if p.is_relative_to(ARCH) and p.parent != ARCH:
        return p.parent
    if p.is_relative_to(DRAFT) and p.parent != DRAFT:
        return ARCH / p.parent.relative_to(DRAFT)
    if old and old.get("folder"):
        q = ROOT / old["folder"]
        if q.is_dir() and q.resolve().is_relative_to(ARCH.resolve()):
            return q
    hits = [
        path for path, words in custom.items() if any(w in r["title"].casefold() for w in words)
    ]
    if len(hits) > 1:
        raise ValueError("题名匹配多个自定义主题，请把 PDF 直接放入一个目标目录：" + p.name)
    return hits[0] if hits else ARCH / "未分类"


def state_from_disk():
    state = load(DB)
    for r in state["rows"]:
        r.setdefault("files", {k: [] for k in [r["id"], *r.get("aliases", [])]})
        r.setdefault("tags", [])
    return state


def update(online=True):
    for folder in (CHECK, INBOX, ARCH, DRAFT, DUP, ROOT / "垃圾箱"):
        if folder.resolve() != folder:
            raise ValueError("不支持链接目录 " + str(folder))
        folder.mkdir(exist_ok=True)
    state = state_from_disk()
    rows = state["rows"]
    prev = {x["id"]: x for x in state["pending"]}
    custom = rules()
    items = reconcile(rows)
    for folder in (CHECK, INBOX):
        for p in scan(folder):
            items[p] = None
    for p in ROOT.glob("*.pdf"):
        if p.is_file() and not p.is_symlink():
            items[p] = None
    known = {h: r for r in rows for h in r["files"]}
    reserved = {str(ROOT / r["path"]).lower() for r in rows}
    new = skipped = 0
    pending = []
    changes = []
    c = cache()
    for p, key in items.items():
        k = key or sha(p)
        if any(x["id"] == k for x in pending):
            relocate(p, DUP)
            skipped += 1
            continue
        old = prev.get(k)
        current = known.get(k)
        if current is None:
            d = inspect(p)
            entry, reason, retry = resolve_pdf(p, d, c, online, fetch, p.is_relative_to(CHECK))
            folder = (
                rel(p.parent)
                if p.is_relative_to(ARCH) and p.parent != ARCH
                else (old or {}).get("folder")
            )
            if not folder and old and old.get("preferred"):
                folder = "馆藏/" + old["preferred"]
            if (
                entry
                and not folder
                and not p.is_relative_to(DRAFT)
                and sum(
                    any(w in entry["title"].casefold() for w in words) for words in custom.values()
                )
                > 1
            ):
                reason = "命中多个目录，请手动选择一个。"
                entry = None
            if not entry:
                if sha(p) != k:
                    raise RuntimeError("文件正在变化，请下载完成后再更新 " + p.name)
                source = (old or {}).get("source") or rel(p)
                target = relocate(p, CHECK)
                pending.append(
                    dict(
                        id=k,
                        path=rel(target),
                        name=target.name,
                        reason=reason,
                        retry=retry,
                        source=source,
                        folder=folder,
                        n=d.get("n"),
                        title=d.get("title", ""),
                        preferred=(folder or "").removeprefix("馆藏/"),
                    )
                )
                print("待核对", target.name, reason)
                continue
            r = dict(
                entry,
                id=k,
                n=d["n"],
                files={k: [ROOT.name + "/" + ((old or {}).get("source") or rel(p))]},
                tags=[],
            )
            lead = clean(d["pages"][0])[:1100]
            r["draft"] = (
                p.is_relative_to(DRAFT)
                or r["source"] in ("arxiv", "ssrn", "manuscript", "hal", "preprint")
                or bool(
                    re.search(
                        r"journal pre-proof|accepted manuscript(?! online)|preprint submitted|under consideration for publication|^HAL Id:",
                        lead,
                        re.I,
                    )
                )
            )
            r["added"] = datetime.datetime.now().isoformat(timespec="microseconds")
            current = next((o for o in rows if same(r, o)), None)
        if current:
            original = ROOT / current["path"]
            if sha(original) != current["id"]:
                raise RuntimeError("馆藏内容有变化，请核对 " + current["path"])
            if k in known or not (current.get("draft") and not r.get("draft")):
                relocate(p, DUP)
                print("重复未入库", p.name, "→", current["path"])
                skipped += 1
                continue
        folder = target_folder(r, p, old, custom)
        if current and not p.is_relative_to(ARCH) and original.is_relative_to(DRAFT):
            folder = ARCH / original.parent.relative_to(DRAFT)
        if r.get("draft"):
            folder = DRAFT / folder.relative_to(ARCH)
        if folder.resolve() != folder:
            raise ValueError("不支持链接目录")
        folder.mkdir(exist_ok=True, parents=True)
        target = dest(r, reserved, folder, p)
        if sha(p) != k:
            raise RuntimeError("文件正在变化 " + p.name)
        if p != target:
            p.rename(target)
        backup = None
        try:
            place(r, target)
            if current:
                backup = relocate(original, DUP)
                r["files"].update(current["files"])
                if current.get("attachment"):
                    r["attachment"] = current["attachment"]
                rows[rows.index(current)] = r
            else:
                rows.append(r)
            save(DB, state)
        except Exception:
            if backup:
                backup.rename(original)
            if p != target:
                target.rename(p)
            raise
        for h in r["files"]:
            known[h] = r
        new += 1
        changes.append(dict(old=p.name, new=target.name, why=r["why"]))
        print("已归档", r["path"])
    state["pending"] = pending
    save(DB, state)
    drafts = sum(bool(r.get("draft")) for r in rows)
    message = f"新增或更新 {new} 篇，重复跳过 {skipped} 份，待核对 {len(pending)} 份。正式馆藏 {len(rows) - drafts} 篇，待发表 {drafts} 篇。"
    print(message)
    return dict(message=message, changes=changes)


def change(action, key):
    return transfer(ROOT, state_from_disk(), action, key, lambda state: save(DB, state))
