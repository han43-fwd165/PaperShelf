"""在 Windows 上构建空白的便携版。发布文件只取自下方清单。"""

import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"


def build():
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--clean",
            "--noconfirm",
            "--onefile",
            "--windowed",
            "--noupx",
            "--name",
            "文献库",
            "--add-data",
            "portable.html:.",
            "portable.py",
        ],
        check=True,
        cwd=ROOT,
    )
    files = [
        DIST / "文献库.exe",
        ROOT / "先读我 - 使用说明.txt",
        ROOT / "第三方组件许可.txt",
        ROOT / "LICENSE",
    ]
    archive = DIST / "PaperShelf-Windows-x64.zip"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        for path in files:
            z.write(path, "PaperShelf/" + path.name)
    print(archive)


if __name__ == "__main__":
    build()
