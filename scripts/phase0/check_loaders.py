"""Tiny real-data loader smoke checks, without strategy backtests or EDA."""
import importlib.metadata
import json
import os
from datetime import datetime, timezone
from pathlib import Path

os.environ["DATA_PATH"] = str(Path("tmp/phase0-loader-cache").resolve())

from fractal.loaders.binance import BinanceFundingLoader, BinancePriceLoader, BinanceSpotPriceLoader
from fractal.loaders.hyperliquid import HyperliquidFundingRatesLoader, HyperliquidPerpsPricesLoader


def main():
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    end = datetime(2026, 12, 1, 3, tzinfo=timezone.utc)
    loaders = [
        BinanceSpotPriceLoader("BTCUSDT", interval="1h", start_time=start, end_time=end),
        BinancePriceLoader("BTCUSDT", interval="1h", start_time=start, end_time=end),
        BinanceFundingLoader("BTCUSDT", start_time=start, end_time=end),
        HyperliquidPerpsPricesLoader("BTC", interval="1h", start_time=start, end_time=end),
        HyperliquidFundingRatesLoader("BTC", start_time=start, end_time=end),
    ]
    results = []
    for loader in loaders:
        row = {"loader": type(loader).__name__}
        try:
            data = loader.read(with_run=True)
            row.update(rows=len(data), columns=list(data.columns), timezone=str(data.index.tz),
                       first=str(data.index.min()), last=str(data.index.max()),
                       monotonic=bool(data.index.is_monotonic_increasing), duplicates=int(data.index.duplicated().sum()),
                       missing_values=int(data.isna().sum().sum()),
                       gaps_seconds=sorted(set(data.index.to_series().diff().dropna().dt.total_seconds().tolist())))
            assert len(data) > 0 and row["timezone"] == "UTC" and row["monotonic"]
            assert row["duplicates"] == 0 and row["missing_values"] == 0
            cached = loader.read(with_run=False)
            assert cached.equals(data), "Cache replay differs"
            row["cache_replay_equal"] = True
            row["status"] = "passed"
        except Exception as error:
            row.update(status="failed", error=f"{type(error).__name__}: {error}")
        results.append(row)
        print(row, flush=True)
    Path("docs/evidence/loader_smoke.json").write_text(json.dumps({
        "fractal_defi": importlib.metadata.version("fractal-defi"),
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "availability and schema only; no strategy performance inference",
        "results": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    if any(row["status"] != "passed" for row in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
