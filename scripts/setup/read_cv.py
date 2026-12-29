#!/usr/bin/env python3
"""The text of a CV and other documents that the person already has: PDF, Word (.docx), LibreOffice (.odt) or plain text.

    python scripts/setup/read_cv.py reference-docs                  (every document in this folder; each text goes to state/tmp/documents/)
    python scripts/setup/read_cv.py "D:/Papers/my cv.pdf" --out state/tmp/cv-1.txt          (one file, wherever it lies)

It only reads; the files stay as they are and where they are. A LinkedIn profile saved as PDF works too. When a PDF holds
pictures of pages and no text (a scan), the pages are saved as pictures in state/tmp/ and named, so that Claude can look at them.
"""
import argparse
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import paths  # noqa: E402

LIMIT = 60 * 1024 * 1024   # one part of a Word file is never this large; a trap file is
SAVE_AS = {".doc": "an old Word file", ".rtf": "an RTF file", ".pages": "a Pages file", ".wps": "a WPS file", ".wpd": "a WordPerfect file"}
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif")
OTHER_PICTURES = (".heic", ".heif", ".avif", ".bmp", ".tif", ".tiff")   # an iPhone takes .heic; the Read tool does not show these
LEFTOVERS = {"thumbs.db", "desktop.ini", paths.DOCUMENTS_NOTE.lower()}
MOST = 60   # a folder with more files is somebody's whole archive, not what they chose for applications


def part(archive: zipfile.ZipFile, name: str):
    """One XML part of a Word or LibreOffice file, or None. These files never declare entities, so one that does is refused."""
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.file_size > LIMIT:
        raise paths.PipelineError(f"{name} inside the file is far too large for a CV; the file was not read")
    data = archive.read(info)
    if b"<!DOCTYPE" in data[:4000] or b"<!ENTITY" in data:
        raise paths.PipelineError(f"{name} inside the file has a form that no word processor writes; the file was not read")
    return ElementTree.fromstring(data)


def local(tag) -> str:
    return str(tag).rsplit("}", 1)[-1]


def attribute(element, name: str) -> str:
    return next((v for k, v in element.attrib.items() if local(k) == name), "")


