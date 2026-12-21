"""可移动版文献库。数据始终在程序旁，页面只接受本机同源请求。"""

import csv
import ctypes
import datetime
import io
import json
import logging
import msvcrt
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
import winreg
from http.server import ThreadingHTTPServer
from pathlib import Path

import labels
from naming import PREFIX, abbrev, dest, safe, same
from scan import ARCH, DATA, INBOX, ROOT, load, save, sha
from trash_actions import trash_view
from update import (
    CHECK,
    DB,
    DRAFT,
    DUP,
    change,
    place,
    relocate,
    rules,
    state_from_disk,
    target_folder,
    update,
)

TOKEN = secrets.token_hex(32)
TEMPLATE = Path(__file__).with_name("portable.html").read_text("utf8")
GUARD = threading.Lock()
logging.disable(logging.CRITICAL)


def inside(path):
    if path.resolve() != path or not path.is_relative_to(ROOT):
        raise ValueError("不支持链接或库外路径")
    return path


def folder(name):
    if not name:
        return inside(ARCH)
    for part in name.split("/"):
        if not part or safe(part) != part or part in (".", "..") or os.path.isreserved(part):
            raise ValueError("目录名无效")
    return inside(ARCH / name)


def catalog():
    state = state_from_disk()
    for r in state["rows"] + state["pending"]:
        r["absolute"] = str(inside(ROOT / r["path"]))
        r["projects"] = [r["group"]] if r.get("group") else []
        r["aliases"] = [k for k in r.get("files", {}) if k != r["id"]]
    for r in state["pending"]:
        r["source"] = ""
    state["folders"] = [
        p.relative_to(ARCH).as_posix()
        for p in ARCH.rglob("*")
        if p.is_dir() and not p.is_symlink() and not p.is_junction()
    ]
    state["trash"] = trash_view(ROOT, state)
    return state


def complete(req):
    state = state_from_disk()
    item = next((x for x in state["pending"] if x["id"] == req["id"]), None)
    if not item or not item.get("n"):
        raise ValueError("请重新更新文献库")
    p = inside(ROOT / item["path"])
    if not p.is_relative_to(CHECK) or p.suffix.lower() != ".pdf" or sha(p) != item["id"]:
        raise ValueError("原文件已改变，请更新后重试")
    r = {key: req[key].strip() for key in ("title", "year", "source", "surname", "kind")}
    if (
        not all(r.values())
        or not re.fullmatch(r"\d{4}", r["year"])
        or r["kind"] not in PREFIX
        or not safe(r["title"])
        or not safe(r["surname"])
    ):
        raise ValueError("请核对题名、作者、年份和类型")
    r["source"] = abbrev(dict(doi="", journal=r["source"]))
    if not r["source"]:
        raise ValueError("请用英文或数字填写来源简称")
    r.update(
        n=item["n"],
        draft=bool(req["draft"]),
        id=item["id"],
        why="手工核对",
        files={item["id"]: [item["path"]]},
        added=datetime.datetime.now().isoformat(),
        tags=[],
    )
    if req.get("folder"):
        target = folder(req["folder"])
    else:
        target = target_folder(r, p, None, rules())
    if r["draft"]:
        target = DRAFT / target.relative_to(ARCH)
    existing = next((x for x in state["rows"] if same(x, r)), None)
    upgrade = existing and existing.get("draft") and not r["draft"]
    backup = None
    if existing and not upgrade:
        q = relocate(p, DUP)
        result = "重复"
    else:
        inside(target).mkdir(exist_ok=True, parents=True)
        q = dest(r, set(), target, p)
        p.rename(q)
        result = "入库"
    try:
        if result == "入库":
            if upgrade:
                orig = inside(ROOT / existing["path"])
                if sha(orig) != existing["id"]:
                    raise ValueError("原文件已变化")
                backup = relocate(orig, DUP)
                r["files"].update(existing["files"])
                state["rows"].remove(existing)
            place(r, q)
            state["rows"].append(r)
        state["pending"].remove(item)
        save(DB, state)
    except Exception:
        if backup:
            backup.rename(orig)
        q.rename(p)
        raise
    return dict(message=result)


def open_pdf(key):
    db = load(DB)
    item = next((r for r in db["rows"] + db["pending"] if r["id"] == key), None)
    if not item:
        raise ValueError("文献已移动，请刷新")
    p = inside(ROOT / item["path"])
    if p.suffix.lower() != ".pdf" or not p.is_file():
        raise ValueError("文件已移动，请更新")
    for exe in ["Acrobat.exe", "AcroRd32.exe"]:
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                app = Path(
                    winreg.QueryValue(
                        hive, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + exe
                    ).strip('"')
                )
            except OSError:
                continue
            if app.name.casefold() == exe.casefold() and app.is_file():
                subprocess.Popen([str(app), str(p)])
                return
    os.startfile(p)


