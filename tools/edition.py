"""Build the EPUB, HTML, plain text and input to the PDF typesetter."""

from collections import defaultdict
from html import escape as esc
from pathlib import Path
from string import Template
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED
import base64
import hashlib
import json
import re

from PIL import Image
from common import book, check, edition_path, load, out, print_data

assets = Path(__file__).parent
out.mkdir()
cfg = load("structure.json")
saved = load("pages.json")
# Note numbers are strings in the JSON file but integers in the call mapping.
pages = {p["pdf"]: {**p, "notes": {int(i): s for i, s in p["notes"].items()}} for p in saved}
chapters = {int(k): v for k, v in cfg["parts"].items()}
order = list(chapters)
active = [n for n, p in pages.items() if p["body"] and n >= min(order)]
cover = book / "cover.png"
section = {n: max(k for k in order if k <= n) for n in active}
by_label = {pages[n]["label"]: n for n in active if pages[n]["label"]}
check(len(by_label) == sum(bool(pages[n]["label"]) for n in active), "duplicate printed labels")
title, author = map(esc, (cfg["title"], cfg["author"]))
namespace = 'xmlns:epub="http://www.idpf.org/2007/ops"'
anchors = defaultdict(list)
links = defaultdict(list)
continuations = defaultdict(list)
for n in active:
    if pages[n]["carry"]:
        owner, num = cfg["carry"][str(n)]
        continuations[owner, num].append(n)
for n in active:
    for k in pages[n]["notes"]:
        mark = int(cfg.get("ref_marks", {}).get(str(n), {}).get(str(k), k))
        anchors[n, mark].append(k)
    for k, text in enumerate(pages[n]["body"]):
        for m in re.finditer(r"\(([1-9]\d?)\)", text):
            group = anchors[n, int(m[1])]
            if group:
                links[n, k].append((m.start(), group.pop(0)))


def href(n, target, mode):
    return (f"s{section[n]}.xhtml" if mode == "epub" else "") + "#" + target


def format_words(s, index, mode):
    s = esc(s, quote=False)
    s = re.sub(r"\*\*([^*]+)\*([^*]+)\*\*\*", r"<strong>\1<i>\2</i></strong>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", s)
    s = re.sub(
        r"([\u0370-\u03ff\u1f00-\u1fff]+(?: [\u0370-\u03ff\u1f00-\u1fff]+)*)",
        r'<span lang="grc" xml:lang="grc">\1</span>',
        s,
    )
    if index and "IMPRIMERIE " not in s:

        def locator(m):
            page = by_label.get(m[0])
            if not page or page >= cfg["index"]:
                return m[0]
            return f'<a class="loc" href="{href(page,"p"+str(page),mode)}">{m[0]}</a>'

        s = re.sub(r"(?<![\w/])\d{1,3}(?![\w/])", locator, s)
    return s.replace("\n\n", "<br/><br/>").replace("\n", "<br/>")


def paragraph(n, k, text, mode):
    target_by_pos = dict(links[n, k])
    pos = 0
    pieces = []
    for m in re.finditer(r"\(([1-9]\d?)\)", text):
        ref = target_by_pos.get(m.start())
        if ref is None:
            continue
        pieces.append(text[pos : m.start()])
        pieces.append(f"§REF{ref}§")
        pos = m.end()
    pieces.append(text[pos:])
    s = "".join(pieces)
    if s.startswith("!["):
        return '<img class="device" alt="Marque de la Librairie Delagrave" src="device.png"/>'
    level = re.match(r"^(#{1,6})\s+", s)
    s = re.sub(r"^#{1,6}\s+", "", s)
    s = format_words(s, n >= cfg["index"], mode)
    for _, ref in links[n, k]:
        mark = cfg.get("ref_marks", {}).get(str(n), {}).get(str(ref), ref)
        attr = 'epub:type="noteref" ' if mode == "epub" else ""
        link = f'<a {attr}class="call" role="doc-noteref" id="r{n}-{ref}" href="#f{n}-{ref}">({mark})</a>'
        s = s.replace(f"§REF{ref}§", link)
    if level:
        tag = "h2" if k == 0 or len(level[1]) < 3 else "h3"
        return f"<{tag}>{s}</{tag}>"
    if "IMPRIMERIE " in text and n >= cfg["index"]:
        return f'<p class="colophon">{s}</p>'
    if "\n" in text:
        return f'<p class="verse">{s}</p>'
    if re.match(r"^Voir,? dans nos ", text):
        return f'<p class="further">{s}</p>'
    return f"<p>{s}</p>"


