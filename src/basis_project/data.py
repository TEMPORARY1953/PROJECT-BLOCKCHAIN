import hashlib
import io
import json
import zipfile
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def load_bars(kind, raw=None, start="2023-02-01", end="2026-01-01"):
    raw = ROOT / "data/raw" if raw is None else raw
    frames = []
    for path in sorted((raw / "binance" / kind).glob("*.json")):
        df = pd.DataFrame(json.loads(path.read_text()))
        df.index = pd.to_datetime(df[0].astype("int64"), unit="ms", utc=True)
        values = df.iloc[:, 1:6].astype(float)
        values.columns = ["open", "high", "low", "close", "volume"]
        frames.append(values)
    for path in sorted((raw / "binance" / kind).glob("*.zip")):
        if (path.parent / (path.stem.replace("BTCUSDT-1h-", "") + ".json")).exists():
            continue
        with zipfile.ZipFile(path) as z:
            df = pd.read_csv(
                io.BytesIO(z.read(z.namelist()[0])), header=None, dtype=str
            )
        # Futures files have headers; spot timestamps switch ms -> us in 2025.
        df = df[pd.to_numeric(df[0], errors="coerce").notna()].copy()
        ticks = df[0].astype("int64")
        df.index = pd.to_datetime(
            ticks, unit="us" if ticks.iloc[0] > 10**14 else "ms", utc=True
        )
        values = df.iloc[:, 1:6].astype(float)
        values.columns = ["open", "high", "low", "close", "volume"]
        frames.append(values)
    result = pd.concat(frames).sort_index()
    expected = pd.date_range(
        start, end, freq="h", inclusive="left", tz="UTC"
    )
    assert result.index.is_unique, f"Duplicate {kind} bar"
    missing = expected.difference(result.index)
    assert len(result.index.difference(expected)) == 0
    assert (
        kind == "spot" and list(missing) == [pd.Timestamp("2023-03-24 13:00", tz="UTC")]
    ) or len(missing) == 0, f"Unexpected {kind} gaps: {list(missing)}"
    result["observed"] = True
    if len(missing):
        result = result.reindex(expected)
        previous = result.close.ffill()
        for col in ("open", "high", "low", "close"):
            result.loc[missing, col] = previous.loc[missing]
        result.loc[missing, "volume"] = 0
        result.loc[missing, "observed"] = False
    assert np.isfinite(
        result[["open", "high", "low", "close", "volume"]].to_numpy()
    ).all()
    assert (result[["open", "high", "low", "close"]] > 0).all().all()
    assert (result.high >= result[["open", "close"]].max(axis=1)).all()
    assert (result.low <= result[["open", "close"]].min(axis=1)).all()
    result.index = result.index + pd.Timedelta(
        hours=1
    )  # close availability, not open timestamp
    return result


def load_aave(end="2026-01-01", raw=None, start="2023-02-01"):
    raw = ROOT / "data/raw" if raw is None else raw
    rows = [
        json.loads(p.read_text())
        for p in sorted((raw / "aave").glob("*.json"))
    ]
    df = pd.DataFrame(rows)
    df.index = pd.to_datetime(df.timestamp, utc=True)
    df = df.loc[df.index <= end]
    expected = pd.date_range(start, end, freq="D", tz="UTC")
    assert df.index.equals(expected), f"Aave incomplete: {len(df)}/{len(expected)}"
    df["index_value"] = [
        float(Decimal(x) / Decimal(10**27)) for x in df.normalized_income_ray
    ]
    df["apr"] = [float(Decimal(x) / Decimal(10**27)) for x in df.liquidity_rate_ray]
    assert (df.index_value.diff().dropna() >= 0).all(), "Aave negative index increment"
    previous = df.index_value.shift(1)
    df["realized_return"] = (df.index_value / previous - 1).where(
        (previous > 0) & (df.index_value > 0)
    )
    return df


