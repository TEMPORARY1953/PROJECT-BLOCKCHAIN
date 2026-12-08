"""Download immutable public Binance archives and native Aave daily income indices.

No orders/wallets. Credentials loaded in memory from ../HW5/.env, never logged.
Cached files support restart. UTC daily Aave sampling is exact at last block <= boundary.
"""

import argparse
import concurrent.futures as cf
import hashlib
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
from dotenv import dotenv_values
from Crypto.Hash import keccak as crypto_keccak


def keccak(value):
    return crypto_keccak.new(digest_bits=256, data=value).digest()


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
POOL = "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"


def get(url, params=None, payload=None):
    for attempt in range(7):
        try:
            r = (
                requests.get(url, params=params, timeout=40)
                if payload is None
                else requests.post(url, json=payload, timeout=40)
            )
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 6:
                raise RuntimeError(
                    f"HTTP failure at public host {requests.utils.urlparse(url).hostname}"
                ) from None
            time.sleep(min(2**attempt, 20))


def archive(job):
    kind, month = job
    name = f"BTCUSDT-1h-{month}.zip"
    branch = "spot" if kind == "spot" else "futures/um"
    series = "markPriceKlines" if kind == "mark" else "klines"
    url = (
        f"https://data.binance.vision/data/{branch}/monthly/{series}/BTCUSDT/1h/{name}"
    )
    path = RAW / "binance" / kind / name
    path.parent.mkdir(parents=True, exist_ok=True)
    check_path = path.with_suffix(".zip.CHECKSUM")
    if not path.exists():
        content = get(url).content
        expected = get(url + ".CHECKSUM").text.strip().split()[0]
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError("Binance checksum mismatch")
        path.write_bytes(content)
        check_path.write_text(expected + "\n", encoding="utf-8")
    expected = check_path.read_text().strip().split()[0]
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError("Cached archive checksum mismatch")
    return {
        "file": path.relative_to(ROOT).as_posix(),
        "url": url,
        "sha256": actual,
        "bytes": path.stat().st_size,
    }


