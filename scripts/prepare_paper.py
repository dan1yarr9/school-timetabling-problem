"""Extract page-numbered assistant context from the supplied final paper."""
import hashlib
import json
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = ROOT / "docs/final paper.pdf"
    reader = PdfReader(source)
    context = {
        "source": "docs/final paper.pdf",
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "pages": [
            {"page": index, "text": page.extract_text() or ""}
            for index, page in enumerate(reader.pages, 1)
        ],
    }
    destination = ROOT / "src/paper_context.json"
    destination.write_text(
        json.dumps(context, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Extracted {len(context['pages'])} pages to {destination.name}")


if __name__ == "__main__":
    main()
