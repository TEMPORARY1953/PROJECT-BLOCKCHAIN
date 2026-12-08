"""Pin installed public package versions and upstream commit without local paths."""

import importlib.metadata as md
import json
import platform
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
packages = sorted(
    {d.metadata["Name"].lower(): d.version for d in md.distributions()}.items()
)
(ROOT / "requirements.lock.txt").write_text(
    "# Tested CPython 3.12.14 Windows x64; install pinned upstream separately\n"
    + "\n".join(
        f"{name}=={version}" for name, version in packages if name != "fractal-defi"
    )
    + "\n",
    encoding="utf-8",
)
commit = subprocess.check_output(
    ["git", "-C", str(ROOT / "vendor/fractal-defi"), "rev-parse", "HEAD"], text=True
).strip()
(ROOT / "results/environment.json").write_text(
    json.dumps(
        {
            "python": platform.python_version(),
            "platform": platform.system(),
            "machine": platform.machine(),
            "upstream_commit": commit,
            "fractal_defi": md.version("fractal-defi"),
            "package_count": len(packages),
        },
        indent=2,
    ),
    encoding="utf-8",
)
print("Pinned", len(packages), "packages and upstream", commit)
