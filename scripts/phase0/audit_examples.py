"""Inventory upstream examples without running their backtests or API calls.

Only existing class constructors and one synthetic observation generator are
checked. Notebook outputs and grids are never executed.
"""
import ast
import hashlib
import importlib
import importlib.util
import inspect
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from fractal.core.base import Action, ActionToTake, BaseStrategy, BaseStrategyParams, NamedEntity
from fractal.core.entities import UniswapV2LPConfig, UniswapV2LPEntity
from fractal.strategies.fixed_range_liquidity_provision import FixedRangeLiquidityProvision, FixedRangeLiquidityProvisionParams
from fractal.strategies.hyperliquid_basis import HyperliquidBasis, HyperliquidBasisParams
from fractal.strategies.tau_reset_strategy import TauResetParams, TauResetStrategy


def load_local_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main():
    root = Path(__file__).resolve().parents[2]
    vendor = root / "vendor/fractal-defi"
    commit = subprocess.check_output(["git", "-C", str(vendor), "rev-parse", "HEAD"], text=True).strip()
    assert commit == "5a2812054f9fba669c6c829f9d8b4b9ed7cc0586"
    files = []
    for path in sorted(list((vendor / "examples").rglob("*.py")) + list((vendor / "fractal/strategies").glob("*.py"))):
        raw = path.read_bytes()
        tree = ast.parse(raw.decode("utf-8"), filename=str(path))
        classes = [{"name": node.name, "line": node.lineno, "bases": [ast.unparse(base) for base in node.bases]}
                   for node in tree.body if isinstance(node, ast.ClassDef)]
        imports = [ast.unparse(node) for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        env_names = sorted({node.args[0].value for node in ast.walk(tree) if isinstance(node, ast.Call)
                            and isinstance(node.func, ast.Attribute) and node.func.attr == "getenv"
                            and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)})
        files.append(dict(path=path.relative_to(vendor).as_posix(), sha256=hashlib.sha256(raw).hexdigest(),
                          classes=classes, imports=imports, getenv_variable_names_only=env_names,
                          has_main_guard=any(isinstance(node, ast.If) and "__name__" in ast.unparse(node.test) for node in tree.body)))
    directories = [dict(path=directory.relative_to(vendor).as_posix(),
                        python_files=len(list(directory.rglob("*.py"))),
                        notebooks=[path.relative_to(vendor).as_posix() for path in directory.rglob("*.ipynb")],
                        readme_exists=(directory / "README.md").exists())
                   for directory in sorted((vendor / "examples").iterdir()) if directory.is_dir() and directory.name != "__pycache__"]
    core = []
    for path in sorted((vendor / "fractal/strategies").glob("*.py")):
        if path.name == "__init__.py":
            continue
        module = importlib.import_module("fractal.strategies." + path.stem)
        for name, cls in inspect.getmembers(module, inspect.isclass):
            if cls.__module__ == module.__name__ and issubclass(cls, BaseStrategy):
                core.append(dict(name=name, module=module.__name__, abstract=inspect.isabstract(cls)))
    quick = load_local_module("phase0_upstream_quick_start", vendor / "examples/quick_start/quick_start.py")
    instances = [
        ("PassiveLenderStrategy", quick.PassiveLenderStrategy(params=quick.LendingParams())),
        ("HyperliquidBasis", HyperliquidBasis(params=HyperliquidBasisParams(
            MIN_LEVERAGE=1.0, TARGET_LEVERAGE=3.0, MAX_LEVERAGE=5.0, INITIAL_BALANCE=1000.0))),
        ("TauResetStrategy", TauResetStrategy(params=TauResetParams(TAU=1.0, INITIAL_BALANCE=1000.0),
            token0_decimals=6, token1_decimals=18, tick_spacing=60)),
        ("FixedRangeLiquidityProvision", FixedRangeLiquidityProvision(
            params=FixedRangeLiquidityProvisionParams(PRICE_LOWER=1000.0, PRICE_UPPER=5000.0, INITIAL_BALANCE=1000.0),
            token0_decimals=6, token1_decimals=18)),
    ]
    notebook_path = vendor / "examples/quick_start/quick_start.ipynb"
    notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
    cells = [(index, ast.parse("".join(cell["source"]))) for index, cell in enumerate(notebook["cells"])
             if cell["cell_type"] == "code" and "class V2HoldStrategy" in "".join(cell["source"])]
    assert len(cells) == 1
    # Execute only the upstream class definitions, never loader/run/plot cells.
    class_tree = ast.Module(body=[node for node in cells[0][1].body if isinstance(node, ast.ClassDef)], type_ignores=[])
    namespace = dict(dataclass=dataclass, BaseStrategy=BaseStrategy, BaseStrategyParams=BaseStrategyParams,
                     NamedEntity=NamedEntity, UniswapV2LPEntity=UniswapV2LPEntity, UniswapV2LPConfig=UniswapV2LPConfig,
                     Action=Action, ActionToTake=ActionToTake, List=list)
    exec(compile(class_tree, str(notebook_path), "exec"), namespace)
    instances.append(("V2HoldStrategy (existing notebook class)", namespace["V2HoldStrategy"](params=namespace["V2HoldParams"]())))
    constructors = [dict(name=name, entities=list(strategy.get_all_available_entities()), status="constructed",
                         run_executed=False) for name, strategy in instances]
    one_day = quick.build_observations(apy=0.05, days=1)
    actual_rate = one_day[0].states["LENDING"].lending_rate
    expected_annual_convention = 0.05 / (365 * 24)
    assert len(one_day) == 25 and math.isclose(actual_rate / expected_annual_convention, 365.0)
    helper_check = dict(input_class="synthetic technical fixture only", days=1, observations=len(one_day),
        actual_hourly_rate=actual_rate, annual_rate_divided_by_8760=expected_annual_convention,
        ratio=365.0, limitation="Generator divides annual input by requested hours, so days!=365 changes rate normalization",
        run_executed=False)
    env = os.environ.copy()
    env.update(GITNEXUS_HOME=str(root / "tmp/gitnexus-home"), GITNEXUS_STORAGE_PATH=str(root / "tmp/gitnexus-fractal"),
               GITNEXUS_LBUG_EXTENSION_INSTALL="never")
    candidates = list((root / ".cache/npm/_npx").glob("*/node_modules/gitnexus/dist/cli/index.js"))
    cli = next(path for path in candidates if json.loads((path.parents[2] / "package.json").read_text(encoding="utf-8"))["version"] == "1.6.12")
    graph = []
    for name, filename in (("BasisTradingStrategy", "basis_trading_strategy.py"),
                           ("TauResetStrategy", "tau_reset_strategy.py"),
                           ("FixedRangeLiquidityProvision", "fixed_range_liquidity_provision.py")):
        args = ["context", name, "--repo", "fractal-defi", "--file", "fractal/strategies/" + filename, "--limit", "20"]
        done = subprocess.run(["node", str(cli), *args], cwd=vendor, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
        log_path = root / "docs/evidence" / ("examples_graph_" + name + ".log")
        log_path.write_text(done.stdout + "\nSTDERR:\n" + done.stderr, encoding="utf-8")
        summary = dict(name=name, args=args, exit_code=done.returncode, log=log_path.relative_to(root).as_posix())
        try:
            content = json.JSONDecoder().raw_decode(done.stdout.lstrip())[0]
            summary.update(status=content.get("status"), epistemic=content.get("epistemic"), boundaries=content.get("boundaries", []))
        except ValueError:
            summary["status"] = "no JSON context"
        graph.append(summary)
        print("Graph", name, summary.get("status"), summary.get("epistemic"), flush=True)
    result = dict(checked_at_utc=datetime.now(timezone.utc).isoformat(), commit=commit,
        scope="AST inventory, source imports, existing constructors and synthetic helper only; no historical runs, model training, grids or paid LLM calls",
        example_directories=directories, python_file_count=len(files), source_inventory=files,
        library_strategy_classes=core, constructors=constructors, quick_start_generator_check=helper_check,
        notebook_v2_cell_zero_based=cells[0][0], graph_contexts=graph)
    (root / "docs/evidence/examples_audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(directories)} example directories; {len(files)} Python files parsed; {len(core)} strategy classes imported; {len(constructors)} constructors checked")
    print("No trading run or grid executed; quick-start generator limitation reproduced on a synthetic fixture")


if __name__ == "__main__":
    main()
