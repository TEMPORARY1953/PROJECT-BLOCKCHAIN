"""Bounded, read-only public API reconnaissance. No credentials or trades.

Run from the project root. Responses are evidence, not a research dataset.
Each endpoint is called once, with a 15-second timeout and 1 MiB body cap.
"""
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from privacy_utils import public_response

OUT = Path("docs/evidence/public_api_probe.json")
CAP = 1024 * 1024


def ms(date):
    return int(datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp() * 1000)


def run():
    start, end = ms("2026-12-01T00:00:00"), ms("2026-12-01T03:00:00")
    old, old_end = ms("2024-01-01T00:00:00"), ms("2024-01-01T03:00:00")
    cases = []

    def get(name, url, params):
        cases.append((name, url + "?" + urllib.parse.urlencode(params), None))

    def post(name, url, body):
        cases.append((name, url, body))

    for symbol in ("BTCUSDT", "ETHUSDT"):
        params = dict(symbol=symbol, interval="1h", startTime=start, endTime=end - 1, limit=3)
        get("binance_spot_" + symbol, "https://api.binance.com/api/v3/klines", params)
        get("binance_perp_" + symbol, "https://fapi.binance.com/fapi/v1/klines", params)
        get("binance_funding_" + symbol, "https://fapi.binance.com/fapi/v1/fundingRate",
            dict(symbol=symbol, startTime=start, endTime=start + 86400000 - 1, limit=3))
    for year in (2019, 2024):
        get(f"binance_funding_{year}", "https://fapi.binance.com/fapi/v1/fundingRate",
            dict(symbol="BTCUSDT", startTime=ms(f"{year}-09-10T00:00:00"),
                 endTime=ms(f"{year}-09-11T00:00:00"), limit=3))
    hl = "https://api.hyperliquid.xyz/info"
    post("hyperliquid_meta", hl, {"type": "meta"})
    for coin in ("BTC", "ETH"):
        for label, s, e in (("recent", start, end), ("2024", old, old_end)):
            post(f"hyperliquid_candles_{coin}_{label}", hl,
                 {"type": "candleSnapshot", "req": {"coin": coin, "interval": "1h", "startTime": s, "endTime": e - 1}})
            post(f"hyperliquid_funding_{coin}_{label}", hl,
                 {"type": "fundingHistory", "coin": coin, "startTime": s, "endTime": e - 1})
    query = """query Rates($req: BorrowAPYHistoryRequest!, $sup: SupplyAPYHistoryRequest!) {
      borrowAPYHistory(request: $req) { date avgRate { value } }
      supplyAPYHistory(request: $sup) { date avgRate { value } }
    }"""
    args = {"market": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2",
            "underlyingToken": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
            "window": "LAST_DAY", "chainId": 1}
    post("aave_usdc_last_day", "https://api.v3.aave.com/graphql",
         {"query": query, "variables": {"req": args, "sup": args}})
    post("ethereum_public_rpc", "https://ethereum-rpc.publicnode.com",
         {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []})
    # This checksum is tiny; no market-data archive is downloaded.
    get("binance_archive_checksum", "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2024-01.zip.CHECKSUM", {})
    results = []
    for name, url, body in cases:
        entry = {"name": name, "url": url, "request_body": body,
                 "retrieved_at_utc": datetime.now(timezone.utc).isoformat()}
        request = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                         headers={"Content-Type": "application/json", "User-Agent": "DeFi-Phase0-Recon/1.0"})
        try:
            try:
                response = urllib.request.urlopen(request, timeout=15)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                raw = response.read(CAP + 1)
                entry.update(http_status=response.status, bytes_read=len(raw), capped=len(raw) > CAP)
                if len(raw) > CAP:
                    entry["error"] = "Body exceeds cap; not retained"
                else:
                    entry["sha256"] = hashlib.sha256(raw).hexdigest()
                    try:
                        payload = json.loads(raw)
                    except (ValueError, UnicodeDecodeError):
                        payload = raw.decode("utf-8", errors="replace")
                    stored_payload = public_response(payload)
                    if stored_payload != payload:
                        entry["privacy_redactions"] = ["client_ip_in_error_html"]
                        entry["sha256_scope"] = "original response bytes, before privacy redaction"
                    entry["response"] = stored_payload
                    if isinstance(payload, list):
                        entry["rows"] = len(payload)
                    if isinstance(payload, dict) and "universe" in payload:
                        entry["instruments"] = [x["name"] for x in payload["universe"]]
        except Exception as error:  # evidence must also record network failures
            entry["error"] = f"{type(error).__name__}: {error}"
        results.append(entry)
        print(name, entry.get("http_status"), entry.get("rows"), entry.get("error", ""), flush=True)
        OUT.write_text(json.dumps({"purpose": "Phase 0 availability only; no EDA or performance experiment",
                                   "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
        time.sleep(0.25)


if __name__ == "__main__":
    run()
