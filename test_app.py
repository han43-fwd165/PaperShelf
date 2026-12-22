"""在临时空目录测试源码或已解压的 Windows 程序。只使用合成的空白 PDF。"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from uuid import uuid4

from pypdf import PdfWriter

SOURCE = Path(__file__).resolve().parent
BINARY = None


class LibraryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        if BINARY:
            cmd = [shutil.copy2(BINARY, folder)]
        else:
            for name in (
                "portable.py",
                "portable.html",
                "naming.py",
                "refs.py",
                "scan.py",
                "trash_actions.py",
                "labels.py",
                "update.py",
            ):
                shutil.copy2(SOURCE / name, folder)
            cmd = [sys.executable, "-X", "utf8", "portable.py"]
        self.root = folder / "我的文献库"
        proc = subprocess.Popen([*cmd, "--no-browser"], cwd=folder)
        self.addCleanup(self.stop, proc)
        status = self.root / "数据" / "运行中.json"
        for _ in range(250):
            if status.exists():
                break
            self.assertIsNone(proc.poll(), "启动失败")
            time.sleep(0.1)
        port = json.loads(status.read_text("utf8"))["port"]
        self.url = f"http://127.0.0.1:{port}/"
        page = self.page()
        self.headers = {
            "X-Library-Key": re.search(r"const storeKey='([^']+)'", page)[1],
            "Content-Type": "application/json",
        }

    def stop(self, proc):
        if proc.poll() is None:
            try:
                if hasattr(self, "headers"):
                    self.request("exit", {})
                    self.assertEqual(proc.wait(10), 0)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()

    def page(self):
        with urllib.request.urlopen(self.url, timeout=10) as response:
            return response.read().decode()

    def catalog(self):
        return json.loads(re.search(r"const db=(.+);", self.page())[1])

    def request(self, route, data=None, **headers):
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(self.url + route, body, self.headers | headers)
        with urllib.request.urlopen(req, timeout=10) as response:
            return json.load(response)

    def test_import(self):
        db = self.catalog()
        self.assertEqual((db["rows"], db["folders"], db["pending"]), ([], [], []))
        self.request("new", dict(name="示例", keywords="Example"))
        inbox = self.root / "待导入"
        file = inbox / "2024-demo-Lin-Example Study.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=100)
        writer.write(file)
        self.request("update", dict(online=False))
        (row,) = self.catalog()["rows"]
        target = self.root / "馆藏" / "示例" / file.name
        self.assertEqual(row["absolute"], str(target))
        shutil.copy2(target, inbox / "copy.pdf")
        self.request("update", dict(online=False))
        self.assertEqual(len(self.catalog()["rows"]), 1)
        self.assertTrue((self.root / "重复与旧版本" / "copy.pdf").is_file())
        self.request("trash", dict(id=row["id"]))
        self.assertFalse(target.exists())
        self.request("restore", dict(id=self.catalog()["trash"][0]["id"]))
        self.assertTrue(target.is_file())

    def test_direction_tags(self):
        old = self.request("labels")
        data = old["data"]
        data["directionTags"] = {"示例": ["待精读", "方法"]}
        self.request("labels", data, **{"If-Match": old["version"]})
        self.assertEqual(self.request("labels")["data"], data)

    def test_directions(self):
        version = self.request("labels")["version"]
        data = {
            "directions": [
                {"name": "新方向", "source": "", "hidden": False},
                {"name": "已改名", "source": "原目录", "hidden": True},
            ],
            "groups": [],
            "items": {"a" * 64: {"projects": [], "tags": [], "directions": ["新方向"]}},
        }
        self.request("labels", data, **{"If-Match": version})
        self.assertEqual(self.request("labels")["data"], data)

    def test_folder_projects(self):
        uid = str(uuid4())
        paper = "a" * 64
        data = {
            "groups": [{"id": uid, "group": "示例", "name": "改名后的项目"}],
            "items": {paper: {"projects": [], "tags": ["精读"], "excluded": [uid]}},
            "folderProjects": {"示例/原目录": uid, "示例/已移除": None},
        }
        version = self.request("labels")["version"]
        self.request("labels", data, **{"If-Match": version})
        self.assertEqual(self.request("labels")["data"], data)

    def test_labels(self):
        labels = self.request("labels")
        self.assertEqual(labels["data"], dict(groups=[], items={}, stars=[]))
        uid = str(uuid4())
        labels["data"]["groups"].append(dict(id=uid, group="示例", name="阅读"))
        self.request("labels", labels["data"], **{"If-Match": labels["version"]})
        self.assertEqual(
            json.loads((self.root / "项目标签.json").read_text("utf8")), labels["data"]
        )


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].lower().endswith(".exe"):
        BINARY = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
