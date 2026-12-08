"""Preserve complete available user/assistant messages, not a summary.

Usage: python scripts/phase0/export_session.py --source <current-session.jsonl>
Only the selected local session is read. No remote upload is performed.
Internal instructions, reasoning and tool telemetry are not conversation text.
Run again after the chat ends to include its final response.
"""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    raw = args.source.read_bytes()
    # A running session may be appending its last event: retain complete lines.
    raw = raw[:raw.rfind(b"\n") + 1]
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
    header = rows[0]["payload"]
    if Path(header["cwd"]).resolve() != root:
        raise ValueError("Selected session belongs to another workspace")
    session_id = header.get("session_id") or header["id"]
    messages = []
    for row in rows:
        payload = row.get("payload", {})
        if row.get("type") != "response_item" or payload.get("type") != "message":
            continue
        role = payload.get("role")
        channel = payload.get("channel") or payload.get("phase")
        if channel == "final_answer":
            channel = "final"
        if role not in ("user", "assistant"):
            continue
        if role == "assistant" and channel not in (None, "commentary", "final"):
            continue
        messages.append(dict(timestamp=row.get("timestamp"), role=role,
                             channel=channel, content=payload.get("content", [])))
    exported = ("\n".join(json.dumps(message, ensure_ascii=False) for message in messages) + "\n").encode("utf-8")
    # Refuse export of obvious credential material rather than silently redact.
    if re.search(rb"sk-(?:proj-)?[A-Za-z0-9_-]{32,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", exported):
        raise ValueError("Possible secret in transcript: inspect before export")
    out = root / "llm_transcripts" / f"phase0-{session_id}.jsonl"
    out.write_bytes(exported)
    meta = dict(session_id=session_id, source_filename=args.source.name,
                copied_at_utc=datetime.now(timezone.utc).isoformat(),
                last_event_utc=rows[-1].get("timestamp"), source_event_count=len(rows), message_count=len(messages),
                sha256=hashlib.sha256(exported).hexdigest(), bytes=len(exported),
                scope="Complete user/assistant message contents; no internal instructions, reasoning or tool telemetry",
                last_message_is_final=bool(messages and messages[-1]["role"] == "assistant" and messages[-1]["channel"] == "final"),
                status="Available conversation at snapshot time; only messages already written to the source are included")
    out.with_suffix(".metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
