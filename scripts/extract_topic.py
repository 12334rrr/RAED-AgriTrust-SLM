"""Extract paragraph text from the retained user-supplied DOCX, without editing it."""

import hashlib
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile


def main():
    root = Path(__file__).resolve().parents[1]
    source = root / "docs/source/research-topics.docx"
    expected = "f49cce993d10dbafd48b224e5875ef6897fd36c9c488b07960b6d7dc366c5f57"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != expected:
        raise SystemExit("Source changed: review and version the source before extracting")
    with ZipFile(source) as archive:
        document = ElementTree.fromstring(archive.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    lines = []
    for paragraph in document.findall(".//w:body//w:p", ns):
        value = "".join(t.text or "" for t in paragraph.findall(".//w:t", ns))
        if value.strip():
            lines.append(f"[P{len(lines) + 1:03d}] {value}")
    target = root / "docs/source/research-topic-extracted.txt"
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print(f"Extracted {len(lines)} nonempty paragraphs; source SHA-256: {digest}")


if __name__ == "__main__":
    main()
