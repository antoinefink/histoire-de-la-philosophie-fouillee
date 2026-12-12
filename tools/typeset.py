"""One physical page per reading leaf. Measure the main text and footnotes independently."""

from pathlib import Path
from html import unescape
from collections import Counter
import json, re, unicodedata
import fitz
from weasyprint import HTML
from weasyprint.text.fonts import FontConfiguration
from common import check, edition_path, print_data

book = json.loads(print_data.read_text(encoding="utf-8"))
leaves = book["pages"]
front = book["front"]
stylesheet = Path(__file__).with_name("print.css").read_text()
sizes = {p["n"]: 10.5 if p["n"] >= book["index"] else 11.6 for p in leaves}
sizes[front[0]] = 12
sizes[front[2]] = 9.75
fonts = FontConfiguration()


def render(items):
    sheets = []
    for p in items:
        n = p["n"]
        kind = "index" if n >= book["index"] else "prose"
        if n in front:
            kind = ["title", "title half", "catalogue"][front.index(n)]
        header = ""
        if p["label"]:
            parity = "even" if p["label"].isdecimal() and int(p["label"]) % 2 == 0 else "odd"
            header = f'<header class="{parity}">{p["head"]}<b>{p["label"]}</b></header>'
        note = "<footer>" + p["note"] + "</footer>" if p["note"] else ""
        content = p["body"]
        if kind == "index":
            content = '<div class="columns">' + content + "</div>"
        sheets.append(
            f'<article id="p{n}" class="{kind}" style="font-size:{sizes[n]}pt">{header}<main>{content}</main>{note}</article>'
        )
    code = (
        f'<!doctype html><html lang="fr"><meta charset="utf-8"><title>{book["title"]}</title><meta name="author" content="{book["author"]}"><style>{stylesheet}</style><body>'
        + "".join(sheets)
        + "</body></html>"
    )
    doc = HTML(string=code, base_url="/out/").render(font_config=fonts)
    check(len(doc.pages) == len(items), ("pagination", len(doc.pages), len(items)))
    return doc


def measure(doc, items):
    overflow = []
    for page, p in zip(doc.pages, items, strict=True):
        n = p["n"]
        check("p" + str(n) in page.anchors, ("wrong sheet", n))
        boxes = {}
        for box in page._page_box.descendants():
            boxes.setdefault(box.element_tag, box)
        a = boxes["article"]
        m = boxes["main"]
        f = boxes.get("footer")
        end = f.position_y - 10 if f is not None else a.position_y + a.height
        gap = end - m.position_y - m.margin_height()
        if gap < -0.1:
            room = a.position_y + a.height - m.position_y
            # A change in column balancing can more than halve the measured
            # height. Re-measure before making any large change in type size.
            sizes[n] = round(sizes[n] * max(0.92, min(0.978, (room / (room - gap)) ** 0.56)), 2)
            if gap < -150 or len(items) < 6:
                print("Fit", n, "gap", round(gap, 2), "size", sizes[n], flush=True)
            overflow.append(p)
    return overflow


pending = leaves
ready = {}
for step in range(16):
    layout = render(pending)
    if not step:
        original = layout
    ready.update((p["n"], page) for p, page in zip(pending, layout.pages, strict=True))
    pending = measure(layout, pending)
    print("Pass", step + 1, "remaining", len(pending), "min pt", min(sizes.values()), flush=True)
    if not pending:
        break
check(
    not pending and min(sizes.values()) >= 8.25,
    ("layout failure", sorted(sizes.items(), key=lambda x: x[1])[:10]),
)
layout = original.copy([ready[p["n"]] for p in leaves])
check(not measure(layout, leaves), "collision")
layout.write_pdf("/tmp/book.pdf")
doc = fitz.open("/tmp/book.pdf")
check(len(doc) == len(leaves), "sheet count")
for page in doc:
    page.set_cropbox(fitz.Rect(0, 0, page.rect.width, 720))
doc.set_toc(
    [[1, unescape(p["head"]), i + 1] for i, p in enumerate(leaves) if p["n"] in book["order"]]
)
first_roman = next(i for i, p in enumerate(leaves) if p["label"] == "I")
first_arabic = next(i for i, p in enumerate(leaves) if p["label"] == "1")
doc.set_page_labels(
    [
        {"startpage": 0, "prefix": "· ", "style": "D", "firstpagenum": 1},
        {"startpage": first_roman, "prefix": "", "style": "R", "firstpagenum": 1},
        {"startpage": first_arabic, "prefix": "", "style": "D", "firstpagenum": 1},
    ]
)
pdf = edition_path("pdf")
doc.save(pdf, garbage=4, deflate=True)
doc.close()
doc = fitz.open(pdf)


def chars(s):
    return Counter(c for c in unicodedata.normalize("NFKC", s).casefold() if c.isalnum())


link_count = 0
for i, p in enumerate(leaves):
    n = p["n"]
    page = doc[i]
    if p["label"]:
        check(page.get_label() == p["label"], ("page label", n, page.get_label()))
    expected = chars(unescape(re.sub(r"<[^>]+>", "", p["body"] + p["note"])))
    extracted = page.get_text()
    lost = sum((expected - chars(extracted)).values())
    links = page.get_links()
    check(all(0 <= a.get("page", -1) < len(leaves) for a in links), ("link", n))
    check(
        all(
            20 < b[0] < b[2] < page.rect.width - 20 and 15 < b[1] < b[3] < page.rect.height - 15
            for b in page.get_text("blocks")
            if b[6] == 0
        ),
        ("bounds", n),
    )
    check(lost == 0, ("text loss", n, lost))
    link_count += len(links)
print("PDF", len(doc), "pages,", len(doc.get_toc()), "bookmarks,", link_count, "links")
