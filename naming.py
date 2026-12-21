import html
import re
import unicodedata


def clean(s):
    return " ".join(
        unicodedata.normalize("NFKC", html.unescape(re.sub(r"<[^>]+>", "", s)))
        .replace("\xad", "")
        .split()
    )


def doi(d):
    if not d.get("pages"):
        return ""
    ar = re.search(
        r"(?im)^\s*(?:arxiv:|10\.48550/arxiv\.)(\d{4}\.\d{4,5})(?:v\d+)?\b", d["pages"][0]
    )
    if ar:
        return "arxiv:" + ar[1]
    for s in [
        *d["xml"],
        d["subject"],
        d["pages"][0],
        *d["links"][:1],
        d["pages"][1][:1800] if len(d["pages"]) > 1 else "",
    ]:
        s = unicodedata.normalize("NFKC", s).replace("\xad", "").replace("–", "-")
        s = re.sub(r"([./-])\s*\n\s*(?=[\w])", r"\1", s)
        m = re.search(r"10\.\d{4,9}\s*/\s*[-a-zA-Z0-9._;()/:+<>]+", s)
        if m:
            val = re.sub(r"\s+", "", m[0]).lower().rstrip(".,:;>_")
            if val.endswith(")") and val.count("(") < val.count(")"):
                val = val[:-1]
            val = val.removesuffix(".keywords").split("/-/dcsupplemental")[0].split("/suppl")[0]
            if val == "10.3390/polym" and (code := re.search(r"10.3390/polym\s+(\d{8})", s, re.I)):
                val += code[1]
            if len(val) > 10:
                return val
    return ""


PREFIX = {
    "论文": "",
    "综述": "Review-",
    "专著": "Book-",
    "博士论文": "Thesis-PhD-",
    "硕士论文": "Thesis-Master-",
    "学士论文": "Thesis-Bachelor-",
    "研究报告": "Project-",
    "其他文档": "Document-",
}
JOURNALS = {
    "Langmuir": "langmuir",
    "Physical Review Fluids": "prfluids",
    "Physical Review E": "pre",
    "Physical Review Letters": "prl",
    "Physics of Fluids": "pof",
    "Journal of Computational Physics": "jcp",
    "Journal of Fluid Mechanics": "jfm",
    "Journal of Colloid and Interface Science": "jcis",
    "Nature Communications": "natcommun",
    "Nature Physics": "natphys",
    "Science Advances": "sciadv",
    "Soft Matter": "softmatter",
    "Chemical Engineering Science": "ces",
    "Chemical Engineering Journal": "cej",
    "Applied Physics Letters": "apl",
    "ACS Applied Materials & Interfaces": "acsami",
    "ACS Applied Engineering Materials": "acsaenm",
    "Proceedings of the National Academy of Sciences": "pnas",
    "Proceedings of the Combustion Institute": "proci",
    "Combustion and Flame": "combustflame",
    "Combustion Theory and Modelling": "ctm",
    "International Journal of Multiphase Flow": "ijmf",
    "International Journal of Heat and Mass Transfer": "ijhmt",
    "International Journal of Hydrogen Energy": "ijhydene",
    "Annual Review of Fluid Mechanics": "arfm",
    "Journal of Power Sources": "jps",
    "The Journal of Chemical Physics": "jchemphys",
    "The Journal of Physical Chemistry B": "jpcb",
    "The Journal of Physical Chemistry C": "jpcc",
    "Computers & Fluids": "compfluid",
    "ACS Nano": "acsnano",
    "Scientific Reports": "sciRep",
    "Electrochimica Acta": "ea",
    "Reviews of Modern Physics": "rmp",
    "Experiments in Fluids": "expfluids",
    "Nature Catalysis": "natcatal",
    "AIChE Journal": "aichej",
    "Advances in Colloid and Interface Science": "acis",
    "Progress in Energy and Combustion Science": "pecs",
    "Applied Mechanics Reviews": "amr",
    "Journal of Electroanalytical Chemistry": "jelechem",
    "Physical Chemistry Chemical Physics": "pccp",
    "Nature Reviews Physics": "natrevphys",
    "Advanced Functional Materials": "adfm",
}
JOURNALS.update(
    {
        "Chemical Communications": "chemcommun",
        "Faraday Discussions": "faradaydisc",
        "International Communications in Heat and Mass Transfer": "ichmt",
        "International Journal of Heat and Fluid Flow": "ijhff",
        "Communications Physics": "communphys",
        "Advanced Materials": "adma",
        "Nano Convergence": "nanoconverg",
        "Nanoscale Horizons": "nanoscalehoriz",
        "Nature Protocols": "natprotoc",
        "Europhysics Letters": "epl",
        "Experimental Thermal and Fluid Science": "etfs",
        "Molecular Simulation": "molsim",
    }
)