def epub_note(n, i, words, mark, linked):
    """Keep the entire note inside the one element a popup reader will extract."""
    for pos in continuations[n, i]:
        right = pages[pos]["carry"]
        boundary = f"§C{pos}§"
        if words.endswith("-*") and right.startswith("*"):
            # The printer divided an italicized word across two leaves.
            words = words[:-2] + boundary + right[1:]
        elif words.endswith("-"):
            words = (words[:-1] if hyphen(words, right) else words) + boundary + right
        else:
            if words.count("«") > words.count("»"):
                right = re.sub("^« ?", "", right)
            gap = "\n\n" if words.endswith("»") and right.startswith("«") else " "
            words += gap + boundary + right
    content = format_words(words, False, "epub")
    content = re.sub(r"§C(\d+)§", r'<span id="c\1"></span>', content)
    folio = pages[n]["label"]
    if linked:
        tag = "aside"
        semantics = 'epub:type="footnote" role="doc-footnote"'
        label = f'<a role="doc-backlink" aria-label="Retour à l’appel, page {folio}" href="#r{n}-{i}">p. {folio} · {mark}.</a>'
    else:
        # A note with no printed call would be unreachable in a hidden aside.
        tag = "div"
        semantics = 'role="note"'
        label = f'<a href="#p{n}">p. {folio}</a> · {mark}.'
    return (
        f'<{tag} class="booknote" id="f{n}-{i}" {semantics}>'
        f'<p><span class="note-label">{label}</span> {content}</p></{tag}>'
    )


def note_set(n, mode):
    p = pages[n]
    notes = []
    if mode != "epub" and p["carry"]:
        owner, num = cfg["carry"][str(n)]
        lab = pages[owner]["label"]
        trail = f"Suite de la note {num}, p. {lab}"
        if num in pages[owner]["notes"]:
            trail = f'<a href="{href(owner,f"f{owner}-{num}",mode)}">{trail}</a>'
        more = ""
        if pages.get(n + 1, {}).get("carry") and cfg["carry"][str(n + 1)] == [owner, num]:
            more = f' <a class="suite" href="{href(n+1,"c"+str(n+1),mode)}">Suite p. {pages[n+1]["label"]}</a>'
        notes.append(
            f'<p class="carry" id="c{n}"><small>{trail}</small> {format_words(p["carry"],False,mode)}{more}</p>'
        )
    for i, words in p["notes"].items():
        digit = cfg.get("note_marks", {}).get(str(n), {}).get(str(i), i)
        linked = any(ref == i for k in range(len(p["body"])) for _, ref in links[n, k])
        if mode == "epub":
            notes.append(epub_note(n, i, words, digit, linked))
            continue
        start = f"{digit}."
        if linked:
            start = f'<a role="doc-backlink" aria-label="Retour à l’appel" href="#r{n}-{i}">{digit}.</a>'
        suffix = ""
        if pages.get(n + 1, {}).get("carry") and cfg["carry"][str(n + 1)] == [n, i]:
            suffix = f' <a class="suite" href="{href(n+1,"c"+str(n+1),mode)}">Suite p. {pages[n+1]["label"]}</a>'
        notes.append(
            f'<aside id="f{n}-{i}" role="doc-footnote"><p>{start} {format_words(words,False,mode)}{suffix}</p></aside>'
        )
    return "".join(notes)


def folio(n, mode):
    label = pages[n]["label"]
    if not label:
        return f'<span id="p{n}"></span>'
    attr = 'epub:type="pagebreak" ' if mode == "epub" else ""
    return f'<span {attr}class="folio" id="p{n}" title="{label}" aria-label="{label}" role="doc-pagebreak"></span>'


