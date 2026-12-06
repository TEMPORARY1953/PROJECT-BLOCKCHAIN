"""Offline, value-free secret/privacy scan of publishable files and Git history.

Heuristic findings require review; no file is uploaded or Git history rewritten.
Ignored dependency/cache trees and Git configuration are outside the scan scope.
"""
import hashlib
import io
import json
import re
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = {
    "private_key": r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----",
    "provider_token": r"\b(?:sk-(?:proj-)?[A-Za-z0-9_-]{32,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|AKIA[A-Z0-9]{16}|AIza[\w-]{35}|xox[baprs]-[A-Za-z0-9-]{20,})\b",
    "jwt": r"\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{20,}\b",
    "credential_assignment": r'''(?i)["']?(?:api[_-]?key|secret[_-]?key|private[_-]?key|password|access[_-]?token|client[_-]?secret)["']?\s*[:=]\s*["'][A-Za-z0-9_+/=-]{16,}["']''',
    "url_credentials": r"https?://[^\s/:@]+:[^\s/@]+@",
    "graph_gateway_token": r"gateway\.thegraph\.com/api/[A-Za-z0-9_-]{20,}/",
    "local_profile_path": r"(?i)(?:[A-Z]:[\\/]+Users[\\/]+[^\\/\s\"'<>]+|/home/[^/\s\"'<>]+)",
    "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    "ipv4": r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])",
}
SECRETS = set(PATTERNS) - {"local_profile_path", "email", "ipv4"}


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def readable(raw, path):
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    if path.lower().endswith(".docx"):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            return "\n".join(archive.read(name).decode("utf-8") for name in archive.namelist()
                             if name.endswith(".xml"))
    if path.lower().endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        return str(reader.metadata) + "\n" + "\n".join(page.extract_text() or "" for page in reader.pages)
    if b"\x00" in raw[:8192]:
        return None
    return raw.decode("utf-8", errors="replace")


def scan(raw, path):
    content = readable(raw, path)
    if content is None:
        return [], "binary_not_scanned"
    findings = []
    for label, pattern in PATTERNS.items():
        matches = list(re.finditer(pattern, content))
        if matches:
            findings.append(dict(category=label, count=len(matches),
                                 lines=sorted({content.count("\n", 0, m.start()) + 1 for m in matches}),
                                 severity="review_secret" if label in SECRETS else "review_privacy"))
    if path.lower().endswith(".docx"):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if "docProps/core.xml" in archive.namelist():
                from xml.etree import ElementTree as ET
                core = ET.fromstring(archive.read("docProps/core.xml"))
                fields = [el.tag.split("}")[-1] for el in core
                          if el.tag.split("}")[-1] in ("creator", "lastModifiedBy") and el.text]
                if fields:
                    findings.append(dict(category="document_author_metadata", fields=fields,
                                         severity="review_privacy"))
    return findings, "scanned"


def main():
    paths = sorted(set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z")
                       .decode("utf-8").strip("\0").split("\0")))
    current, manifest, skipped = [], {}, []
    for path in paths:
        source = ROOT / path
        if not source.is_file():
            continue
        raw = source.read_bytes()
        manifest[path] = hashlib.sha256(raw).hexdigest()
        findings, status = scan(raw, path)
        if findings:
            current.append(dict(path=path, findings=findings))
        if status != "scanned":
            skipped.append(dict(path=path, reason=status))
    history, seen = [], set()
    commits = git("rev-list", "--all").decode().splitlines()
    for commit in commits:
        for row in git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if not row:
                continue
            metadata, name = row.split(b"\t", 1)
            _, kind, oid = metadata.split()
            if kind != b"blob" or oid in seen:
                continue
            seen.add(oid)
            path = name.decode("utf-8")
            findings, status = scan(git("cat-file", "blob", oid.decode()), path)
            if findings or status != "scanned":
                history.append(dict(path=path, blob=oid.decode(), findings=findings, status=status))
    summary = dict(checked_at_utc=datetime.now(timezone.utc).isoformat(),
                   scope="Git tracked + untracked nonignored files; all reachable refs, unique blobs; PDF text/metadata and DOCX XML included",
                   limitations="Regex heuristics, not proof of absence. Ignores caches/dependencies, unreachable objects, reflogs and external sessions. Transcript originals are retained. Git author metadata is normal provenance and not included.",
                   files_scanned=len(manifest), commits_scanned=len(commits), history_blobs_scanned=len(seen),
                   current_findings=current, history_findings=history, skipped=skipped,
                   file_sha256=manifest)
    output = ROOT / "docs/evidence/repository_privacy_audit.json"
    # Avoid a recursive self-hash when rerunning the audit.
    summary["file_sha256"].pop(output.relative_to(ROOT).as_posix(), None)
    output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("files_scanned", "commits_scanned", "history_blobs_scanned", "skipped")}, ensure_ascii=False))
    for row in current:
        print(row["path"], ", ".join(item["category"] for item in row["findings"]))


if __name__ == "__main__":
    main()
