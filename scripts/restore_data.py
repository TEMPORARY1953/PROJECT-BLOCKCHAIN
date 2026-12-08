"""Verify tracked release snapshot and restore local parquet, no API or credentials."""

import hashlib
import json
import shutil
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads((ROOT / "results/data/manifest.json").read_text())
for entry in manifest["files"]:
    path = ROOT / entry["file"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"], (
        f"Snapshot hash mismatch: {path.name}"
    )
df = pd.read_csv(
    ROOT / "results/data/hourly.csv.gz",
    index_col=0,
    parse_dates=True,
)
assert df.index.is_unique and df.index.is_monotonic_increasing
assert len(df) == 25560
assert str(df.index.tz) == "UTC"
out = ROOT / "data/processed"
out.mkdir(parents=True, exist_ok=True)
df.to_parquet(out / "hourly.parquet")
shutil.copyfile(ROOT / "results/data/aave_daily.csv", out / "aave_daily.csv")
quality_path = ROOT / "results/data_quality.json"
quality = json.loads(quality_path.read_text())
quality["sha256_processed"] = hashlib.sha256(
    (out / "hourly.parquet").read_bytes()
).hexdigest()
quality_path.write_text(json.dumps(quality, indent=2), encoding="utf-8")
print(
    f"Restored {len(df)} real hourly observations. Hashes verified; no network calls."
)