def hyphen(left, right):
    if not left.endswith("-"):
        return False
    if left.endswith("au-") and right.startswith("torité"):
        return True
    return not bool(
        re.search(
            r"(?i)(?:^|\W)(?:lui|eux|nous|vous|elles?|soi|moi|toi|celui|celle|ceux|celles|très|au|peut|non|demi|tout|sous|saint|sainte|est|c’est|qu’est|[\w]+-t)-$",
            left,
        )
        or re.match(r"(t-|il\b|on\b|elle\b|mêmes?\b|ci\b|là\b|vous\b|nous\b)", right)
    )


def chapter(start, mode):
    body = []
    notes = []
    for n in active:
        if section[n] != start:
            continue
        p = pages[n]
        paragraphs = [paragraph(n, i, s, mode) for i, s in enumerate(p["body"])]
        marker = folio(n, mode)
        if (
            body
            and body[-1].endswith("</p>")
            and paragraphs[0].startswith("<p>")
            and (n < cfg["index"] or n in cfg["index_continuations"])
        ):
            left = body[-1][:-4]
            right = paragraphs[0][3:]
            first = re.sub("<[^>]+>", "", right).lstrip("«  ’")
            close = re.search(r"(?:</(?:i|strong)>)+$", left)
            suffix = close[0] if close else ""
            end = left.removesuffix(suffix)
            if (
                n in cfg["force_join"]
                or end.endswith("-")
                or (first and first[0].islower() and not end.endswith((".", "?", "!", "…", "»")))
            ):
                gap = "" if end.endswith("-") else " "
                if hyphen(end, first):
                    left = end[:-1] + suffix
                if end.endswith("-") or left.count("«") > left.count("»"):
                    right = re.sub("^« ?", "", right)
                body[-1] = left + gap + marker + right
                paragraphs.pop(0)
                marker = ""
        if marker and paragraphs and paragraphs[0].startswith("<p>"):
            paragraphs[0] = "<p>" + marker + paragraphs[0][3:]
        elif marker:
            body.append(marker)
        body.extend(paragraphs)
        note = note_set(n, mode)
        if note:
            if mode == "epub":
                notes.append(note)
            else:
                notes.append(
                    f'<section class="notes" id="notes{n}"><h3>Notes · {p["label"]}</h3>{note}</section>'
                )
    cls = (
        "index"
        if start == cfg["index"]
        else ("titlepage" if start in cfg["front"][:2] else "prose")
    )
    return (
        f'<section class="chapter {cls}" id="s{start}">'
        + "\n".join(body)
        + "".join(notes)
        + "</section>"
    )


def toc(mode):
    rows = []
    for n, label in chapters.items():
        dest = href(n, "s" + str(n), mode)
        fol = pages[n]["label"]
        if mode == "epub":
            rows.append(f'<li><a href="{dest}">{esc(label)}</a></li>')
        else:
            rows.append(f'<li><a href="{dest}">{esc(label)}</a> <span>{fol}</span></li>')
    return "<ol>" + "".join(rows) + "</ol>"


def xhtml(caption, body):
    return f"""<html xmlns="http://www.w3.org/1999/xhtml" {namespace} xml:lang="fr" lang="fr">
    <head><title>{esc(caption)}</title><link href="book.css" rel="stylesheet" type="text/css"/></head>
    <body>{body}</body></html>"""


def check_links(files):
    targets = set()
    refs = []
    for name, value in files.items():
        for node in ET.fromstring(value).iter():
            ident = node.get("id")
            if ident:
                key = (name, ident)
                check(key not in targets, f"duplicate {key}")
                targets.add(key)
            h = node.get("href", "")
            if "#" in h and not h.startswith("http"):
                path, fragment = h.split("#", 1)
                refs.append((path or name, fragment))
    missing = set(refs) - targets
    check(not missing, f"missing targets: {sorted(missing)[:10]}")
    return len(refs)