def binance():
    months = (
        pd.date_range("2023-02-01", "2025-12-01", freq="MS").strftime("%Y-%m").tolist()
    )
    jobs = [(kind, month) for kind in ("spot", "perp", "mark") for month in months]
    with cf.ThreadPoolExecutor(max_workers=4) as executor:
        manifest = list(executor.map(archive, jobs))
    path = RAW / "binance/funding.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        start = int(pd.Timestamp("2023-01-01", tz="UTC").timestamp() * 1000)
        end = int(pd.Timestamp("2026-01-01", tz="UTC").timestamp() * 1000)
        rows = []
        while start < end:
            response = get(
                "https://fapi.binance.com/fapi/v1/fundingRate",
                params={
                    "symbol": "BTCUSDT",
                    "startTime": start,
                    "endTime": end - 1,
                    "limit": 1000,
                },
            ).json()
            if not isinstance(response, list) or not response:
                raise RuntimeError("Funding pagination incomplete")
            rows.extend(response)
            start = int(response[-1]["fundingTime"]) + 1
            print(f"funding: {len(rows)}", flush=True)
            if len(response) < 1000:
                break
            time.sleep(0.5)
        path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    manifest.append(
        {
            "file": path.relative_to(ROOT).as_posix(),
            "url": "https://fapi.binance.com/fapi/v1/fundingRate",
            "params": {
                "symbol": "BTCUSDT",
                "startTime": "2023-01-01",
                "endTime": "2026-01-01",
                "limit": 1000,
            },
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    )
    (RAW / "binance_manifest.json").write_text(
        json.dumps(
            {"retrieved_at": datetime.now(timezone.utc).isoformat(), "files": manifest},
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Binance completed: {len(manifest)} files", flush=True)


def binance_rest(start_date="2023-02-01", end_date="2026-01-01"):
    """Equivalent public REST source when large binary archive downloads stall."""
    manifest = []
    for kind, base, endpoint in [
        ("spot", "https://api.binance.com", "/api/v3/klines"),
        ("perp", "https://fapi.binance.com", "/fapi/v1/klines"),
        ("mark", "https://fapi.binance.com", "/fapi/v1/markPriceKlines"),
    ]:
        out = RAW / "binance" / kind
        out.mkdir(parents=True, exist_ok=True)
        for month in pd.date_range(start_date, end_date, freq="MS", inclusive="left", tz="UTC"):
            path = out / (month.strftime("%Y-%m") + ".json")
            if not path.exists():
                start = int(month.timestamp() * 1000)
                end = int((month + pd.offsets.MonthBegin(1)).timestamp() * 1000)
                params = {
                    "symbol": "BTCUSDT",
                    "interval": "1h",
                    "startTime": start,
                    "endTime": end - 1,
                    "limit": 1000,
                }
                rows = get(base + endpoint, params=params).json()
                if not isinstance(rows, list) or not rows:
                    raise ValueError(f"Empty monthly {kind} response: {month}")
                if len(rows) != (end - start) // 3600000:
                    print(
                        f"Observed gaps: {kind} {month} got {len(rows)}, expected {(end - start) // 3600000}",
                        flush=True,
                    )
                path.write_text(json.dumps(rows), encoding="utf-8")
                time.sleep(0.15)
            manifest.append(
                {
                    "file": path.relative_to(ROOT).as_posix(),
                    "url": base + endpoint,
                    "month": month.strftime("%Y-%m"),
                    "symbol": "BTCUSDT",
                    "interval": "1h",
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            )
        print(f"{kind} completed", flush=True)
    path = RAW / "binance/funding.json"
    if not path.exists():
        funding_start = "2023-01-01" if start_date == "2023-02-01" else start_date
        start = int(pd.Timestamp(funding_start, tz="UTC").timestamp() * 1000)
        end = int(pd.Timestamp(end_date, tz="UTC").timestamp() * 1000)
        rows = []
        while start < end:
            obj = get(
                "https://fapi.binance.com/fapi/v1/fundingRate",
                params={
                    "symbol": "BTCUSDT",
                    "startTime": start,
                    "endTime": end,
                    "limit": 1000,
                },
            ).json()
            if not isinstance(obj, list) or not obj:
                raise ValueError("Funding response incomplete")
            rows.extend(obj)
            start = int(obj[-1]["fundingTime"]) + 1
            if len(obj) < 1000:
                break
            time.sleep(0.5)
        path.write_text(json.dumps(rows), encoding="utf-8")
    # Funding settlement may occur milliseconds AFTER the nominal boundary.
    # Fetch a 2-second buffer so terminal 00:00 cash flow is not silently lost.
    rows = json.loads(path.read_text())
    terminal = int(pd.Timestamp(end_date, tz="UTC").timestamp() * 1000)
    if int(rows[-1]["fundingTime"]) < terminal:
        extra = get(
            "https://fapi.binance.com/fapi/v1/fundingRate",
            params={
                "symbol": "BTCUSDT",
                "startTime": int(rows[-1]["fundingTime"]) + 1,
                "endTime": terminal + 1999,
                "limit": 1000,
            },
        ).json()
        if not isinstance(extra, list) or not extra:
            raise ValueError("Terminal funding settlement unavailable")
        rows.extend(extra)
        path.write_text(json.dumps(rows), encoding="utf-8")
    manifest.append(
        {
            "file": path.relative_to(ROOT).as_posix(),
            "url": "https://fapi.binance.com/fapi/v1/fundingRate",
            "start": start_date,
            "end_inclusive": f"{end_date} plus 1999ms boundary buffer",
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    )
    (RAW / "binance_manifest.json").write_text(
        json.dumps(
            {
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "files": manifest,
                "fallback_reason": "Binary archive response read timeout; equivalent public REST series",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("Binance REST complete", flush=True)


class RateGate:
    def __init__(self, interval):
        self.interval, self.lock, self.last = interval, threading.Lock(), 0

    def wait(self):
        with self.lock:
            time.sleep(max(0, self.interval - (time.monotonic() - self.last)))
            self.last = time.monotonic()


def aave(start_date="2023-02-01", end_date="2026-01-01"):
    env = dotenv_values(ROOT.parent / "HW5/.env")
    key = env.get("ETHERSCAN_API_KEY")
    rpc = env.get("ETH_RPC_URL") or "https://eth-mainnet.public.blastapi.io"
    if not key:
        raise RuntimeError("ETHERSCAN_API_KEY missing; provide locally via HW5/.env")
    # Refuse sending credentials to arbitrary hosts.
    if requests.utils.urlparse(rpc).hostname != "eth-mainnet.public.blastapi.io":
        rpc = "https://eth-mainnet.public.blastapi.io"
    out = RAW / "aave"
    out.mkdir(parents=True, exist_ok=True)
    eth_gate, rpc_gate = RateGate(0.6), RateGate(0.65)
    selector = (
        "0x"
        + keccak(b"getReserveNormalizedIncome(address)")[:4].hex()
        + USDT[2:].zfill(64)
    )
    reserve_selector = (
        "0x" + keccak(b"getReserveData(address)")[:4].hex() + USDT[2:].zfill(64)
    )

    def rpc_call(method, params):
        for attempt in range(8):
            rpc_gate.wait()
            obj = get(
                rpc,
                payload={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            ).json()
            if "result" in obj:
                return obj["result"]
            time.sleep(min(2**attempt, 20))
        raise RuntimeError(
            "Archive RPC exhausted retries (response omitted to protect endpoint)"
        )

    def sample(stamp):
        path = out / (stamp.strftime("%Y-%m-%d") + ".json")
        if path.exists():
            return json.loads(path.read_text())
        target = int(stamp.timestamp())
        for attempt in range(8):
            eth_gate.wait()
            obj = get(
                "https://api.etherscan.io/v2/api",
                params={
                    "chainid": 1,
                    "module": "block",
                    "action": "getblocknobytime",
                    "timestamp": target,
                    "closest": "before",
                    "apikey": key,
                },
            ).json()
            if obj.get("status") == "1" and str(obj.get("result", "")).isdigit():
                block = int(obj["result"])
                break
            time.sleep(min(2**attempt, 20))
        else:
            raise RuntimeError("Etherscan block lookup exhausted retries")
        header = rpc_call("eth_getBlockByNumber", [hex(block), False])
        income = rpc_call("eth_call", [{"to": POOL, "data": selector}, hex(block)])
        # Native current APR is signal observable at boundary, not the next day's return.
        reserve = rpc_call(
            "eth_call", [{"to": POOL, "data": reserve_selector}, hex(block)]
        )
        words = [int(reserve[i : i + 64], 16) for i in range(2, len(reserve), 64)]
        row = {
            "timestamp": stamp.isoformat(),
            "block": block,
            "block_hash": header["hash"],
            "block_timestamp": int(header["timestamp"], 16),
            "normalized_income_ray": str(int(income, 16)),
            "liquidity_rate_ray": str(words[2]),
            "reserve": USDT,
            "pool": POOL,
            "chain_id": 1,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }
        if not 0 <= target - row["block_timestamp"] <= 120:
            raise ValueError("Historical block too far from UTC boundary")
        path.write_text(json.dumps(row, indent=2), encoding="utf-8")
        return row

    stamps = pd.date_range(start_date, end_date, freq="D", tz="UTC")
    with cf.ThreadPoolExecutor(max_workers=3) as executor:
        for i, row in enumerate(executor.map(sample, stamps)):
            if i % 30 == 0:
                print(f"Aave {i + 1}/{len(stamps)} {row['timestamp']}", flush=True)
    print("Native Aave daily index complete", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", choices=["binance", "binance-rest", "aave"])
    args = p.parse_args()
    {"binance": binance, "binance-rest": binance_rest, "aave": aave}[args.source]()
