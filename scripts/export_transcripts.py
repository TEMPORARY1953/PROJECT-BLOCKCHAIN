"""Export full available user/assistant messages for this workspace only.

Optional --wait-final watches the running local session until its final answer
has been written. No hidden reasoning/system messages or tool telemetry exported.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSIONS = Path.home() / ".codex/sessions"


def relevant():
    result = []
    for day in ("2026/12/06", "2026/12/08"):
        for path in (SESSIONS / day).glob("*.jsonl"):
            try:
                with path.open(encoding="utf-8") as f:
                    header = json.loads(f.readline()).get("payload", {})
                if Path(header.get("cwd", "")).resolve() == ROOT:
                    result.append(path)
            except (OSError, ValueError):
                continue
    return result


def export(path):
    completed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/phase0/export_session.py"),
            "--source",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
    )
    if completed.returncode:
        raise RuntimeError("Transcript export failed; inspect selected source locally")
    return json.loads(completed.stdout)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait-final", action="store_true")
    args = parser.parse_args()
    if args.wait_final:
        thread = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID")
        sources = [p for p in relevant() if thread and thread in p.name]
        if len(sources) != 1:
            raise RuntimeError("Current session source not uniquely found")
        for _ in range(360):
            meta = export(sources[0])
            if meta["last_message_is_final"]:
                (ROOT / "llm_transcripts/final_export_receipt.json").write_text(
                    json.dumps(meta, indent=2), encoding="utf-8"
                )
                packager = ROOT / "scripts/package_submission.py"
                if packager.exists():
                    subprocess.run(
                        [sys.executable, str(packager)], cwd=ROOT, check=True
                    )
                break
            time.sleep(10)
    else:
        for path in relevant():
            meta = export(path)
            print(
                meta["session_id"],
                meta["message_count"],
                "final",
                meta["last_message_is_final"],
            )
