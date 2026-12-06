"""Verify only new closing artifacts; never rerun market probes or backtests."""
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

from privacy_utils import public_response

ROOT = Path(__file__).resolve().parents[2]


def main():
    checks = {}
    # Confirm that sanitation leaves every JSON market observation intact.
    for name in ("api_followup.json", "public_api_probe.json"):
        relative = "docs/evidence/" + name
        before = json.loads(subprocess.check_output(["git", "-C", str(ROOT), "show", "HEAD:" + relative]))
        after = json.loads((ROOT / relative).read_text(encoding="utf-8"))
        before_rows = before["results"] if isinstance(before, dict) else before
        after_rows = after["results"] if isinstance(after, dict) else after
        assert len(before_rows) == len(after_rows)
        for original, cleaned in zip(before_rows, after_rows):
            expected = dict(original)
            if "response" in expected:
                expected["response"] = public_response(expected["response"])
            actual = {key: value for key, value in cleaned.items()
                      if key not in ("privacy_redactions", "sha256_scope")}
            assert expected == actual, (name, original["name"])
        checks[name + "_market_content_preserved"] = True

    meta = json.loads((ROOT / "docs/evidence/webinar_after_30min.metadata.json").read_text(encoding="utf-8"))
    for file_key, hash_key in (("source", "source_sha256"), ("output", "output_sha256")):
        assert hashlib.sha256((ROOT / meta[file_key]).read_bytes()).hexdigest() == meta[hash_key]
    text = (ROOT / meta["output"]).read_text(encoding="utf-8")
    times = re.findall(r"\[(\d\d:\d\d:\d\d\.\d+)\]", text)
    assert times == sorted(times) and times[0] == meta["first_timestamp"] and times[-1] == meta["last_timestamp"]
    checks["webinar_source_and_extract_hashes"] = True

    for source in (ROOT / "scripts/phase0").glob("*.py"):
        compile(source.read_text(encoding="utf-8"), source.name, "exec")
    checks["phase0_scripts_syntax"] = True

    for metadata in (ROOT / "llm_transcripts").glob("*.metadata.json"):
        record = json.loads(metadata.read_text(encoding="utf-8"))
        source = metadata.with_name(metadata.name.replace(".metadata.json", ".jsonl"))
        raw = source.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == record["sha256"]
        assert len(raw) == record["bytes"] and len(raw.splitlines()) == record["message_count"]
    checks["transcript_snapshot_hashes"] = True

    docs = [ROOT / path for path in ("docs/PHASE0_SUMMARY.md", "docs/REQUIREMENTS_ANALYSIS.md",
                                     "docs/REPOSITORY_PRIVACY.md", "llm_transcripts/README.md")]
    for source in docs:
        for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", source.read_text(encoding="utf-8")):
            if "://" not in target and not target.startswith("#"):
                assert (source.parent / target.split("#")[0]).exists(), (source.name, target)
    checks["closing_document_links"] = True

    # Markdown has no fixed page size; use an explicit ordinary A4 layout as a size check.
    import pymupdf as fitz
    summary = docs[0].read_text(encoding="utf-8")
    assert len(summary.split()) <= 600
    parts, table, listing = [], False, False

    def inline(value):
        value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)
        value = html.escape(value)
        value = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", value)
        return re.sub(r"`([^`]+)`", r"<code>\1</code>", value)

    for line in summary.splitlines() + [""]:
        if table and not line.startswith("|"):
            parts.append("</table>")
            table = False
        if listing and not line.startswith("- "):
            parts.append("</ul>")
            listing = False
        if line.startswith("|"):
            if not table:
                parts.append("<table>")
                table = True
            if not re.fullmatch(r"[|\-: ]+", line):
                parts.append("<tr>" + "".join("<td>" + inline(cell.strip()) + "</td>" for cell in line.strip("|").split("|")) + "</tr>")
        elif line.startswith("- "):
            if not listing:
                parts.append("<ul>")
                listing = True
            parts.append("<li>" + inline(line[2:]) + "</li>")
        elif line.startswith("## "):
            parts.append("<h2>" + inline(line[3:]) + "</h2>")
        elif line.startswith("# "):
            parts.append("<h1>" + inline(line[2:]) + "</h1>")
        elif line:
            parts.append("<p>" + inline(line) + "</p>")
    css = "body{font-family:sans-serif;font-size:11pt;line-height:1.15} h1{font-size:17pt} h2{font-size:12pt;margin-top:10pt;margin-bottom:4pt} p{margin:4pt 0} table{border-collapse:collapse;font-size:10pt} td{border:0.5pt solid #aaa;padding:4pt} code{font-family:sans-serif}"
    story = fitz.Story("".join(parts), user_css=css)
    output = ROOT / "tmp/phase0-summary-preview.pdf"
    writer = fitz.DocumentWriter(str(output))
    page = fitz.paper_rect("a4")
    rect = fitz.Rect(51, 46, page.width - 51, page.height - 46)
    count = 0
    while True:
        device = writer.begin_page(page)
        more, filled = story.place(rect)
        story.draw(device)
        writer.end_page()
        count += 1
        assert count <= 2, "Summary exceeds two A4 pages at 11pt"
        if not more:
            break
    writer.close()
    with fitz.open(output) as document:
        for index, rendered in enumerate(document):
            rendered.get_pixmap(matrix=fitz.Matrix(1.25, 1.25)).save(str(ROOT / f"tmp/phase0-summary-{index + 1}.png"))
    checks["summary_size"] = dict(words=len(summary.split()), characters=len(summary), pages=count,
                                   layout="A4, 11pt sans-serif, line-height 1.15, side margins 18mm")
    (ROOT / "docs/evidence/finalization_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(checks, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
