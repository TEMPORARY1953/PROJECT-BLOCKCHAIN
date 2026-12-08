"""Offline audit of real run receipts, input provenance, outputs and official checklist."""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import nbformat
import numpy as np
import pandas as pd
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"


def main():
    checks = {}
    paths = [
        "README.md",
        "DEFENSE.md",
        "MODEL.md",
        "configs/protocol.json",
        "configs/frozen.json",
        "requirements.lock.txt",
        "notebooks/research.ipynb",
        "results/calibration.csv",
        "results/test_metrics.csv",
        "results/sensitivity.csv",
        "results/regimes.csv",
        "results/bootstrap.json",
        "results/data/manifest.json",
        "output/pdf/whitepaper.pdf",
        "docs/LITERATURE.md",
    ]
    checks["required_files"] = all((ROOT / p).is_file() for p in paths)
    checks["pdf_4_to_5_pages"] = (
        4 <= len(PdfReader(ROOT / "output/pdf/whitepaper.pdf").pages) <= 5
    )
    checks["pdf_text_present"] = all(
        len(p.extract_text()) > 300
        for p in PdfReader(ROOT / "output/pdf/whitepaper.pdf").pages
    )
    manifest = json.loads((R / "data/manifest.json").read_text())
    checks["release_hashes"] = all(
        hashlib.sha256((ROOT / x["file"]).read_bytes()).hexdigest() == x["sha256"]
        for x in manifest["files"]
    )
    m = pd.read_csv(R / "test_metrics.csv", index_col=0)
    checks["all_baselines"] = set(
        ["original", "static", "lending", "matched_original", "carry", "vol"]
    ) == set(m.index)
    checks["finite_metrics"] = bool(np.isfinite(m.to_numpy()).all())
    checks["calibration_candidates"] = len(pd.read_csv(R / "calibration.csv")) == 39
    frozen = json.loads((ROOT / "configs/frozen.json").read_text())
    checks["protocol_hash_frozen"] = (
        hashlib.sha256((ROOT / "configs/protocol.json").read_bytes()).hexdigest()
        == frozen["protocol_sha256"]
    )
    run_receipt = json.loads((R / "run_manifest.json").read_text())
    checks["parameters_frozen_before_test"] = (
        run_receipt["frozen_at"] < run_receipt["started_at"]
    )
    checks["source_hashes_match_run"] = all(
        hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == digest
        for p, digest in run_receipt["source_sha256"].items()
    )
    quality = json.loads((R / "data_quality.json").read_text())
    checks["complete_native_aave"] = quality["aave_daily_observations"] == 1066
    checks["funding_calendar_complete"] = quality["missing_funding_events"] == 0
    native = pd.read_csv(R / "data/aave_daily.csv")
    release = pd.read_csv(R / "data/hourly.csv.gz", index_col=0, parse_dates=True)
    checks["release_no_infinite_values"] = not np.isinf(
        release.select_dtypes("number").to_numpy()
    ).any()
    checks["lending_test_calibration_available"] = (
        release.loc[release.index >= "2024-01-01", "lend_return"].notna().all()
    )
    undefined = native.index_value.shift(1).fillna(0) <= 0
    checks["undefined_native_returns_not_fabricated"] = (
        native.loc[undefined, "realized_return"].isna().all()
    )
    ages = (
        np.array([int(t.timestamp()) for t in pd.to_datetime(native.date, utc=True)])
        - native.block_timestamp.to_numpy()
    )
    checks["native_block_timestamps_valid"] = bool(((ages >= 0) & (ages <= 120)).all())
    checks["native_block_age_report_matches"] = (
        int(ages.max()) == quality["aave_max_block_age_seconds"]
    )
    for kind in m.index:
        curve = pd.read_csv(R / f"test_{kind}.csv", index_col=0, parse_dates=True)
        checks[f"pnl_reconciles_{kind}"] = (
            abs(curve.equity.iloc[-1] - 100000 - m.loc[kind, "net_pnl"]) < 1e-6
        )
        checks[f"test_dates_{kind}"] = (
            str(curve.index[0]) == "2025-01-01 00:00:00+00:00"
            and str(curve.index[-1]) == "2026-01-01 00:00:00+00:00"
        )
    nb = nbformat.read(ROOT / "notebooks/research.ipynb", as_version=4)
    code = [c for c in nb.cells if c.cell_type == "code"]
    checks["notebook_executed"] = all(
        c.execution_count is not None for c in code
    ) and not any(o.output_type == "error" for c in code for o in c.outputs)
    # Scan own deliverables for keys without printing values. Deliberately excludes
    # provided transcripts/materials and vendor; those have prior separate audit.
    suspects = []
    patterns = [
        rb"sk-(?:proj-)?[A-Za-z0-9_-]{32,}",
        rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        rb"apikey=[A-Za-z0-9]{20,}",
    ]
    for parent in (
        ROOT / "src",
        ROOT / "scripts",
        ROOT / "configs",
        R,
        ROOT / "output",
    ):
        for path in parent.rglob("*"):
            if (
                path.is_file()
                and path.suffix
                in (".py", ".md", ".json", ".csv", ".txt", ".ps1", ".ipynb")
                and "__pycache__" not in path.parts
            ):
                if any(re.search(p, path.read_bytes()) for p in patterns):
                    suspects.append(path.relative_to(ROOT).as_posix())
    checks["no_obvious_secrets_in_deliverables"] = not suspects
    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    (R / "tests.log").write_text(tests.stdout + tests.stderr, encoding="utf-8")
    checks["financial_tests"] = tests.returncode == 0
    pip = subprocess.run(
        [sys.executable, "-m", "pip", "check"], cwd=ROOT, capture_output=True, text=True
    )
    (R / "pip_check.log").write_text(pip.stdout + pip.stderr, encoding="utf-8")
    checks["dependency_consistency"] = pip.returncode == 0
    checks["upstream_commit"] = (
        subprocess.check_output(
            ["git", "-C", str(ROOT / "vendor/fractal-defi"), "rev-parse", "HEAD"],
            text=True,
        ).strip()
        == "5a2812054f9fba669c6c829f9d8b4b9ed7cc0586"
    )
    checks = {key: bool(value) for key, value in checks.items()}
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "secret_suspect_files": suspects,
        "limitations": [
            "External ChatGPT/HW5 discussions unavailable; user must add complete transcripts if used.",
            "Current session export snapshot must include final response after turn closes.",
            "PDF visual review is recorded separately, not inferred from text extraction.",
            "No public GitHub publication/push, per user instruction.",
            "Existing Git history contains previously documented IP/local paths; not rewritten.",
        ],
    }
    (R / "final_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    rows = [
        ("1. Problem statement", "MODEL.md; whitepaper p1–2"),
        ("2. Formal description", "MODEL.md; engine.py; protocol.json"),
        (
            "3. Data description",
            "data/README.md; data_quality.json; results/data/manifest.json",
        ),
        ("4. Improvement", "HYPOTHESES.md; H1/H2 vs original"),
        ("5. Calibration", "calibration.csv; frozen.json; 2024 only"),
        ("6. Backtest protocol", "MODEL.md; costs, hourly adverse marks, gas, regimes"),
        (
            "7. fractal-defi",
            "BaseStrategy.step, BasisTradingStrategy, three upstream entities",
        ),
        (
            "8. Baselines",
            "original/matched_original/static/lending; source literature reference",
        ),
        (
            "9. Metrics and plots",
            "test_metrics.csv; figures; bootstrap; sensitivity; regimes",
        ),
        ("10. References", "docs/LITERATURE.md; whitepaper"),
        ("11–13. Optional bonuses", "Not claimed; no PR/publication"),
        (
            "14. LLM transparency",
            "Available full transcripts saved; external chats and final-turn closure listed as remaining manual addendum",
        ),
    ]
    text = (
        "# Аудит официальных требований\n\nОснование: materials/project_blockchain.pdf, страницы1–2; сверка вебинара в docs/REQUIREMENTS_ANALYSIS.md.\n\n| Пункт | Артефакт / статус |\n|---|---|\n"
        + "\n".join(f"| {a} | {b} |" for a, b in rows)
        + "\n\nАвтоматические проверки: results/final_audit.json. Визуальный просмотр PDF: results/pdf_review.json.\n\nПолнота всех внешних LLM-диалогов не подтверждена. Публикация/сдача в LMS пользователем отдельно, не выполнялась агентом.\n"
    )
    (ROOT / "docs/SUBMISSION_CHECKLIST.md").write_text(text, encoding="utf-8")
    print(
        json.dumps(
            {
                "passed": report["passed"],
                "checks": len(checks),
                "failed": [k for k, v in checks.items() if not v],
            },
            indent=2,
        )
    )
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