def abbrev(r):
    journal = r["journal"]
    for name, abbr in JOURNALS.items():
        if name.casefold() == journal.casefold():
            return abbr.lower()
    m = re.search(r"10\.(?:1016|1021)/(?:j\.|acs\.)?([a-z]{2,})\.", r["doi"])
    if m:
        return m[1]
    words = re.findall("[A-Za-z]+", journal.lower())
    if len(journal.split()) == 1:
        return re.sub("[^a-z0-9]", "", journal.lower())
    if len(words) <= 2:
        return "".join(words)
    return "".join(
        w[0] for w in words if w not in ("the", "of", "and", "in", "for", "on", "a", "an")
    )


def norm(x):
    return re.sub("[^a-z0-9一-鿿]", "", unicodedata.normalize("NFKD", x.casefold()))


def match(title, d):
    title = norm(title)
    body = norm(" ".join(d["pages"][:2]) + " " + d["title"])
    return bool(title) and (
        title in body
        or len(title) >= 22
        and sum(title[i : i + 9] in body for i in range(0, len(title) - 8, 6))
        >= 0.76 * len(range(0, len(title) - 8, 6))
    )


def identify(d, c):
    if d.get("error"):
        return None, d["error"]
    r = c.get(doi(d))
    if not r:
        return None, "未查到可核对的书目"
    if not match(r["title"], d):
        return None, "PDF 题名与 DOI 不匹配"
    if not r.get("surname") or not re.fullmatch(r"\d{4}", r.get("year", "")):
        return None, "缺少作者或出版年份"
    if r["type"] == "preprint":
        kind = "综述" if re.search(r"\b(review|survey)\b", r["title"], re.I) else "论文"
        return dict(r, source="arxiv", kind=kind, why="arXiv 编号与题名核对"), ""
    if not abbrev(r):
        return None, "缺少作者、年份或来源"
    if r["type"] not in (
        "journal-article",
        "proceedings-article",
        "book-chapter",
        "book",
        "monograph",
        "report",
    ):
        return None, "请确认文献类型"
    t = d["pages"][0][:650]
    if re.search(
        r"^\s*(?:\d+\s+)?(?:supplement(?:ary|al)|supporting)\s+(?:material|information)", t, re.I
    ):
        return None, "补充材料"
    if r["type"].startswith("book") or r["type"] == "monograph":
        typ = "专著"
        why = "图书或章节"
    elif (
        re.search(r"\b(?:reviews?|survey|overview)\b|综述", r["title"], re.I)
        or re.search(
            r"^(?:a[n]? )?(?:annual review|reviews of|progress in energy and combustion|advances in colloid and interface science|physics reports|polymer reviews)",
            r["journal"],
            re.I,
        )
        or re.search(
            r"^\s*(?:review(?: article| paper)?|tutorial review|critical review)\s*$",
            t,
            re.I | re.M,
        )
    ):
        typ = "综述"
        why = "题名、刊物或首页综述标记"
    elif r["type"] == "report":
        typ = "研究报告"
        why = "正式报告"
    else:
        typ = "论文"
        why = "期刊或会议论文"
    return dict(r, source=abbrev(r), kind=typ, why="DOI 与题名核对 · " + why), ""


def safe(s):
    return " ".join(re.sub(r'[\x00-\x1f<>:"/\\|?*]', " ", s).split()).rstrip(" .")


