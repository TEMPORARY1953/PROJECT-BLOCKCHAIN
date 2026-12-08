"""Append a factual milestone to the continuation log and decision record."""

import argparse
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument("--title", required=True)
p.add_argument("--progress", required=True)
p.add_argument("--decision", required=True)
args = p.parse_args()
stamp = datetime.now(timezone.utc).isoformat()
for filename, text in [("PROGRESS.md", args.progress), ("DECISIONS.md", args.decision)]:
    with (ROOT / filename).open("a", encoding="utf-8") as f:
        f.write(f"\n## {stamp} — {args.title}\n\n{text}\n")
with (ROOT / "PLAN.md").open("a", encoding="utf-8") as f:
    f.write(f"\nCheckpoint {stamp}: {args.title}. {args.progress}\n")
