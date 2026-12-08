"""Build a portable V2 data snapshot after validating both independent feeds."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from basis_project.data import load_aave, load_bars

OUT = ROOT / "results/data"
RAW = ROOT / "data/raw_extension"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(end=None):
    p = json.loads((ROOT / "configs/extension_protocol.json").read_text())
    start = p["post_hoc_end"]
    end = end or p["holdout_end"]
    if (
        end > p["holdout_end"]
        or (pd.Timestamp(end) - pd.Timestamp(p["holdout_start"])).days < 90
    ):
        raise ValueError("Invalid holdout coverage")
    manifest = json.loads((RAW / "binance_manifest.json").read_text())
    for item in manifest["files"]:
        if digest(ROOT / item["file"]) != item["sha256"]:
            raise ValueError("Raw Binance checksum mismatch")
    # Monthly source validates full target calendar, even if lending truncates it.
    spot, perp, mark = [
        load_bars(k, RAW, start, p["holdout_end"]) for k in ("spot", "perp", "mark")
    ]
    x = pd.DataFrame(index=spot.index)
    x["spot"], x["perp"], x["mark"] = spot.close, perp.close, mark.close
    x["mark_high"], x["mark_low"] = mark.high, mark.low
    x["volume"], x["tradable"] = spot.volume, spot.observed
    x = x.loc[: pd.Timestamp(end, tz="UTC")].copy()
    x["basis"] = x.perp / x.spot - 1
    f = pd.DataFrame(json.loads((RAW / "binance/funding.json").read_text()))
    ticks = pd.to_datetime(f.fundingTime, unit="ms", utc=True)
    f.index = ticks.dt.floor("h")
    offset = (ticks - ticks.dt.floor("h")).dt.total_seconds()
    assert offset.between(0, 1.999).all()
    f = f.loc[x.index.min() : x.index.max()]
    assert f.index.equals(
        pd.date_range(x.index.min().ceil("8h"), x.index.max(), freq="8h")
    )
    rate, settlement = f.fundingRate.astype(float), f.markPrice.astype(float)
    assert (
        np.isfinite(rate).all()
        and np.isfinite(settlement).all()
        and (settlement > 0).all()
    )
    x["funding"] = rate.reindex(x.index, fill_value=0)
    x["funding_cash_per_btc"] = (rate * settlement).reindex(x.index, fill_value=0)
    aave = load_aave(end, RAW, start)
    age = aave.index.as_unit("s").asi8 - aave.block_timestamp.to_numpy()
    assert (aave.index_value > 0).all() and np.isfinite(aave.apr).all()
    assert aave.block.diff().dropna().gt(0).all() and aave.block_hash.is_unique
    assert (
        aave.chain_id.eq(1).all() and aave.reserve.nunique() == aave.pool.nunique() == 1
    )
    assert ((age >= 0) & (age <= 120)).all()
    x["lend_return"] = aave.realized_return.reindex(x.index, fill_value=0)
    x["lend_available"] = True
    # The first day does not belong to holdout, but was acquired for continuity.
    old = pd.read_csv(OUT / "hourly.csv.gz", index_col=0, parse_dates=True)
    x["lend_apr"] = (
        aave.apr.shift().reindex(x.index, method="ffill").fillna(old.lend_apr.iloc[-1])
    )
    combined = pd.concat([old, x])
    assert combined.index.equals(pd.date_range(old.index[0], x.index[-1], freq="h"))
    for days in (7, 30, 90):
        x[f"carry_{days}"] = (
            combined.funding.rolling(days * 24).sum().shift(1) * 365 / days
        )
    x["vol_30"] = np.log(combined.spot).diff().rolling(30 * 24).std().shift(
        1
    ) * np.sqrt(8760)
    x["trend_30"] = combined.spot.pct_change(30 * 24).shift(1)
    assert np.isfinite(x.select_dtypes("number")).all().all()
    market_file = OUT / "extension_hourly.csv.gz"
    x.to_csv(
        market_file, compression={"method": "gzip", "mtime": 0}, index_label="timestamp"
    )
    aave_file = OUT / "extension_aave_daily.csv"
    aave.to_csv(aave_file, index_label="date")
    quality = {
        "first_bar_close": x.index[0].isoformat(),
        "last_bar_close": x.index[-1].isoformat(),
        "hours_per_feed": len(x),
        "funding_events": len(f),
        "funding_max_offset_seconds": float(offset.max()),
        "aave_snapshots": len(aave),
        "aave_max_block_age_seconds": int(age.max()),
        "market_sha256": digest(market_file),
        "aave_sha256": digest(aave_file),
        "binance_rest_requests": manifest["files"],
        "aave_origin": "Aave V3 Ethereum USDT, archive eth_call and Etherscan block lookup",
    }
    (OUT / "extension_manifest.json").write_text(
        json.dumps(quality, indent=2), encoding="utf-8"
    )
    print(
        f"Validated {len(x)} market bars/feed, {len(f)} settlements, {len(aave)} Aave snapshots."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--end")
    prepare(parser.parse_args().end)
