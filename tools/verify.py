"""Check the reviewed source, page order, note text, return links and index."""

from collections import Counter
from copy import deepcopy
from html import escape as esc
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from common import check, edition_path, load

cfg = load("structure.json")
policy = load("quality.json")
pages = load("pages.json")
ordered = [p["pdf"] for p in pages if p["method"] != "blank" and p["pdf"] >= min(cfg["front"])]
check([p["pdf"] for p in pages] == list(range(1, policy["count"] + 1)), "scan sequence")
check([p["pdf"] for p in pages if p["method"] == "blank"] == policy["white"], "blanks")
check(all(p["method"] in ("blank", "visual") for p in pages), "unreviewed page")
check(all(p["body"] for p in pages if p["pdf"] in ordered), "empty reading leaf")
exceptions = {str(p["pdf"]): p["issues"] for p in pages if p["issues"]}
check(
    exceptions == {n: [["note-pairs", *v]] for n, v in policy["note_exceptions"].items()},
    ("new exceptions", exceptions),
)
html = edition_path("html").read_text(encoding="utf-8")
check(f'href="{esc(cfg["source"])}#page={ordered[0]}"' in html, "missing facsimile link")
web = html.split("<main>", 1)[1].split("</main>", 1)[0]
tree = ET.fromstring("<root>" + web + "</root>")
flat = lambda node: " ".join("".join(node.itertext()).split())
check(
    [int(m[1:]) for node in tree.iter() if re.fullmatch(r"p[0-9]+", m := node.get("id", ""))]
    == ordered,
    "missing or reordered folio",
)
epubtype = "{http://www.idpf.org/2007/ops}type"


def references(node):
    return [
        (el.get("id"), el.get("href", "").split("#")[-1])
        for el in node.iter()
        if el.get("id") or el.get("href")
    ]


def verify_notes(chapter, web_part):
    # Compare main text after removing only the approved note elements.
    # Anything outside an aside is still in the Apple Books reading flow.
    calls = {a.get("href")[1:]: a.get("id") for a in chapter.iter() if a.get(epubtype) == "noteref"}
    web_body = deepcopy(web_part)
    expected = {}
    for group in web_body.findall('./section[@class="notes"]'):
        for el in group.findall("./aside"):
            expected[el.get("id")] = el
        web_body.remove(group)
    notes = chapter.findall('./*[@class="booknote"]')
    check([note.get("id") for note in notes] == list(expected), "missing or reordered EPUB notes")
    check(set(calls) <= expected.keys(), "missing popup")
    for note in notes:
        ident = note.get("id")
        n, num = ident[1:].split("-")
        owner = pages[int(n) - 1]
        label = note.find('./{*}p/{*}span[@class="note-label"]')
        mark = cfg["note_marks"].get(n, {}).get(num, num)
        check(flat(label) == f"p. {owner['label']} · {mark}.", ("note label", ident))
        link = label.find("./{*}a")
        if ident in calls:
            check(
                note.tag.endswith("}aside") and note.get(epubtype) == "footnote",
                ("not a popup", ident),
            )
            check(
                link.get("href") == "#" + calls[ident] and link.get("role") == "doc-backlink",
                ("return", ident),
            )
        else:
            check(
                note.tag.endswith("}div")
                and note.get(epubtype) is None
                and link.get("href") == "#p" + n,
                ("unreachable uncalled note", ident),
            )
        carry = [k for k, v in cfg["carry"].items() if v == [int(n), int(num)]]
        check(
            [s.get("id") for s in note.iter() if s.get("id", "").startswith("c")]
            == ["c" + k for k in carry],
            ("misplaced continuation", ident),
        )
        # Compare actual note text with every source fragment in reading order.
        original = owner["notes"][num]
        for k in carry:
            part = pages[int(k) - 1]["carry"]
            if original.count("«") > original.count("»"):
                part = part.removeprefix("«")
            original = original.rstrip("*").removesuffix("-") + part
        printed = "".join(note.itertext()).removeprefix("".join(label.itertext()))
        check(
            re.sub(r"\s", "", printed) == re.sub(r"[\s*]", "", original), ("EPUB note text", ident)
        )
        chapter.remove(note)
    check(flat(web_body) == flat(chapter), ("EPUB/HTML main text", web_part.get("id")))
    check(references(web_body) == references(chapter), ("EPUB/HTML main links", web_part.get("id")))
    check(
        not any(el.get("class") in ("carry", "suite", "notes") for el in chapter.iter()),
        "stray EPUB note scaffolding",
    )


with ZipFile(edition_path("epub")) as z:
    check(z.testzip() is None, "damaged EPUB")
    sections = list(tree)
    check(len(sections) == len(cfg["parts"]), "web chapters")
    for section, key in zip(sections, cfg["parts"], strict=True):
        epub = ET.fromstring(z.read("s" + key + ".xhtml")).find("./{*}body")
        check(len(epub) == 1, ("extra EPUB content", key))
        verify_notes(epub[0], section)
text = flat(tree)
broken = re.findall(r".{0,30}(?:[#$*]|§REF|\w- [a-zéàèêùî]).{0,30}", text)
check(not broken, ("unresolved markup or broken word", broken[:10]))
for phrase in policy["checks"]:
    check(phrase in text, ("check reading", phrase))
ids = {el.get("id"): el for el in tree.iter() if el.get("id")}
linked = locators = 0
for el in tree.iter("a"):
    target = el.get("href")[1:]
    if el.get("class") == "call":
        linked += 1
        check(ids[target].find(".//a").get("href") == "#" + el.get("id"), ("bad return", target))
    if el.get("class") == "loc":
        locators += 1
        check(ids[target].get("title") == el.text, ("wrong index destination", el.text))
check(all("c" + n in ids for n in cfg["carry"]), "note continuation")
counts = Counter(p["method"] for p in pages)
report = dict(
    scans=len(pages),
    visual=counts["visual"],
    blank=counts["blank"],
    reading=len(ordered),
    numbered=sum(bool(p["label"]) for p in pages),
    notes=sum(len(p["notes"]) for p in pages),
    paired=linked,
    continuations=len(cfg["carry"]),
    index_links=locators,
    corrections=sum(len(p["changes"]) for p in pages),
    note_exceptions=policy["note_exceptions"],
)
print("Verified", report)
