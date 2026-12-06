"""Small diagnostic follow-up: Aave access and historical Ethereum reads."""
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from privacy_utils import public_response


def main():
    rpc = "https://ethereum-rpc.publicnode.com"
    pool_v3 = "0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8"
    pool_v2 = "0xb4e16d0168e52d35cacd2c6185b44281ec28c9dc"
    historical = hex(19_000_000)
    cases = [
        ("binance_spot_2024", "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1h&startTime=1704067200000&endTime=1704077999999&limit=3", None),
        ("binance_perp_2024", "https://fapi.binance.com/fapi/v1/klines?symbol=BTCUSDT&interval=1h&startTime=1704067200000&endTime=1704077999999&limit=3", None),
        ("aave_get", "https://api.v3.aave.com/graphql", None),
        ("aave_typename", "https://api.v3.aave.com/graphql", {"query": "{ __typename }"}),
        ("rpc_historical_block", rpc, {"jsonrpc": "2.0", "id": 1, "method": "eth_getBlockByNumber", "params": [historical, False]}),
        ("rpc_v3_historical_slot0", rpc, {"jsonrpc": "2.0", "id": 2, "method": "eth_call", "params": [{"to": pool_v3, "data": "0x3850c7bd"}, historical]}),
        ("rpc_v2_historical_reserves", rpc, {"jsonrpc": "2.0", "id": 3, "method": "eth_call", "params": [{"to": pool_v2, "data": "0x0902f1ac"}, historical]}),
        ("rpc_recent_gas", rpc, {"jsonrpc": "2.0", "id": 4, "method": "eth_feeHistory", "params": ["0x2", "latest", []]}),
    ]
    rows = []
    for name, url, body in cases:
        row = dict(name=name, url=url, request_body=body, retrieved_at_utc=datetime.now(timezone.utc).isoformat())
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
        try:
            try:
                response = urllib.request.urlopen(req, timeout=15)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                raw = response.read(65537)
                row.update(http_status=response.status, capped=len(raw) > 65536)
                if len(raw) <= 65536:
                    try:
                        payload = json.loads(raw)
                    except (ValueError, UnicodeDecodeError):
                        payload = raw.decode("utf-8", errors="replace")
                    # The historic block's transaction hashes are irrelevant here.
                    if name == "rpc_historical_block" and isinstance(payload, dict) and isinstance(payload.get("result"), dict):
                        payload["result"] = {key: payload["result"].get(key) for key in ("number", "hash", "timestamp", "baseFeePerGas")}
                        row["response_selection"] = "block metadata only"
                    stored_payload = public_response(payload)
                    if stored_payload != payload:
                        row["privacy_redactions"] = ["client_ip_in_error_html"]
                    row["response"] = stored_payload
        except Exception as error:
            row["error"] = f"{type(error).__name__}: {error}"
        rows.append(row)
        print(name, row.get("http_status"), row.get("error", ""), flush=True)
    Path("docs/evidence/api_followup.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
