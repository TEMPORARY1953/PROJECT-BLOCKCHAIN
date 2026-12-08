"""Local exact-value credential scan. Values/hashes are never written or printed."""

import json
import subprocess
from pathlib import Path
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
values = dotenv_values(ROOT.parent / "HW5/.env")
credentials = [
    v.encode() for k, v in values.items() if "KEY" in k and v and len(v) >= 12
]
paths = (
    subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
    )
    .decode("utf-8")
    .split("\0")
)
matches = []
for name in paths:
    p = ROOT / name
    if name and p.is_file() and any(key in p.read_bytes() for key in credentials):
        matches.append(name)
report = {
    "files_checked": sum(bool(n) for n in paths),
    "credential_values_available": bool(credentials),
    "matches": matches,
    "scope": "Only known configured API-key values and publishable workspace files; no secret values or hashes retained.",
}
(ROOT / "results/secret_value_audit.json").write_text(
    json.dumps(report, indent=2), encoding="utf-8"
)
print(
    json.dumps({"files_checked": report["files_checked"], "match_count": len(matches)})
)
if matches:
    raise SystemExit(1)
