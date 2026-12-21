import json
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from naming import clean
from scan import DATA


class Citation(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and a.get("name", "").startswith("citation_") and "content" in a:
            self.fields.setdefault(a["name"][9:], []).append(a["content"])


def get(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "LocalPaperCatalog/1.1 (bibliographic lookup)"}
    )
    with urllib.request.urlopen(req, timeout=12) as res:
        return res.read()


def lookup(key):
    if key.startswith("arxiv:"):
        url = "https://arxiv.org/abs/" + key[6:]
        meta = Citation()
        meta.feed(get(url).decode("utf8"))
        authors = meta.fields["author"]

        def field(name):
            return meta.fields[name][0]

        if field("arxiv_id") != key[6:]:
            raise ValueError("arXiv 编号不一致")
        return dict(
            title=clean(field("title")),
            year=field("date")[:4],
            surname=authors[0].split(",")[0],
            authors=" / ".join(authors[:40]),
            type="preprint",
            ref=url,
            preprint=key,
        )
    raw = get("https://api.crossref.org/works/" + urllib.parse.quote(key, safe="/"))
    x = json.loads(raw)["message"]
    if x["DOI"].lower() != key.lower():
        raise ValueError("DOI 不一致")
    date = x.get("published-print") or x.get("published") or x.get("issued")
    authors = x.get("author") or [{}]
    return dict(
        doi=x["DOI"].lower(),
        title=clean((x.get("title") or [""])[0]),
        year=str(date["date-parts"][0][0]) if date else "",
        journal=clean((x.get("container-title") or [""])[0] or x.get("publisher", "")),
        surname=authors[0].get("family", ""),
        authors=", ".join(
            " ".join(filter(None, [a.get("given"), a.get("family")])) for a in authors[:40]
        ),
        type=x.get("type", ""),
        publisher=x.get("publisher", ""),
    )


def cache():
    return (
        {
            k: v
            for k, v in (
                json.loads(line)
                for line in (DATA / "crossref.jsonl").read_text(encoding="utf8").splitlines()
            )
        }
        if (DATA / "crossref.jsonl").exists()
        else {}
    )


def fetch(keys):
    known = cache()
    with (DATA / "crossref.jsonl").open("a", encoding="utf8") as f:
        for i, k in enumerate(dict.fromkeys(keys)):
            if not k or k in known:
                continue
            start = time.monotonic()
            try:
                v = lookup(k)
                print(json.dumps([k, v], ensure_ascii=False), file=f, flush=True)
                known[k] = v
            except (OSError, TypeError, ValueError, KeyError, IndexError) as e:
                print("查询失败", k, e, flush=True)
            time.sleep(max(0, (3.1 if k.startswith("arxiv:") else 0.23) + start - time.monotonic()))
    return known
