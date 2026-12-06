"""Capture immutable upstream provenance and validate ignore rules locally."""
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXPECTED = "5a2812054f9fba669c6c829f9d8b4b9ed7cc0586"


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT / "vendor/fractal-defi"), *args], text=True, encoding="utf-8").strip()


def main():
    vendor = ROOT / "vendor/fractal-defi"
    commit = git("rev-parse", "HEAD")
    assert commit == EXPECTED
    assert git("status", "--porcelain", "--untracked-files=no") == "", "Vendor tracked files changed"
    installed = Path(importlib.metadata.distribution("fractal-defi").locate_file("fractal"))
    sources = {}
    mismatches = []
    for path in sorted((vendor / "fractal").rglob("*.py")):
        relative = path.relative_to(vendor)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        sources[relative.as_posix()] = digest
        target = installed / path.relative_to(vendor / "fractal")
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            mismatches.append(relative.as_posix())
    assert not mismatches, mismatches
    doc = dict(repository=git("remote", "get-url", "origin"), commit=commit,
               commit_timestamp=git("show", "-s", "--format=%cI", "HEAD"),
               package_version=importlib.metadata.version("fractal-defi"),
               checked_at_utc=datetime.now(timezone.utc).isoformat(),
               python=sys.version, platform=platform.platform(),
               tracked_source_unchanged=True, installed_python_files_match_checkout=True,
               source_files_sha256=sources,
               assignment_sha256=hashlib.sha256((ROOT / "materials/project_blockchain.pdf").read_bytes()).hexdigest(),
               environment_lock_sha256=hashlib.sha256((ROOT / "requirements-phase0.lock.txt").read_bytes()).hexdigest())
    (ROOT / "docs/evidence/upstream.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    temp = ROOT / "tmp/gitignore-check"
    temp.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "--quiet", str(temp)], check=True)
    (temp / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
    cases = {
        ".venv-phase0/Scripts/python.exe": True, "vendor/fractal-defi/setup.py": True,
        ".env": True, ".env.local": True, ".env.example": False, ".env.template": False,
        "credentials/api.json": True, "data/raw/huge.csv": True, "data/README.md": False,
        "data/.gitkeep": False, "outputs/run.csv": True, "tmp/foo": True,
        "runs/Strategy/run/logs/debug.log": True, "profile-artifacts/backtest.prof": True,
        "quick_start_result.csv": True,
        "docs/evidence/public_api_probe.json": False, "notebooks/eda.ipynb": False,
        "results/summary.csv": False, "requirements-phase0.lock.txt": False,
        "llm_transcripts/session.jsonl": False,
    }
    results = []
    for path, expected in cases.items():
        proc = subprocess.run(["git", "-C", str(temp), "check-ignore", "--no-index", "-q", "--", path], check=False)
        assert proc.returncode in (0, 1)
        ignored = proc.returncode == 0
        assert ignored == expected, (path, ignored, expected)
        results.append(dict(path=path, expected_ignored=expected, observed_ignored=ignored))
    (ROOT / "docs/evidence/gitignore_check.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Pinned commit verified; {len(sources)} installed Python files match checkout; {len(cases)} ignore checks passed")


if __name__ == "__main__":
    main()
