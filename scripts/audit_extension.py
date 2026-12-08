"""Verify V2 provenance, output invariants, PDF, and executed notebook."""

import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path

import nbformat
import numpy as np
import pandas as pd
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results/extension"
D = ROOT / "results/data"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    frozen_path = ROOT / "configs/extension_frozen.json"
    frozen = load(frozen_path)
    protocol = ROOT / "configs/extension_protocol.json"
    terms, receipt, manifest = (
        load(protocol),
        load(R / "holdout_receipt.json"),
        load(D / "extension_manifest.json"),
    )
    metrics = pd.read_csv(R / "holdout_metrics.csv").set_index("policy")
    pnl = pd.read_csv(R / "pnl_attribution.csv").set_index("policy")
    equity = pd.read_csv(R / "holdout_equity.csv.gz", index_col=0, parse_dates=True)
    hours = pd.date_range(receipt["start"], receipt["end"], freq="h")
    nb = nbformat.read(ROOT / "notebooks/extension.ipynb", as_version=4)
    code = [c for c in nb.cells if c.cell_type == "code"]
    pdf = ROOT / "output/pdf/whitepaper-v2.pdf"
    with pymupdf.open(pdf) as paper:
        pages = [page.get_text() for page in paper]
    original_reference = ROOT / "output/pdf/whitepaper.pdf"
    checks = {
        "parameters_hash_and_lock": digest(protocol) == frozen["protocol_sha256"]
        and digest(frozen_path) == receipt["lock_sha256"],
        "lock_before_holdout_evaluation": datetime.fromisoformat(frozen["created_utc"])
        < datetime.fromisoformat(receipt["evaluated_utc"]),
        "offline_inputs_validated": digest(D / "extension_hourly.csv.gz")
        == manifest["market_sha256"]
        == receipt["data_sha256"]
        and digest(D / "extension_aave_daily.csv") == manifest["aave_sha256"]
        and digest(D / "hourly.csv.gz") == frozen["v1_data_sha256"],
        "full_preregistered_holdout": receipt["start"][:10] == terms["holdout_start"]
        and receipt["end"][:10] == terms["holdout_end"],
        "hourly_calendar": equity.index.equals(hours)
        and len(equity) == receipt["hourly_observations"],
        "baseline_and_controls": {
            "original",
            "static",
            "lending",
            "carry",
            "vol",
            "forecast_fixed",
            "forecast_adaptive",
            "forecast_sma_fixed",
        }.issubset(metrics.index),
        "complete_ablation": sum(metrics.index.str.startswith("risk_")) == 8,
        "cash_nav_and_net_pnl": np.allclose(
            equity.iloc[-1] - 100000, metrics.net_pnl, rtol=0, atol=1e-8
        ),
        "observed_v1_gate_and_ledger_equality": load(R / "gate_2025_replay.json")[
            "carry"
        ]["max_archived_equity_difference_usdt"]
        == 0
        and load(R / "gate_2025_replay.json")["vol"][
            "max_archived_equity_difference_usdt"
        ]
        == 0,
        "lending_finance_identity": abs(
            pnl.loc["lending", "basis_and_rounding_residual"]
        )
        < 1e-8,
        "cost_and_maintenance_stress": len(pd.read_csv(R / "stress.csv")) == 12,
        "paired_intervals": len(pd.read_csv(R / "paired_bootstrap.csv")) == 9,
        "forecast_scores": len(pd.read_csv(R / "forecast_holdout.csv")) == 16,
        "notebook_executed": bool(code)
        and all(
            c.execution_count is not None
            and all(o.output_type != "error" for o in c.outputs)
            for c in code
        ),
        "whitepaper_4_or_5_content_pages": 4 <= len(pages) <= 5
        and all(len(t) > 400 for t in pages),
        "pdf_cyrillic": "Математическая модель" in "".join(pages)
        and "Независимый тест" in "".join(pages),
        "v1_pdf_preserved": digest(original_reference)
        == load(ROOT / "results/pdf_review.json")["pdf_sha256"],
        "upstream_commit": subprocess.check_output(
            ["git", "-C", str(ROOT / "vendor/fractal-defi"), "rev-parse", "HEAD"],
            text=True,
        ).strip()
        == "5a2812054f9fba669c6c829f9d8b4b9ed7cc0586",
    }
    checks = {name: bool(value) for name, value in checks.items()}
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "whitepaper_sha256": digest(pdf),
    }
    (R / "audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "passed": report["passed"],
                "checks": len(checks),
                "failed": [k for k, v in checks.items() if not v],
            }
        )
    )
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
