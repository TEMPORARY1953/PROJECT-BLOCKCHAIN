"""Read the local GitNexus graph, then run selected offline architecture tests."""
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
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", MLFLOW_DISABLE_AGENT_HINT="1",
               GITNEXUS_HOME=str(root / "tmp/gitnexus-home"),
               GITNEXUS_STORAGE_PATH=str(root / "tmp/gitnexus-fractal"),
               GITNEXUS_LBUG_EXTENSION_INSTALL="never")
    candidates = list((root / ".cache/npm/_npx").glob("*/node_modules/gitnexus/dist/cli/index.js"))
    pinned = [path for path in candidates if json.loads((path.parents[2] / "package.json").read_text(encoding="utf-8"))["version"] == "1.6.12"]
    if not pinned:
        raise RuntimeError("Run the documented GitNexus index-only setup first")
    cli = str(pinned[0])
    queries = [
        ("architecture_graph_list", ["list"]),
        ("architecture_graph_status", ["status", "--repo", "fractal-defi"]),
        ("architecture_graph_query", ["query", "BaseStrategy", "--repo", "fractal-defi", "--limit", "2"]),
        ("architecture_graph_step", ["context", "step", "--repo", "fractal-defi", "--file", "fractal/core/base/strategy/strategy.py", "--limit", "30"]),
        ("architecture_graph_execute", ["context", "execute", "--repo", "fractal-defi", "--file", "fractal/core/base/entity.py", "--limit", "30"]),
    ]
    results = []
    for name, args in queries:
        command = ["node", cli, *args]
        print("Running", name, flush=True)
        done = subprocess.run(command, cwd=root / "vendor/fractal-defi", env=env,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=180, check=False)
        path = root / "docs/evidence" / (name + ".log")
        path.write_text(public_text(done.stdout + "\nSTDERR:\n" + done.stderr), encoding="utf-8")
        results.append(dict(name=name, args=args, exit_code=done.returncode, log=path.relative_to(root).as_posix()))
        print(name, "exit", done.returncode, flush=True)
    tests = ["test_step_immutability.py", "test_strategy_transfer.py", "test_strategy_total_balance.py",
             "test_observation_sqlite_storage.py", "test_execution_telemetry.py", "test_pipeline.py"]
    command = [sys.executable, "-m", "pytest", "-c", "vendor/fractal-defi/pytest.ini", "-o", "addopts=",
               "-q", "-p", "no:cacheprovider", "--basetemp=tmp/pytest-architecture",
               "-m", "not integration and not slow and not benchmark",
               *["vendor/fractal-defi/tests/core/" + name for name in tests]]
    print("Running upstream architecture tests", flush=True)
    done = subprocess.run(command, env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=180, check=False)
    path = root / "docs/evidence/architecture_tests.log"
    path.write_text(public_text(done.stdout + "\nSTDERR:\n" + done.stderr), encoding="utf-8")
    results.append(dict(name="architecture_tests", command=public_value(command), exit_code=done.returncode,
                        log=path.relative_to(root).as_posix()))
    metadata = json.loads((root / "tmp/gitnexus-fractal/meta.json").read_text(encoding="utf-8"))
    summary = dict(checked_at_utc=datetime.now(timezone.utc).isoformat(), commands=results,
                   graph_metadata={key: metadata.get(key) for key in ("lastCommit", "indexedAt", "stats", "capabilities")},
                   limitations="Graph has no FTS/vector search and reports unresolved dynamic receivers and capped process walks; source and runtime checks remain necessary")
    (root / "docs/evidence/architecture_runs.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(done.stdout[-900:], flush=True)
    if done.returncode:
        raise SystemExit(done.returncode)


if __name__ == "__main__":
    main()
