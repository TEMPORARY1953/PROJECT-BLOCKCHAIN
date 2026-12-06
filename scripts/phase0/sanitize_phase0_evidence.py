"""Sanitize technical copies; preserve original transcripts and Git history."""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from privacy_utils import public_response, public_text, public_value

ROOT = Path(__file__).resolve().parents[2]


def main():
    report_path = ROOT / "docs/evidence/privacy_sanitization.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {
        "scope": "Technical logs and availability evidence only; full LLM conversations and original teaching materials are unchanged",
        "changes": [],
    }
    for path in sorted((ROOT / "docs/evidence").iterdir()):
        if path.suffix not in (".json", ".log", ".md") or path == report_path or path.name == "repository_privacy_audit.json":
            continue
        raw = path.read_bytes()
        encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8"
        content = raw.decode(encoding)
        categories = []
        if path.suffix == ".json":
            value = json.loads(content)
            entries = value.get("results", []) if isinstance(value, dict) else value if isinstance(value, list) else []
            for entry in entries:
                if not isinstance(entry, dict) or "response" not in entry:
                    continue
                response = public_response(entry["response"])
                if response != entry["response"]:
                    entry["response"] = response
                    entry["privacy_redactions"] = ["client_ip_in_error_html"]
                    if "sha256" in entry:
                        entry["sha256_scope"] = "original response bytes, before privacy redaction"
                    categories.append("client_ip_in_error_html")
            cleaned = public_value(value)
            if cleaned != value:
                categories.append("local_machine_paths")
            updated = json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n" if categories else content
        else:
            updated = public_text(content)
            if updated != content:
                categories.append("local_machine_paths")
        previously_cleaned = any(row["path"] == path.relative_to(ROOT).as_posix()
                                 and any(cat != "line_endings_to_lf" for cat in row["categories"])
                                 for row in report["changes"])
        normalized = re.sub(r"\r+\n", "\n", updated) if categories or previously_cleaned else updated
        if normalized != updated:
            categories.append("line_endings_to_lf")
        if path.suffix == ".log" and previously_cleaned:
            trimmed = "\n".join(line.rstrip(" \t") for line in normalized.split("\n"))
            if trimmed != normalized:
                categories.append("log_trailing_whitespace")
            normalized = trimmed
        if categories:
            path.write_text(normalized, encoding="utf-8", newline="\n")
            report["changes"].append(dict(path=path.relative_to(ROOT).as_posix(),
                                          categories=sorted(set(categories)),
                                          original_encoding=encoding,
                                          before_sha256=hashlib.sha256(raw).hexdigest(),
                                          after_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    report["sanitized_at_utc"] = datetime.now(timezone.utc).isoformat()
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("Sanitized technical files:", len({row["path"] for row in report["changes"]}))


if __name__ == "__main__":
    main()
