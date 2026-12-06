"""Run only Phase 0 technical checks; no historical strategy experiment."""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from privacy_utils import public_text, public_value


def main():
    root = Path(__file__).resolve().parents[2]
    os.chdir(root)
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env["DATA_PATH"] = str(root / "tmp/phase0-loader-cache")
    evidence = root / "docs/evidence"
    selected = [
        "test_basis_trading_strategy.py", "test_tau_reset_strategy.py",
        "test_hyperliquid_liquidation.py", "test_hyperliquid_funding_order.py",
        "test_strategy_result_risk_metrics.py", "test_strategy_derived_metrics.py",
        "test_uniswap_v3_fees_model.py", "test_uniswap_v3_lp_protocol_fee.py",
        "test_uniswap_v3_lp.py",
    ]
    commands = [
        ("pip_check", [sys.executable, "-m", "pip", "check"]),
        ("quick_start_synthetic", [sys.executable, "vendor/fractal-defi/examples/quick_start/quick_start.py"]),
        ("loader_smoke", [sys.executable, "scripts/phase0/check_loaders.py"]),
        ("upstream_offline_tests", [sys.executable, "-m", "pytest", "-c", "vendor/fractal-defi/pytest.ini",
                                    "-o", "addopts=", "-q", "-p", "no:cacheprovider",
                                    "--basetemp=tmp/pytest-phase0",
                                    "-m", "not integration and not slow and not benchmark",
                                    *["vendor/fractal-defi/tests/core/" + name for name in selected]]),
    ]
    results = []
    for name, command in commands:
        started = datetime.now(timezone.utc).isoformat()
        print("Running", name, flush=True)
        completed = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   encoding="utf-8", errors="replace", timeout=600, check=False)
        log_path = evidence / (name + ".log")
        log_path.write_text(public_text(completed.stdout), encoding="utf-8")
        results.append(dict(name=name, command=public_value(command), started_at_utc=started,
                            exit_code=completed.returncode, log=str(log_path.relative_to(root))))
        (evidence / "validation_runs.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(name, "exit", completed.returncode, completed.stdout[-1200:], flush=True)
    freeze = subprocess.check_output([sys.executable, "-m", "pip", "freeze"], env=env, text=True, encoding="utf-8")
    freeze = "\n".join("fractal-defi==1.4.0" if line.startswith("fractal-defi @") else line for line in freeze.splitlines()) + "\n"
    (root / "requirements-phase0.lock.txt").write_text(freeze, encoding="utf-8")
    if any(row["exit_code"] for row in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
