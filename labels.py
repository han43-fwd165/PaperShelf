import hashlib
import json
import os
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler

from scan import DATA, ROOT

FILE = ROOT / "项目标签.json"
BACKUP = DATA / "项目标签.上次保存.json"
LIMIT = 8 * 1024 * 1024
LOCK = threading.Lock()


def validate(obj):
    def require(condition):
        if not condition:
            raise ValueError("请检查项目标签的格式")

    def line(v):
        return isinstance(v, str) and 0 < len(v.strip()) <= 512

    def strings(seq):
        return isinstance(seq, list) and all(line(v) for v in seq)

    allowed = {"groups", "items", "stars", "directionTags", "folderProjects", "directions"}
    require(isinstance(obj, dict) and set(obj) <= allowed)
    require(isinstance(obj.get("groups"), list) and isinstance(obj.get("items"), dict))
    names, ids = set(), set()
    for g in obj["groups"]:
        require(isinstance(g, dict) and set(g) == {"group", "name", "id"})
        require(line(g["group"]) and line(g["name"]) and line(g["id"]))
        require(re.fullmatch("[a-f0-9-]{36}", g["id"]) and g["id"] not in ids)
        pair = (g["group"], g["name"])
        require(pair not in names)
        names.add(pair)
        ids.add(g["id"])
    for k, v in obj["items"].items():
        require(re.fullmatch("[a-f0-9]{64}", k) and isinstance(v, dict))
        require({"tags", "projects"} <= set(v) <= {"tags", "projects", "excluded", "directions"})
        require(strings(v.get("directions", [])))
        require(strings(v["tags"]) and strings(v["projects"]) and strings(v.get("excluded", [])))
        require(set(v["projects"]) <= ids and set(v.get("excluded", [])) <= ids)
    links = obj.get("folderProjects", {})
    require(isinstance(links, dict))
    for path, target in links.items():
        require(line(path) and "/" in path)
        require(target is None or (line(target) and target in ids))
    stars = obj.get("stars", [])
    require(strings(stars) and all(re.fullmatch("[a-f0-9]{64}", k) for k in stars))
    presets = obj.get("directionTags", {})
    require(isinstance(presets, dict))
    for group, tags in presets.items():
        require(line(group) and strings(tags) and len(tags) == len(set(tags)))
    directions = obj.get("directions", [])
    require(isinstance(directions, list))
    titles, sources = set(), set()
    for entry in directions:
        require(isinstance(entry, dict) and set(entry) == {"name", "source", "hidden"})
        name, source = entry["name"], entry["source"]
        require(line(name) and name not in titles and isinstance(entry["hidden"], bool))
        require(source == "" or (line(source) and source not in sources))
        titles.add(name)
        sources.add(source)
    return obj


def encode(obj):
    return (json.dumps(validate(obj), ensure_ascii=False, indent=2) + "\n").encode("utf8")


def atomic_write(path, content):
    tmp = path.with_name(path.name + ".tmp")
    try:
        with tmp.open("wb") as out:
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def read():
    raw = FILE.read_bytes()
    obj = validate(json.loads(raw.decode("utf-8-sig")))
    return raw, dict(version=hashlib.sha256(raw).hexdigest(), data=obj)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def request_labels(self, write):
        if not self.allowed() or not secrets.compare_digest(
            self.headers.get("X-Library-Key", "").encode(), self.server.secret
        ):
            return self.reply(403, {"error": "本机连接验证失败，请刷新文献库"})
        try:
            if write:
                n = int(self.headers.get("Content-Length", 0))
                if not 0 < n <= LIMIT or self.headers.get_content_type() != "application/json":
                    return self.reply(400, {"error": "数据大小或格式无效"})
                data = json.loads(self.rfile.read(n))
                if self.path != "/labels":
                    return self.reply(200, self.file_action(data))
                proposed = encode(data)
                if len(proposed) > LIMIT:
                    return self.reply(413, {"error": "项目标签数据超过 8 MB"})
            with LOCK:
                raw, current = read()
                if write:
                    if self.headers.get("If-Match") != current["version"]:
                        return self.reply(
                            409, {"error": "其他窗口已更新分类。本次未保存，请刷新后再编辑。"}
                        )
                    if raw != proposed:
                        atomic_write(BACKUP, raw)
                        atomic_write(FILE, proposed)
                        _, current = read()
            self.reply(200, current)
        except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError) as exc:
            if self.path != "/labels":
                return self.reply(400, {"error": str(exc)[:390]})
            self.reply(
                500, {"error": "未能读写项目标签.json，请检查文件格式和写入权限。" + str(exc)[:100]}
            )

    def do_POST(self):
        self.request_labels(True)