def filename(r, suffix=""):
    if r.get("original"):
        return r["original"]
    minor = {
        "a",
        "an",
        "the",
        "and",
        "to",
        "or",
        "for",
        "on",
        "in",
        "by",
        "at",
        "of",
        "as",
        "via",
        "with",
        "from",
        "into",
        "over",
        "under",
        "between",
        "through",
    }
    t = safe(r["title"])
    t = " ".join(w if w in minor and i else w[:1].upper() + w[1:] for i, w in enumerate(t.split()))
    if len(t) > 75:
        t = t[:76].rsplit(" ", 1)[0][:75].rstrip(" .,–-")
    a = safe(r["surname"]).replace(" ", "-")
    a = a.title() if a.isupper() else a[:1].upper() + a[1:]
    return (
        PREFIX[r["kind"]]
        + r["year"]
        + suffix
        + "-"
        + r["source"].lower()
        + "-"
        + a
        + "-"
        + t
        + ".pdf"
    )


def same(x, y):
    if x["id"] == y["id"]:
        return True
    if x.get("preprint") and x["preprint"] == y.get("preprint"):
        return True
    if x.get("doi") and y.get("doi"):
        return x["doi"] == y["doi"]
    return norm(x["title"]).replace("modelling", "modeling") == norm(y["title"]).replace(
        "modelling", "modeling"
    ) and norm(x["surname"]) == norm(y["surname"])


def dest(r, reserved, folder, src):
    for suffix in [""] + list("abcdefghijklmnopqrstuvwxyz"):
        p = folder / filename(r, suffix)
        if p == src:
            return p
        if str(p).lower() not in reserved and not p.exists():
            reserved.add(str(p).lower())
            return p
        if r.get("original"):
            break
    raise FileExistsError(p)


def explicit(p):
    m = re.fullmatch(
        r"(Review-|Document-|Project-|Book-|Thesis-PhD-|Thesis-Master-|Thesis-Bachelor-)?((?:18|19|20)\d{2})-([a-zA-Z0-9]+)-([^-]+)-(.{3,})",
        p.stem,
    )
    if not m:
        return None
    prefix, year, src, name, title = m.groups()
    if src.lower() in ("unknown", "nojournal") or name.lower() in ("anon", "noauthor", "unknown"):
        return None
    kind = next(k for k, v in PREFIX.items() if v == (prefix or ""))
    return dict(
        year=year,
        source=src.lower(),
        surname=name,
        title=title,
        kind=kind,
        why="按人工补全的文件名归档 · " + kind,
    )


INSTITUTES = {
    "Technische Universität Dresden": "tudresden",
    "TU Dresden": "tudresden",
    "ETH Zürich": "ethz",
    "ETH Zurich": "ethz",
    "Massachusetts Institute of Technology": "mit",
    "MIT": "mit",
    "Stanford University": "stanford",
    "University of Cambridge": "cambridge",
    "Tsinghua University": "tsinghua",
}
PUBLISHERS = {
    "Springer": "springer",
    "Wiley": "wiley",
    "Elsevier": "elsevier",
    "Cambridge University Press": "cup",
    "Oxford University Press": "oup",
    "CRC Press": "crcpress",
}


def field(text, label):
    m = re.search(r"(?im)^[ \t]*(?:" + label + r")[ \t]*[:：][ \t]*([^\r\n]+)", text)
    return clean(m[1]) if m else ""