def epub():
    links_page = "".join(
        f'<li><a href="{href(n,"p"+str(n),"epub")}">{label}</a></li>'
        for label, n in by_label.items()
    )
    nav = xhtml(
        "Sommaire",
        f'<nav epub:type="toc"><h1>Sommaire</h1>{toc("epub")}</nav><nav epub:type="page-list" hidden="hidden"><h2>Pages de l’original</h2><ol>{links_page}</ol></nav>',
    )
    docs = {f"s{n}.xhtml": xhtml(chapters[n], chapter(n, "epub")) for n in order}
    docs["nav.xhtml"] = nav
    print("EPUB links", check_links(docs), "original page targets", len(by_label))
    resources = "".join(
        f'<item id="s{n}" href="s{n}.xhtml" media-type="application/xhtml+xml"/>' for n in order
    )
    spine = "".join(f'<itemref idref="s{n}"/>' for n in order)
    uid = hashlib.sha256("".join(docs.values()).encode()).hexdigest()
    package = f"""<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="uid">urn:sha256:{uid}</dc:identifier>
    <dc:title>{title}</dc:title><dc:language>fr</dc:language><dc:creator>{author}</dc:creator>
    <dc:source>{esc(cfg["source"])}</dc:source>
    <dc:description>{cfg["edition"]} · {cfg["imprint"]}. Transcription en cours de vérification.</dc:description>
    <meta property="dcterms:modified">{cfg["date"]}T00:00:00Z</meta></metadata>
    <manifest><item id="nav" href="nav.xhtml" properties="nav" media-type="application/xhtml+xml"/>
    <item id="style" href="book.css" media-type="text/css"/>
    <item id="cover" href="cover.png" properties="cover-image" media-type="image/png"/>
    <item id="device" href="device.png" media-type="image/png"/>{resources}</manifest>
    <spine>{spine}</spine></package>"""
    with ZipFile(edition_path("epub"), "w", compression=ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=ZIP_STORED)
        z.writestr(
            "META-INF/container.xml",
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="package.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        z.writestr("package.opf", package)
        for name, value in docs.items():
            z.writestr(name, value)
        z.write(assets / "book.css", "book.css")
        z.write(cover, "cover.png")
        z.write(out / "device.png", "device.png")


def reading():
    text = "".join(chapter(n, "web") for n in order)
    print("Web links", check_links({"book": f"<div>{text}</div>"}))
    img = '<img class="device" alt="Marque de la Librairie Delagrave" src="device.png"/>'
    text = text.replace(
        img,
        img.replace(
            "device.png",
            "data:image/png;base64," + base64.b64encode((out / "device.png").read_bytes()).decode(),
        ),
    )
    css = (assets / "book.css").read_text()
    source = cfg["source"] + "#page="
    html = Template((assets / "reader.html").read_text()).substitute(
        title=title,
        author=author,
        css=css,
        book=text,
        toc=toc("web"),
        source=esc(source),
        first=active[0],
    )
    edition_path("html").write_text(html)
    plain = []
    for n in active:
        p = pages[n]
        if p["label"]:
            plain.append("[p. " + p["label"] + "]")
        plain.extend(p["body"])
        if p["carry"]:
            plain.append("[Suite de note] " + p["carry"])
        plain.extend(
            str(cfg["note_marks"].get(str(n), {}).get(str(k), k)) + ". " + s
            for k, s in p["notes"].items()
        )
    edition_path("txt").write_text(
        re.sub(r"(?m)^#+ |\*+|!\[.*?\]\(.*?\)", "", "\n\n".join(plain)) + "\n"
    )


def for_print():
    printed = []
    for n in active:
        p = pages[n]
        header = esc(chapters[section[n]])
        body = "".join(paragraph(n, i, s, "print") for i, s in enumerate(p["body"]))
        note = note_set(n, "print")
        printed.append(dict(n=n, label=p["label"], head=header, body=body, note=note))
    data = dict(
        title=title,
        author=author,
        pages=printed,
        order=order,
        index=cfg["index"],
        front=cfg["front"],
    )
    print_data.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print("Reading leaves", len(printed), "chapters", len(order))


if __name__ == "__main__":
    image = Image.open(cover)
    w, h = image.size
    x1, y1, x2, y2 = cfg["device"]
    image.crop((int(w * x1), int(h * y1), int(w * x2), int(h * y2))).save(out / "device.png")
    epub()
    reading()
    for_print()
