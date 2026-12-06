"""Remove local machine paths and client IPs from technical evidence only."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def public_text(value):
    text = str(value)
    for path, replacement in ((str(ROOT), "<WORKSPACE>"),
                              (os.environ.get("USERPROFILE", ""), "<USERPROFILE>")):
        if not path:
            continue
        for variant in (path, path.replace("\\", "/")):
            text = re.sub(re.escape(variant), lambda _: replacement, text, flags=re.IGNORECASE)
    profile = os.environ.get("USERPROFILE")
    if profile:
        # Terminal logs may wrap between the profile directory and its name.
        text = re.sub(r"(?i)[A-Z]:[\\/]+Users[\\/]+\s*" + re.escape(Path(profile).name),
                      "<USERPROFILE>", text)
    return text


def public_response(payload):
    if not isinstance(payload, str):
        return payload
    # Cloudflare error HTML embeds the requesting client's address.
    return re.sub(r'(?<=id="cf-footer-ip">)[^<]+', "<REDACTED_CLIENT_IP>", payload)


def public_value(value):
    if isinstance(value, dict):
        return {key: public_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [public_value(item) for item in value]
    return public_text(value) if isinstance(value, str) else value
