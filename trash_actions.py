"""按文献编号移动文件，只在本库中操作。"""

import datetime
import hashlib
import uuid
from pathlib import Path


def trash_view(root, state):
    return [
        dict(
            id=item["key"],
            name=item["record"].get("title") or item["record"].get("name"),
            absolute=str(root / item["path"]),
            original=item["record"]["path"],
            time=item["time"],
        )
        for item in state.get("trash", [])
        if (root / item["path"]).is_file()
    ]


def checked(root, path, allowed):
    p = root / path
    if (
        p.suffix.lower() != ".pdf"
        or p.resolve() != p
        or not p.is_relative_to(root)
        or p.relative_to(root).parts[0] not in allowed
        or p.is_symlink()
    ):
        raise ValueError("文件不在允许操作的文献目录中")
    return p


def transfer(root, state, action, key, commit):
    entries = state.setdefault("trash", [])
    if action == "trash":
        hits = [
            (group, row)
            for group in ("rows", "pending")
            for row in state[group]
            if row["id"] == key
        ]
        if len(hits) != 1:
            raise ValueError("文献已变动，请更新后重试")
        group, row = hits[0]
        now = datetime.datetime.now()
        uid = uuid.uuid4().hex
        name = Path(row["path"]).name
        item = dict(
            key=uid,
            record=row,
            group=group,
            time=now.strftime("%Y-%m-%d %H:%M:%S"),
            path=f"垃圾箱/{now:%Y%m%d-%H%M%S}-{uid[:8]}/{name}",
        )
    elif action == "restore":
        item = next((x for x in entries if x["key"] == key), None)
        if not item:
            raise ValueError("此文献已不在垃圾箱，请刷新")
        group, row = item["group"], item["record"]
        if any(
            r["id"] == row["id"]
            or row["id"] in r.get("files", {})
            or (row.get("doi") and r.get("doi") == row["doi"])
            for r in state["rows"] + state["pending"]
        ):
            raise ValueError("文献已重新收录，未覆盖现有文件")
    else:
        raise ValueError("不支持的操作")
    original = checked(root, row["path"], {"馆藏", "待发表", "待核对"})
    removed = checked(root, item["path"], {"垃圾箱"})
    src, dst = (original, removed) if action == "trash" else (removed, original)
    if not src.is_file():
        raise ValueError("原文件已移动，请更新后重试")
    if dst.exists():
        raise ValueError("目标已存在同名文件，未覆盖")
    with src.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != row["id"]:
            raise ValueError("文件内容已改变，已停止移动")
    dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)
    try:
        if action == "trash":
            state[group].remove(row)
            entries.insert(0, item)
        else:
            entries.remove(item)
            state[group].append(row)
        commit(state)
    except Exception:
        dst.rename(src)
        raise
    if action == "restore" and not any(src.parent.iterdir()):
        try:
            src.parent.rmdir()
        except OSError:
            pass
    return dict(
        message="已移入项目垃圾箱" if action == "trash" else "已恢复到原目录",
        trash=trash_view(root, state),
    )
