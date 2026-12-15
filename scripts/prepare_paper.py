"""Extract page-numbered assistant context and a section index from the paper.

The section index is derived from the PDF itself: each table-of-contents
entry must also be found as a heading on the page the contents give. Page
links in the interface and the assistant use this index, so a new paper
export can never silently leave stale page numbers behind.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "docs/final paper.pdf"
PROVENANCE = "results/provenance/papers.json"
# Stable identifiers for the table-of-contents entries of the current paper.
SECTIONS = (
    ("annotation", "АННОТАЦИЯ"),
    ("annotation-en", "ANNOTATION"),
    ("essay", "ЭССЕ"),
    ("introduction", "КІРІСПЕ"),
    ("1", "1. МЕКТЕП КЕСТЕСІН ҚҰРУДЫҢ ТЕОРИЯЛЫҚ ЖӘНЕ МАТЕМАТИКАЛЫҚ НЕГІЗДЕРІ"),
    ("1.1", "1.1 Нормативтік негіз және оқу жоспары"),
    ("1.2", "1.2 Когнитивтік жүктемені формализациялау және оңтайландыру моделі"),
    ("1.3", "1.3 Оңтайландыру құралдары мен шешкіштерінің теориялық негіздері"),
    ("2", "2. ПРАКТИКАЛЫҚ БӨЛІМ"),
    ("2.1", "2.1 Мектеп кестесі және пилоттың шектеулері"),
    ("2.2", "2.2 Бастапқы және оңтайландырылған кестелерді салыстыру"),
    ("2.3", "2.3 Ең үлкен төмендеу — 11 «Б» сыныбында"),
    ("2.4", "2.4 Модельдік мектептердегі нәтижелер"),
    ("conclusion", "ҚОРЫТЫНДЫ"),
    ("references", "ӘДЕБИЕТТЕР ТІЗІМІ"),
)
# Body anchors located by their first occurrence after the contents page.
ANCHORS = (
    ("table-1", "1-кесте."),
    ("table-2", "2-кесте."),
    ("table-3", "3-кесте."),
    ("table-4", "4-кесте."),
    ("table-5", "5-кесте."),
    ("table-6", "6-кесте."),
    ("objective", "(11)"),
    ("lower-bound-heading", "Төменгі шекара және тұрақтылық"),
    ("lower-bound", "(13)"),
    ("stability", "(15)"),
    ("survey", "Кронбахтың"),
    ("optimality-certificate", "Мақсат мәні мен төменгі шек тең"),
    ("qr-codes", "GitHub репозиторийі"),
)


def normalize(text):
    return re.sub(r"\s+", " ", text).strip().casefold()


def contents(pages):
    """Read (title, page) pairs from the dotted table-of-contents page."""
    text = normalize(pages[1]["text"])
    entries = {}
    for key, title in SECTIONS:
        match = re.search(re.escape(normalize(title)) + r"\s*\.{3,}\s*…?\s*(\d+)", text)
        if not match:
            raise ValueError(f"Contents entry not found: {title}")
        entries[key] = int(match.group(1))
    return entries


def section_index(pages):
    toc = contents(pages)
    sections = []
    for key, title in SECTIONS:
        needle = normalize(title)
        found = [p["page"] for p in pages[2:] if needle in normalize(p["text"])]
        if not found:
            raise ValueError(f"Heading not found in the body: {title}")
        if found[0] != toc[key]:
            raise ValueError(f"Contents page {toc[key]} differs from heading page {found[0]}: {title}")
        sections.append({"id": key, "title": title, "page": found[0]})
    anchors = []
    for key, needle in ANCHORS:
        found = [p["page"] for p in pages[2:] if normalize(needle) in normalize(p["text"])]
        if not found:
            raise ValueError(f"Anchor not found in the body: {needle}")
        anchors.append({"id": key, "text": needle, "page": found[0]})
    return sections, anchors


def build(root=ROOT):
    source = root / SOURCE
    data = source.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    provenance = json.loads((root / PROVENANCE).read_text(encoding="utf-8"))
    record = provenance["papers"][provenance["current"]]
    if record["sha256"] != digest:
        raise ValueError(f"{SOURCE} does not match {PROVENANCE}")
    reader = PdfReader(source)
    pages = [
        {"page": index, "text": page.extract_text() or ""}
        for index, page in enumerate(reader.pages, 1)
    ]
    sections, anchors = section_index(pages)
    return {
        "source": SOURCE,
        "version": record["version"],
        "sha256": digest,
        "page_count": len(pages),
        "sections": sections,
        "anchors": anchors,
        "pages": pages,
    }


def write(context, root=ROOT):
    destination = root / "src/paper_context.json"
    destination.write_text(json.dumps(context, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    context = build()
    destination = ROOT / "src/paper_context.json"
    if "--check" in argv:
        stored = json.loads(destination.read_text(encoding="utf-8"))
        if stored != context:
            print(f"{destination.name} is stale; run scripts/prepare_paper.py", file=sys.stderr)
            return 1
        print(f"{destination.name} matches {SOURCE} ({context['page_count']} pages)")
        return 0
    write(context)
    print(f"Extracted {context['page_count']} pages and {len(context['sections'])} sections to {destination.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