def tidy(lines: list) -> str:
    """No spaces at the ends, at most one empty line in a row."""
    text = "\n".join(re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in "\n".join(lines).split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# --- Word ---------------------------------------------------------------------------------------------

class Word:
    """The visible text of a .docx: paragraphs, tables, text boxes, headers and footers, without what was deleted in it."""
    SKIP = {"del", "moveFrom", "Fallback", "instrText", "delText", "rPr", "pPr", "sectPr", "tblPr", "trPr", "tcPr", "commentRangeStart", "commentReference"}

    def __init__(self, archive: zipfile.ZipFile):
        self.archive, self.lines, self.links = archive, [], {}

    def read(self) -> str:
        names = self.archive.namelist()
        heads = sorted(n for n in names if re.fullmatch(r"word/header\d*\.xml", n))
        feet = sorted(n for n in names if re.fullmatch(r"word/footer\d*\.xml", n))
        seen = []
        for name in [*heads, "word/document.xml", *feet]:
            root = part(self.archive, name)
            if root is None:
                continue
            rels = part(self.archive, f"word/_rels/{name.rsplit('/', 1)[-1]}.rels")
            self.links = {r.get("Id"): r.get("Target", "") for r in rels if r.get("TargetMode") == "External"} if rels is not None else {}
            self.lines = []
            self.block(root)
            text = tidy(self.lines)
            if text and text not in seen:   # the first page often repeats the header of the others
                seen.append(text)
        return "\n\n".join(seen)

    def block(self, element) -> None:
        for child in element:
            kind = local(child.tag)
            if kind in self.SKIP:
                continue
            if kind == "p":
                self.paragraph(child)
            elif kind == "tbl":
                self.table(child)
            else:
                self.block(child)

    def paragraph(self, p) -> None:
        text, boxes = [], []
        self.inline(p, text, boxes)
        line = "".join(text)
        style = next((attribute(s, "val") for s in p.iter() if local(s.tag) == "pStyle"), "")
        listed = any(local(x.tag) == "numPr" for x in p.iter())
        if line.strip():
            if re.match(r"(?:title|heading|otsikko|rubrik|berschrift|titre|t.tulo)", style, re.I):
                line = "\n## " + line.strip()
            elif listed:
                line = "- " + line.strip()
        self.lines.append(line)
        for box in boxes:
            self.block(box)

    def inline(self, element, text: list, boxes: list) -> None:
        for child in element:
            kind = local(child.tag)
            if kind in self.SKIP:
                continue
            if kind == "t":
                text.append(child.text or "")
            elif kind in ("tab", "ptab"):
                text.append("  ")
            elif kind in ("br", "cr"):
                text.append("\n")
            elif kind == "noBreakHyphen":
                text.append("-")
            elif kind == "txbxContent":
                boxes.append(child)
            elif kind == "hyperlink":
                self.inline(child, text, boxes)
                url = self.links.get(attribute(child, "id"), "")
                if url and url.removeprefix("mailto:").rstrip("/") not in "".join(text):
                    text.append(f" <{url}>")
            else:
                self.inline(child, text, boxes)

    def table(self, tbl) -> None:
        """A row becomes one line; a cell with several paragraphs keeps them, because CVs are often laid out as a table."""
        for row in (x for x in tbl if local(x.tag) == "tr"):
            cells = []
            for cell in (x for x in row if local(x.tag) == "tc"):
                outer, self.lines = self.lines, []
                self.block(cell)
                cells.append(tidy(self.lines))
                self.lines = outer
            cells = [c for c in cells if c]
            self.lines.append(" | ".join(cells) if all("\n" not in c for c in cells) else "\n".join(cells))


# --- LibreOffice ----------------------------------------------------------------------------------------

def odt(archive: zipfile.ZipFile) -> str:
    lines = []
    skip = {"tracked-changes", "annotation", "annotation-end", "sequence-decls", "note", "image", "object"}

    def inline(e, text: list, boxes: list) -> None:
        text.append(e.text or "")
        for child in e:
            kind = local(child.tag)
            if kind == "s":
                text.append(" " * int(attribute(child, "c") or 1))
            elif kind == "tab":
                text.append("  ")
            elif kind == "line-break":
                text.append("\n")
            elif kind == "text-box":
                boxes.append(child)
            elif kind not in skip:
                inline(child, text, boxes)
                url = attribute(child, "href") if kind == "a" else ""
                if url and url.removeprefix("mailto:").rstrip("/") not in "".join(text):
                    text.append(f" <{url}>")
            text.append(child.tail or "")

    def block(e, listed: bool = False) -> None:
        for child in e:
            kind = local(child.tag)
            if kind in skip:
                continue
            if kind in ("p", "h"):
                text, boxes = [], []
                inline(child, text, boxes)
                line = "".join(text)
                lines.append(("\n## " if kind == "h" else "- " if listed else "") + line if line.strip() else "")
                for box in boxes:
                    block(box)
            elif kind == "table-row":
                cells = []
                for cell in (x for x in child if local(x.tag) == "table-cell"):
                    start = len(lines)
                    block(cell)
                    cells.append(tidy(lines[start:]))
                    del lines[start:]
                cells = [c for c in cells if c]
                lines.append(" | ".join(cells) if all("\n" not in c for c in cells) else "\n".join(cells))
            else:
                block(child, listed or kind == "list-item")

    styles = part(archive, "styles.xml")
    for e in styles.iter() if styles is not None else []:
        if local(e.tag) in ("header", "footer"):
            block(e)
    content = part(archive, "content.xml")
    if content is not None:
        block(content)
    return tidy(lines)


# --- PDF ------------------------------------------------------------------------------------------------

def pdf(file: Path, label: str) -> str:
    """The text of a PDF. Of a scan the pages are saved as pictures, <label>-page-1.png and so on."""
    import text_tools
    try:
        opened = text_tools.open_pdf(file)
    except paths.PipelineError as e:
        if isinstance(e.__cause__, ImportError):
            raise   # the package is missing, the file may be fine
        raise paths.PipelineError(f"{file.name} cannot be opened as a PDF. It may be damaged: open it, print or save it as a new PDF, and give me that one") from e
    with opened as doc:
        if doc.needs_pass:
            raise paths.PipelineError("this PDF is locked with a password. Open it, save or print it as a new PDF without a password, and give me that one")
        pages = [text_tools.clean_pdf_text(page.get_text("text")) for page in doc]
        if sum(len(re.sub(r"\s", "", p)) for p in pages) < 40 * max(1, len(pages)):
            pictures = []
            for n, page in enumerate(doc, 1):
                if n > 8:
                    break
                picture = paths.TMP / f"{label}-page-{n}.png"
                picture.parent.mkdir(parents=True, exist_ok=True)
                page.get_pixmap(dpi=140).save(str(picture))
                pictures.append(paths.rel(picture))
            raise paths.PipelineError("this PDF holds pictures of the pages and no text (a scan). The pages are saved as pictures: "
                                      f"{', '.join(pictures)}. Claude: look at them with the Read tool and check every name and number with the person")
        links = list(dict.fromkeys(link["uri"] for page in doc for link in page.get_links() if link.get("uri")))
    text = tidy(["\n\n".join(pages)])
    hidden = [u for u in links if u.removeprefix("mailto:").rstrip("/") not in text and re.sub(r"^https?://(?:www\.)?", "", u).rstrip("/") not in text]
    return text + ("\n\nLinks behind words of this file:\n" + "\n".join(hidden) if hidden else "")


def read(file: Path, label: str = "cv") -> str:
    kind = file.suffix.lower()
    if kind == ".pdf":
        return pdf(file, label)
    if kind in (".docx", ".docm", ".dotx", ".odt"):
        try:
            with zipfile.ZipFile(file) as archive:
                return odt(archive) if kind == ".odt" else Word(archive).read()
        except (zipfile.BadZipFile, ElementTree.ParseError) as e:
            raise paths.PipelineError(f"{file.name} cannot be read ({e}). It may be locked with a password or damaged: open it, save it as PDF, and give me that one") from e
    if kind in (".txt", ".md", ".text", ".tex"):
        return paths.read_text(file).strip()
    if kind in SAVE_AS:
        raise paths.PipelineError(f"{file.name} is {SAVE_AS[kind]}. Open it, choose Save as or Export, take PDF or Word (.docx), and give me the new file")
    if kind in PICTURES:
        raise paths.PipelineError(f"{file.name} is a picture. Claude: look at it with the Read tool and check every name and number with the person")
    if kind in OTHER_PICTURES:
        raise paths.PipelineError(f"{file.name} is a picture that Claude cannot open. Open it, choose Save as or Export, take JPG or PDF, and give me the new file")
    raise paths.PipelineError(f"{file.name}: this kind of file cannot be read; a PDF or a Word file (.docx) works")


def documents(folder: Path) -> list:
    """The files in a folder and below it, without hidden ones, Wayseeker's own note and what other programs leave behind."""
    found = []
    for p in folder.rglob("*"):
        if any(part.startswith((".", "~$")) for part in p.relative_to(folder).parts) or p.name.lower() in LEFTOVERS or not p.is_file():
            continue
        found.append(p)
        if len(found) > MOST:
            raise paths.PipelineError(f"there are more than {MOST} files in {paths.rel(folder)}. Put only those that say something about your work into "
                                      f"{paths.DOCUMENTS.name}/, or name them one by one")
    return sorted(found, key=lambda p: p.relative_to(folder).as_posix().casefold())


def read_all(folder: Path) -> int:
    """Read every document of a folder and print one line for each: where its text lies now, or what to do with it."""
    import safe_json
    import text_tools
    files, taken = documents(folder), set()
    if not files:
        print(f"{paths.rel(folder)}: there are no documents yet")
        return 0
    print(f"{paths.rel(folder)}: {len(files)} {'document' if len(files) == 1 else 'documents'}")
    for file in files:
        name = text_tools.slug(file.relative_to(folder).as_posix().replace(".", "-"))
        label = next(x for x in (name, *(f"{name}-{n}" for n in range(2, MOST + 2))) if x not in taken)
        taken.add(label)
        try:
            text = read(file, f"documents/{label}")
            if not text.strip():
                raise paths.PipelineError(f"{file.name} holds no text")
        except (paths.PipelineError, OSError) as e:
            said = str(e) if isinstance(e, paths.PipelineError) else "it cannot be opened. Is it open in another program? Close it there"
            print(f"- {paths.rel(file)}: {said.removeprefix(f'{file.name} is ').removeprefix(f'{file.name}: ').removeprefix(f'{file.name} ')}")
            continue
        target = paths.TMP / "documents" / f"{label}.txt"
        safe_json.atomic_write_text(target, text + "\n")
        print(f"- {paths.rel(file)}: {len(text.split())} words, now in {paths.rel(target)}")
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="a file, or a folder with documents")
    ap.add_argument("--out", help="write the text into this file instead of showing it")
    a = ap.parse_args(argv)
    file = paths.locate(a.file)
    if file.is_dir():
        if a.out:
            raise paths.PipelineError("--out is for one file; the texts of a folder go to state/tmp/documents/")
        return read_all(file)
    if not file.is_file():
        near = sorted(paths.rel(p) for folder in (paths.DOCUMENTS, paths.TMP) if folder.is_dir() for p in folder.iterdir()
                      if p.suffix.lower() in (".pdf", ".docx", ".odt", ".doc", ".rtf", ".txt") and p.name.lower() not in LEFTOVERS)
        raise paths.PipelineError(f"{a.file} does not exist" + (f". There is: {', '.join(near)}" if near else f". Put the file into {paths.DOCUMENTS.name}/, or give its full path"))
    text = read(file)
    if not text.strip():
        raise paths.PipelineError(f"{file.name} holds no text")
    if a.out:
        import safe_json
        target = paths.locate(a.out)
        safe_json.atomic_write_text(target, text + "\n")
        print(f"{paths.rel(target)}: {len(text.split())} words from {file.name}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    paths.run(main)