def sheet():
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(["路径", "题名", "年份", "第一作者", "来源", "类型", "方向", "主题", "DOI"])
    for row in catalog()["rows"]:
        writer.writerow(
            [
                row.get(k, "")
                for k in [
                    "absolute",
                    "title",
                    "year",
                    "surname",
                    "source",
                    "kind",
                    "group",
                    "topic",
                    "doi",
                ]
            ]
        )
    return buf.getvalue().encode("utf-8-sig")


class Handler(labels.Handler):
    def allowed(self):
        return (
            self.headers.get("Host") == self.server.addr
            and self.headers.get("Origin") in (None, self.server.url)
            and self.headers.get("Sec-Fetch-Site") in (None, "same-origin", "none")
        )

    def reply(self, status, obj, ctype="application/json"):
        data = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            return self.reply(403, {})
        try:
            if self.path == "/":
                data = json.dumps(catalog(), ensure_ascii=False, separators=(",", ":")).replace(
                    "<", r"\u003c"
                )
                body = TEMPLATE.replace("/*LOCAL_KEY*/", TOKEN).replace("/*CATALOG*/", data)
                return self.reply(200, body.encode(), "text/html")
            if self.path == "/labels":
                return self.request_labels(False)
            if self.path == "/catalog.csv":
                return self.reply(200, sheet(), "text/csv")
            if self.path == "/favicon.ico":
                return self.reply(204, b"")
            self.reply(404, {})
        except Exception as exc:
            self.reply(500, dict(error=str(exc)[:240]))

    def file_action(self, data):
        if not isinstance(data, dict):
            raise ValueError("请求格式无效")
        if self.path == "/folder":
            p = {
                "inbox": INBOX,
                "lib": ARCH,
                "root": ROOT,
                "check": CHECK,
                "trash": ROOT / "垃圾箱",
            }[data["name"]]
            os.startfile(inside(p))
            return {}
        if self.path == "/open":
            open_pdf(data["id"])
            return {}
        if not GUARD.acquire(False):
            raise ValueError("正在整理，请稍后再试")
        try:
            if self.path == "/new":
                name = data["name"]
                if (
                    "/" in name
                    or not name
                    or name.startswith("@")
                    or name in ("全部文献", "我的收藏", "待发表", "待核对", "垃圾箱")
                ):
                    raise ValueError("请换一个目录名")
                parent = folder(data.get("parent", ""))
                if not parent.is_dir():
                    raise ValueError("上级目录不存在")
                path = folder("/".join(filter(None, [data.get("parent"), name])))
                path.mkdir()
                words = data.get("keywords", "").strip()
                if words:
                    (path / "关键词.txt").write_text(words, "utf8")
                return dict(message="已创建")
            if self.path == "/update":
                return update(bool(data.get("online", True)))
            if self.path == "/complete":
                return complete(data)
            if self.path in ("/trash", "/restore"):
                return change(self.path[1:], data["id"])
            if self.path == "/exit":
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return {}
            raise ValueError("未知操作")
        except Exception as exc:
            raise ValueError(str(exc) or "操作失败，请刷新页面核对") from exc
        finally:
            GUARD.release()


def serve():
    for path in (ROOT, DATA, INBOX, ARCH, DRAFT, CHECK, DUP, ROOT / "垃圾箱"):
        inside(path).mkdir(exist_ok=True)
    status = DATA / "运行中.json"
    browse = "--no-browser" not in sys.argv
    with (DATA / "运行锁").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            for _ in range(20):
                if status.exists():
                    port = int(load(status)["port"])
                    if 0 < port <= 65535:
                        if browse:
                            webbrowser.open(f"http://127.0.0.1:{port}/")
                        return
                time.sleep(0.1)
            raise ValueError("请检查运行状态")
        if not labels.FILE.exists():
            if labels.BACKUP.exists():
                raise ValueError("项目标签缺失，请检查备份")
            labels.atomic_write(labels.FILE, labels.encode(dict(groups=[], items={}, stars=[])))
        labels.read()
        if not DB.exists():
            save(DB, dict(rows=[], pending=[]))
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.addr = "%s:%d" % server.server_address
            server.url = "http://" + server.addr
            server.secret = TOKEN.encode()
            save(status, dict(port=server.server_port))
            try:
                if browse:
                    webbrowser.open(server.url + "/")
                server.serve_forever(poll_interval=0.25)
            finally:
                status.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        serve()
    except Exception as exc:
        if sys.stderr is not None:
            raise
        ctypes.windll.user32.MessageBoxW(0, str(exc), "文献库启动失败", 16)