def build_dataset(exploration=False, through=None):
    spot, perp, mark = [load_bars(k) for k in ("spot", "perp", "mark")]
    df = pd.DataFrame(index=spot.index)
    df["spot"] = spot.close
    df["tradable"] = spot.observed.astype(bool)
    df["perp"] = perp.close
    df["mark"] = mark.close
    df["mark_high"], df["mark_low"] = mark.high, mark.low
    df["volume"] = spot.volume
    df["basis"] = (df.perp / df.spot - 1).where(df.tradable)
    if exploration:
        df = df.loc[df.index < "2024-01-01"]
    elif through:
        df = df.loc[df.index <= through]
    raw = json.loads((ROOT / "data/raw/binance/funding.json").read_text())
    f = pd.DataFrame(raw)
    f.index = pd.to_datetime(f.fundingTime.astype("int64"), unit="ms", utc=True)
    assert f.index.is_unique, "Duplicate funding event"
    # Exchange events can be timestamped milliseconds after the nominal settlement.
    offsets = (f.index - f.index.floor("h")).total_seconds()
    assert max(offsets) < 2, "Unexpected funding settlement time"
    f.index = f.index.floor("h")
    f["rate"] = f.fundingRate.astype(float)
    f = f.loc[(f.index >= df.index.min()) & (f.index <= df.index.max())]
    funding_marks = pd.to_numeric(f.markPrice, errors="coerce")
    missing_mark = funding_marks.isna()
    assert (f.index[missing_mark] < pd.Timestamp("2024-01-01", tz="UTC")).all(), (
        "Missing settlement mark in calibration/test"
    )
    # 2023 REST funding rows omit mark. Prior hourly close is valuation proxy only;
    # all calibrated/test performance uses actual event mark from funding response.
    funding_marks = funding_marks.fillna(mark.close.reindex(f.index))
    f["cash_per_btc"] = f.rate * funding_marks
    expected = pd.date_range(
        df.index.min().ceil("8h"), df.index.max(), freq="8h", tz="UTC"
    )
    assert f.index.equals(expected), "Funding calendar gaps/extra events"
    df["funding"] = f.rate.reindex(df.index, fill_value=0)
    df["funding_cash_per_btc"] = f.cash_per_btc.reindex(df.index, fill_value=0)
    aave = load_aave("2024-01-01" if exploration else (through or "2026-01-01"))
    # Native daily index payout credited only at UTC day boundary. Never used as signal.
    df["lend_return"] = aave.realized_return.reindex(df.index, fill_value=0)
    df["lend_available"] = aave.index_value.gt(0).reindex(df.index, method="ffill")
    # One-day delay to make endpoint observation safe for signal availability.
    df["lend_apr"] = (
        aave.apr.where(aave.index_value > 0).shift(1).reindex(df.index, method="ffill")
    )
    for days in (7, 30, 90):
        df[f"carry_{days}"] = (
            df.funding.rolling(days * 24, min_periods=days * 24).sum().shift(1)
            * 365
            / days
        )
    df["vol_30"] = np.log(df.spot).diff().rolling(30 * 24).std().shift(1) * np.sqrt(
        8760
    )
    df["trend_30"] = df.spot.pct_change(30 * 24).shift(1)
    assert df[["spot", "perp", "mark", "funding"]].notna().all().all()
    assert not np.isinf(df.select_dtypes("number").to_numpy()).any()
    assert df.loc[df.index >= "2024-01-01", "lend_return"].notna().all()
    out = ROOT / "data/processed"
    out.mkdir(parents=True, exist_ok=True)
    if through:
        df.to_parquet(out / "calibration.parquet")
        return df
    df.to_parquet(out / ("exploration.parquet" if exploration else "hourly.parquet"))
    if not exploration:
        aave.to_csv(out / "aave_daily.csv", index_label="date")
    if exploration:
        return df
    report = {
        "bar_rows_per_feed": len(df),
        "funding_events": len(f),
        "funding_marks_missing_2023_only": int(missing_mark.sum()),
        "aave_daily_observations": len(aave),
        "aave_first_positive_index": str(aave.index[aave.index_value > 0][0]),
        "aave_first_valid_daily_return": str(aave.realized_return.dropna().index[0]),
        "aave_zero_index_snapshots": int((aave.index_value == 0).sum()),
        "start": str(df.index.min()),
        "end": str(df.index.max()),
        "duplicates": 0,
        "stale_spot_hours": [str(t) for t in df.index[~df.tradable]],
        "missing_mark_perp_bars": 0,
        "missing_funding_events": 0,
        "max_settlement_offset_seconds": float(max(offsets)),
        "aave_max_block_age_seconds": int(
            max(
                np.array([int(t.timestamp()) for t in aave.index])
                - aave.block_timestamp.to_numpy()
            )
        ),
        "signal_warmup_hours": 2161,
        "sha256_processed": hashlib.sha256(
            (out / "hourly.parquet").read_bytes()
        ).hexdigest(),
        "timing": "bar closes at index; decision funding rolling sum shifted 1h; Aave APR delayed 1d; actual index return only accounting",
    }
    (ROOT / "results").mkdir(exist_ok=True)
    if not exploration:
        (ROOT / "results/data_quality.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
    return df
