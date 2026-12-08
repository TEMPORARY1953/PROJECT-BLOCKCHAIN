"""Package publishable working-tree files locally; no commit/push/history rewrite."""

import hashlib
import json
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
names = (
    subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
    )
    .decode("utf-8")
    .split("\0")
)
files = sorted(
    {
        n
        for n in names
        if n
        and n != "output/submission_manifest.json"
        and not n.endswith(".zip")
        and (ROOT / n).is_file()
    }
)
manifest = {
    "created_at": datetime.now(timezone.utc).isoformat(),
    "files": [
        {"file": n, "sha256": hashlib.sha256((ROOT / n).read_bytes()).hexdigest()}
        for n in files
    ],
    "notes": "Working-tree submission; vendor, venv, cache, raw and Git history excluded. Tracked release data included. External LLM chats remain manual if used.",
}
out = ROOT / "output/submission.zip"
with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for name in files:
        z.write(ROOT / name, name)
    z.writestr("SUBMISSION_MANIFEST.json", json.dumps(manifest, indent=2))
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None
receipt = {
    "files": len(files),
    "zip_bytes": out.stat().st_size,
    "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
    "created_at": manifest["created_at"],
}
(ROOT / "output/submission_manifest.json").write_text(
    json.dumps(receipt, indent=2), encoding="utf-8"
)
print(json.dumps(receipt))
