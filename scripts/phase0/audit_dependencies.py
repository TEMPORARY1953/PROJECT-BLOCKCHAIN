"""Offline audit of pinned source requirements and the existing Phase 0 venv.

No package installation, environment update, network resolver or strategy run.
"""
import ast
import hashlib
import importlib.metadata as metadata
import importlib.util
import json
import platform
import subprocess
import sys
import sysconfig
from datetime import datetime, timezone
from pathlib import Path

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name


def normalise(value):
    req = Requirement(value)
    return canonicalize_name(req.name), str(req.specifier)


def main():
    root = Path(__file__).resolve().parents[2]
    vendor = root / "vendor/fractal-defi"
    source = ast.parse((vendor / "setup.py").read_text(encoding="utf-8"))
    definitions = {}
    declared_python = None
    for node in source.body:
        if isinstance(node, ast.Assign):
            for name in node.targets:
                if isinstance(name, ast.Name) and name.id in ("RUNTIME_REQUIRES", "DEV_REQUIRES"):
                    definitions[name.id] = ast.literal_eval(node.value)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "setup":
            declared_python = next(ast.literal_eval(kw.value) for kw in node.value.keywords if kw.arg == "python_requires")
    runtime = definitions["RUNTIME_REQUIRES"]
    development = definitions["DEV_REQUIRES"]
    requirements = [line.strip() for line in (vendor / "requirements.txt").read_text(encoding="utf-8").splitlines()
                    if line.strip() and not line.lstrip().startswith("#")]
    assert dict(map(normalise, requirements)) == dict(map(normalise, runtime + development))
    package = metadata.distribution("fractal-defi")
    assert SpecifierSet(package.metadata["Requires-Python"]) == SpecifierSet(declared_python)
    installed_runtime = [req for req in package.requires if Requirement(req).marker is None]
    assert dict(map(normalise, installed_runtime)) == dict(map(normalise, runtime))
    current_version = platform.python_version()
    assert SpecifierSet(declared_python).contains(current_version)
    direct = []
    for spec in runtime:
        req = Requirement(spec)
        dist = metadata.distribution(req.name)
        version = dist.version
        assert req.specifier.contains(version)
        requires_python = dist.metadata.get("Requires-Python", "")
        assert SpecifierSet(requires_python).contains(current_version)
        direct.append(dict(requirement=spec, installed_version=version, requires_python=requires_python))
    lock = root / "requirements-phase0.lock.txt"
    pins = [line.strip() for line in lock.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]
    installed_pins, pin_map = [], {}
    for pin in pins:
        req = Requirement(pin)
        dist = metadata.distribution(req.name)
        assert req.specifier.contains(dist.version), (pin, dist.version)
        pin_map[canonicalize_name(req.name)] = dist.version
        installed_pins.append(dict(name=req.name, version=dist.version,
                                   requires_python=dist.metadata.get("Requires-Python", "")))
    hypothetical = {}
    for version in ("3.10.0", "3.11.0", "3.12.14", "3.13.0", "3.14.0"):
        rejected = [f"{item['name']}=={item['version']} ({item['requires_python']})" for item in installed_pins
                    if item["requires_python"] and not SpecifierSet(item["requires_python"]).contains(version)]
        hypothetical[version] = dict(fractal_declares_support=SpecifierSet(declared_python).contains(version),
            current_pin_metadata_rejects=rejected,
            caveat="Requires-Python only; no install, wheel ABI, OS, full dependency re-resolution or runtime check for this hypothetical interpreter")
    freeze = subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True, encoding="utf-8")
    frozen = {}
    for line in freeze.splitlines():
        if not line.strip():
            continue
        req = Requirement(line)
        name = canonicalize_name(req.name)
        frozen[name] = metadata.version(req.name)
    assert frozen == pin_map, "Existing venv differs from recorded snapshot"
    checked = subprocess.run([sys.executable, "-m", "pip", "check"], text=True, encoding="utf-8",
                             capture_output=True, timeout=60, check=False)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    wheel_tags = {}
    for name in ("fractal-defi", "numpy", "scipy", "pywin32"):
        wheel = metadata.distribution(name).read_text("WHEEL") or ""
        wheel_tags[name] = [line.removeprefix("Tag: ") for line in wheel.splitlines() if line.startswith("Tag: ")]
    example_requirements = {}
    for directory in ("dex_replication_backtest", "ml_funding_rate_forecasting", "agentic_trader"):
        path = vendor / "examples" / directory / "requirements.txt"
        example_requirements[path.relative_to(vendor).as_posix()] = [line.split("#", 1)[0].strip() for line in path.read_text(encoding="utf-8").splitlines()
                                                                      if line.split("#", 1)[0].strip()]
    build_tools = {}
    for name in ("pip", "setuptools", "wheel"):
        try:
            build_tools[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            build_tools[name] = None
    optional = {name: importlib.util.find_spec(name) is not None
                for name in ("matplotlib", "web3", "sphinx", "ipykernel", "catboost", "hdbscan", "statsmodels")}
    files = [vendor / "setup.py", vendor / "requirements.txt", vendor / ".pre-commit-config.yaml",
             vendor / ".github/workflows/ci.yml", vendor / "tests/mlflow_tests/Dockerfile",
             *[vendor / name for name in example_requirements]]
    result = dict(checked_at_utc=datetime.now(timezone.utc).isoformat(),
        commit=subprocess.check_output(["git", "-C", str(vendor), "rev-parse", "HEAD"], text=True).strip(),
        scope="Offline metadata/source audit of the existing venv; no install or cross-version runtime certification",
        python=dict(version=current_version, implementation=platform.python_implementation(), platform=sysconfig.get_platform(),
                    venv_isolated=sys.prefix != sys.base_prefix, declared_range=declared_python),
        runtime_dependencies=direct, development_dependencies=development,
        test_extra=[req for req in package.requires if Requirement(req).marker and 'extra == "test"' in str(Requirement(req).marker)],
        source_requirements_equal_runtime_plus_dev=True, installed_runtime_metadata_matches_source=True,
        lock_pins_match_all_current_freeze_entries=True, lock_pin_count=len(pins),
        lock_sha256=hashlib.sha256(lock.read_bytes()).hexdigest(),
        pin_python_metadata=hypothetical, installed_wheel_tags=wheel_tags,
        example_requirements=example_requirements, optional_module_availability=optional,
        build_tools=build_tools, source_has_pyproject=(vendor / "pyproject.toml").exists(),
        pip_check=dict(exit_code=checked.returncode, stdout=checked.stdout, stderr=checked.stderr),
        source_sha256={path.relative_to(vendor).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in files})
    assert result["commit"] == "5a2812054f9fba669c6c829f9d8b4b9ed7cc0586"
    (root / "docs/evidence/dependency_audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("python", "runtime_dependencies", "lock_pin_count", "build_tools", "installed_wheel_tags", "optional_module_availability", "pip_check")}, ensure_ascii=False, indent=2))
    for version, detail in hypothetical.items():
        print(version, "rejected current pin metadata:", len(detail["current_pin_metadata_rejects"]))


if __name__ == "__main__":
    main()
