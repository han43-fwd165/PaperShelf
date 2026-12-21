import hashlib
import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

ROOT = (
    Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    / "我的文献库"
)
DATA = ROOT / "数据"
INBOX = ROOT / "待导入"
ARCH = ROOT / "馆藏"


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def load(p, default=None):
    return json.loads(p.read_text(encoding="utf8")) if p.exists() else default


def save(p, data):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8")
    tmp.replace(p)


def inspect(p):
    try:
        with p.open("rb") as f:
            d = PdfReader(f, strict=False)
            if d.is_encrypted and not d.decrypt(""):
                raise ValueError("PDF 加密")
            if not len(d.pages):
                raise ValueError("没有可读页")
            m = d.metadata or {}
            pages = [(d.pages[i].extract_text() or "")[:6500] for i in range(min(3, len(d.pages)))]
            xml = d.trailer["/Root"].get("/Metadata")
            raw = xml.get_object().get_data().decode("utf8", "replace") if xml else ""
            return dict(
                n=len(d.pages),
                pages=pages,
                links=[],
                xml=re.findall(r"<(?:prism|pdfx):doi>([^<]+)", raw),
                prism=dict(re.findall(r"<prism:(publicationName|coverDate)>([^<]+)", raw)),
                **{
                    k: str(m.get("/" + k.title()) or "")
                    for k in ("title", "author", "subject", "keywords")
                },
            )
    except Exception as e:
        return {"error": str(e)}
