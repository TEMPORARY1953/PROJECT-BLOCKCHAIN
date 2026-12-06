"""Offline structural and API checks for documentation at the pinned commit.

No examples, strategies, data loaders or documentation builds are executed.
"""
import ast
import hashlib
import importlib.util
import inspect
import json
import re
import subprocess
from dataclasses import fields
from datetime import datetime, timezone
from pathlib import Path

from fractal.core.entities import SimpleSpotExchange
from fractal.core.pipeline import ExperimentConfig, MLflowConfig
from fractal.loaders.binance import BinanceHourPriceLoader, BinanceSpotPriceLoader
from fractal.loaders.fred import FredSeriesLoader


def main():
    root = Path(__file__).resolve().parents[2]
    vendor = root / "vendor/fractal-defi"
    commit = subprocess.check_output(["git", "-C", str(vendor), "rev-parse", "HEAD"], text=True).strip()
    assert commit == "5a2812054f9fba669c6c829f9d8b4b9ed7cc0586"
    rst = sorted((vendor / "docs/source").glob("*.rst"))
    modules, missing_modules, missing_pages = [], [], []
    inventory = []
    narrative = ["README.md", "ARCHITECTURE.md", "CONTRIBUTING.md", "CHANGELOG.md", "CITATION.cff",
                 "docs/README.md", "docs/agentic-setup.md", "docs/profiles/README.md", "docs/source/conf.py",
                 "examples/dex_replication_backtest/README.md", "examples/quick_start/quick_start.ipynb"]
    for path in sorted(set(rst + [vendor / name for name in narrative])):
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        inventory.append(dict(path=path.relative_to(vendor).as_posix(), sha256=hashlib.sha256(raw).hexdigest(),
                              lines=len(text.splitlines()), bytes=len(raw)))
        if path.suffix != ".rst":
            continue
        for module in re.findall(r"^\.\. automodule::\s*(\S+)", text, re.M):
            modules.append(module)
            target = vendor / module.replace(".", "/")
            if not target.with_suffix(".py").exists() and not (target / "__init__.py").exists():
                missing_modules.append(module)
        for page in re.findall(r"^   ((?:fractal[\w.]*|introduction|installation|modules))\s*$", text, re.M):
            if not (path.parent / (page + ".rst")).exists():
                missing_pages.append(page)
    assert not missing_modules and not missing_pages
    notebook = json.loads((vendor / "examples/quick_start/quick_start.ipynb").read_text(encoding="utf-8"))
    strategy_cells = []
    for index, cell in enumerate(notebook["cells"]):
        source = "".join(cell.get("source", []))
        if "class V2HoldStrategy" in source:
            tree = ast.parse(source)
            strategy_cells.append(index)
            assert any(isinstance(node, ast.ClassDef) and node.name == "V2HoldStrategy" for node in tree.body)
    assert strategy_cells
    readme = (vendor / "README.md").read_text(encoding="utf-8")
    checks = {
        "rst_files": len(rst), "automodule_references": len(modules),
        "missing_module_files": missing_modules, "missing_toctree_pages": missing_pages,
        "readme_inline_uses_datetime_UTC": "from datetime import UTC, datetime, timedelta" in readme,
        "packaged_quick_start_uses_timezone": "timezone.utc" in (vendor / "examples/quick_start/quick_start.py").read_text(encoding="utf-8"),
        "contributing_legacy_quick_start_path_exists": (vendor / "examples/quick_start.py").exists(),
        "actual_quick_start_path_exists": (vendor / "examples/quick_start/quick_start.py").exists(),
        "fred_requires_api_key": "api_key" in inspect.signature(FredSeriesLoader).parameters,
        "fred_default_endpoint": inspect.signature(FredSeriesLoader).parameters["base_url"].default,
        "mlflow_config_has_debug": "debug" in {field.name for field in fields(MLflowConfig)},
        "experiment_config_has_debug": "debug" in {field.name for field in fields(ExperimentConfig)},
        "notebook_v2_strategy_cells_zero_based": strategy_cells,
        "notebook_price_loader_api_section": BinanceHourPriceLoader._SECTION,
        "explicit_spot_loader_api_section": BinanceSpotPriceLoader._SECTION,
        "actual_generic_spot_class": SimpleSpotExchange.__name__,
        "sphinx_available_in_phase0_venv": importlib.util.find_spec("sphinx") is not None,
    }
    assert checks["fred_requires_api_key"] is False
    assert checks["notebook_price_loader_api_section"] == "futures"
    assert checks["explicit_spot_loader_api_section"] == "spot"
    assert not checks["mlflow_config_has_debug"] and checks["experiment_config_has_debug"]
    result = dict(checked_at_utc=datetime.now(timezone.utc).isoformat(), commit=commit,
                  scope="Offline documentation structure, literal examples and installed API signatures; no full Sphinx build or network",
                  checks=checks, source_inventory=inventory)
    (root / "docs/evidence/documentation_audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