def local_entry(d):
    """只采用 PDF 明确给出的字段。日期冲突和来源不清时交由用户核对。"""
    pages = "\n".join(d["pages"][:3])
    front = d["subject"] + "\n" + pages[:4200]
    meta = d.get("prism", {})
    title = field(front, "Title|题名") or clean(d["title"])
    author = field(front, "Authors?|作者") or clean(d["author"])
    if not title or not author or not match(title, dict(d, title="")):
        return None
    if re.match(r"(?i)^(?:untitled|microsoft word|document\d*|untitled document)\b", title):
        return None
    if re.search(r"[\u4e00-\u9fff]", title):
        return None
    evidence = title + "\n" + front[:2000] + "\n" + d["subject"]

    def named(mapping):
        hits = {
            abbr
            for name, abbr in mapping.items()
            if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", evidence, re.I)
        }
        return hits.pop() if len(hits) == 1 else ""

    source = field(front, "Journal|Source|Publication|Conference|Journal Name") or meta.get(
        "publicationName", ""
    )
    years = field(
        front, "Publication year|Year|Published(?: online)?|Publication date"
    ) or meta.get("coverDate", "")
    if not years:
        years = " ".join(
            re.findall(r"(?im)^[ \t]*(?:published\b[^\n]{0,60}?|©\s*)?((?:19|20)\d{2})\b", front)
        )
    kind = "论文"
    if re.search(
        r"(?i)\b(?:ph\.? ?d\.?|doctoral)\s+(?:thesis|dissertation)|doctor of philosophy|博士学位论文",
        evidence,
    ):
        kind = "博士论文"
    elif re.search(r"(?i)\bmaster(?:['’]s)?\s+(?:thesis|dissertation)|硕士学位论文", evidence):
        kind = "硕士论文"
    if kind in ("博士论文", "硕士论文"):
        source = named(INSTITUTES) or field(front, "University|Institution")
        if not source:
            names = re.findall(
                r"(?im)^[ \t]*([A-Za-z ]+ University(?: of [A-Za-z ]+)?|University of [A-Za-z ]+)[ \t]*$",
                front,
            )
            if len(set(names)) == 1:
                source = re.sub(r"(?i)\b(?:university|of|the)\b|[^a-z]", "", names[0])
    elif re.search(r"(?im)^\s*chapter\s+\d+|\bISBN(?:-1[03])?\b", evidence):
        kind = "专著"
        source = named(PUBLISHERS) or field(front, "Publisher")
    elif re.search(r"(?i)\b(?:review|survey)\b", title) or re.search(
        r"(?im)^\s*(?:review article|review paper|tutorial review)\s*$", front
    ):
        kind = "综述"
    elif re.search(r"(?i)\b(?:technical|project|final) report\b", evidence):
        kind = "研究报告"
        source = field(front, "Institution|Agency|Organization") or source
    elif re.search(r"(?im)^\s*(?:white paper|technical manual|user manual|patent)\s*$", evidence):
        kind = "其他文档"
        source = field(front, "Institution|Organization|Publisher") or source
    if not source and kind in ("论文", "综述"):
        candidates = []
        for name in JOURNALS:
            hit = re.search(
                r"(?im)^[ \t]*(?:Cite (?:as|this):?\s*)?("
                + re.escape(name)
                + r")(?=[ ,\t\n(]|$)([^\n]{0,100})",
                front,
            )
            if hit:
                candidates.append((hit[1], hit[2]))
        if len(candidates) == 1:
            source, tail = candidates[0]
            years = years or tail
    source = html.unescape(source).strip()
    if not years:
        years = source
    source = re.sub(r"[, ]+\(?(?:19|20)\d{2}\b.*", "", source)
    years = set(re.findall(r"\b(?:18|19|20)\d{2}\b", years))
    if len(years) != 1 or not source:
        return None
    first = re.split(r";|\s+and\s+|、", author, flags=re.I)[0].strip()
    parts = first.split(",")
    surname = parts[0].strip().split()[-1] if parts[0].strip() else ""
    surname = surname.strip(" *†‡0123456789")
    if not surname or not re.fullmatch(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", surname):
        return None
    abbr = abbrev(dict(journal=source, doi=""))
    if not abbr or len(abbr) > 38:
        return None
    return dict(
        year=years.pop(),
        source=abbr,
        journal=source,
        surname=surname,
        authors=author,
        title=title,
        kind=kind,
        why="PDF 题名、作者、出版信息核对 · " + kind,
    )


def resolve_pdf(p, d, c, online, fetch, manual=False):
    if d.get("error"):
        return None, d["error"], False
    supplied = explicit(p)
    if manual and supplied:
        return supplied, "", False
    head = d["pages"][0][:650]
    if re.search(
        r"^\s*(?:\d+\s+)?(?:supplement(?:ary|al)|supporting)\s+(?:material|information)", head, re.I
    ):
        return None, "补充材料", False
    key = doi(d)
    retry = False
    if online and key and key not in c:
        c.update(fetch([key]))
        retry = key not in c
    if c.get(key):
        entry, reason = identify(d, c)
        if entry and re.search(r"[\u4e00-\u9fff]", entry["title"]):
            return None, "中文题名，保留原名请核对", False
        return entry, reason, False
    local = local_entry(d)
    if local:
        return local, "", False
    if supplied and (not key or match(supplied["title"], d)):
        return supplied, "", False
    if retry:
        return None, "书目查询失败，下次更新重试", True
    return None, "出版信息不完整，请核对题名、年份、作者和来源", bool(key and not online)
