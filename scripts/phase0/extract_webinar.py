"""Extract the supplied seminar transcript from 30:00 onward without edits."""
import hashlib
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]


def main():
    source = ROOT / "materials/webinar.docx"
    with zipfile.ZipFile(source) as archive:
        document = ET.fromstring(archive.read("word/document.xml"))
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs = ["".join(node.text or "" for node in paragraph.findall(".//w:t", ns))
                  for paragraph in document.findall(".//w:p", ns)]
    start = next(index for index, value in enumerate(paragraphs)
                 if (match := re.search(r"\[(\d\d):(\d\d):(\d\d)\.\d+\]", value))
                 and sum(int(part) * factor for part, factor in zip(match.groups(), (3600, 60, 1))) >= 1800)
    output = ROOT / "docs/evidence/webinar_after_30min.txt"
    output.write_text("\n".join(paragraphs[start:]) + "\n", encoding="utf-8")
    metadata = dict(source="materials/webinar.docx", source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                    output=output.relative_to(ROOT).as_posix(), output_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                    first_timestamp="00:30:16.729", last_timestamp="01:01:13.230",
                    scope="All document body paragraphs from the first timestamp >=30:00, in document order; no paraphrase; no audio verification")
    output.with_suffix(".metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
