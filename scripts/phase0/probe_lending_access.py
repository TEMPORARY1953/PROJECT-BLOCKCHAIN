"""Bounded read-only lending access checks; never import or execute HW5 code.

Run from FinalProject using the existing .venv-phase0. Only allowlisted response
fields are persisted. Credentials stay in memory and go only to their own host.
No retries, no research dataset, no paid endpoints, no wallet methods.
"""
import argparse
import ast
import base64
import hashlib
import json
import re
import time
import zlib
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

import requests
from eth_hash.auto import keccak

ROOT = Path(__file__).resolve().parents[2]
HW5 = ROOT.parent / "HW5"
OUT = ROOT / "docs/evidence/lending_access_probe.json"
POOL = "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
TOPIC = "0x" + keccak(b"ReserveDataUpdated(address,uint256,uint256,uint256,uint256,uint256)").hex()
TOPIC1 = "0x" + USDC[2:].zfill(64)
RAY = Decimal(10) ** 27
EXCLUDED = {".git", ".venv", ".runtime", "__pycache__", ".ipynb_checkpoints"}


def now():
    return datetime.now(timezone.utc).isoformat()


def env_values():
    values = {}
    for line in (HW5 / ".env").read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("\"'")
    return values


def inventory():
    # Hash .env for an in-process unchanged check, but never persist its hash.
    return {str(p.relative_to(HW5)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in HW5.rglob("*") if p.is_file()
            and not EXCLUDED.intersection(p.relative_to(HW5).parts)}


def local_review(env):
    nb = json.loads((HW5 / "analysis.ipynb").read_text(encoding="utf-8"))
    sources = ["".join(c.get("source", [])) for c in nb["cells"]]
    packed = next(n.value for source in sources if "packed_data =" in source
                  for n in ast.parse(source).body if isinstance(n, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == "packed_data" for t in n.targets))
    # Literal data only. Do not execute notebook code or its refresh paths.
    snap = json.loads(zlib.decompress(base64.b64decode(ast.literal_eval(packed))))
    graph = snap["graph"]
    times = sorted(int(r["timestamp"]) for r in graph)
    coverage = snap["graph_coverage"]
    eth = snap["etherscan_coverage"]
    text_files, candidates = 0, 0
    patterns = [r'gateway(?:-arbitrum)?\.thegraph\.com/api/([a-fA-F0-9]{32})(?:/|\\/)',
                r'(?:THE_GRAPH_API_KEY|THEGRAPH_API_KEY|GRAPH_API_KEY)\s*[=:]\s*["\x27]?([a-fA-F0-9]{32})']
    for path in HW5.rglob("*"):
        if (path.is_file() and not EXCLUDED.intersection(path.relative_to(HW5).parts)
                and path.suffix.lower() in {".py",".json",".jsonl",".ipynb",".md",".txt",".toml",".yaml",".yml"}):
            text_files += 1
            content = path.read_text(encoding="utf-8-sig",errors="replace")
            candidates += sum(len(re.findall(pattern,content)) for pattern in patterns)
    embedded_secret_absent = not any(v in json.dumps(snap,ensure_ascii=False)
                                    for k,v in env.items() if "KEY" in k and v)
    return {
        "credentials": {k: {"present": bool(v),
                              "placeholder": v.lower() in {"", "yourapikeytoken", "your_api_key", "changeme"},
                              "host": urlsplit(v).hostname if v.startswith("https://") else None}
                        for k, v in env.items()},
        "graph_gateway_key_present_in_env": any(k in env and bool(env[k]) for k in
            ("THE_GRAPH_API_KEY", "THEGRAPH_API_KEY", "GRAPH_API_KEY")),
        "graph_credential_pattern_scan": {"text_files":text_files,"candidates":candidates,
            "scope":"32-hex gateway path and named key assignments; not a universal secret detector"},
        "configured_api_key_absent_from_decoded_snapshot":embedded_secret_absent,
        "notebook": {"cells": len(nb["cells"]), "code_executed_by_probe": False,
            "graph_rows": len(graph), "graph_unique_ids": len({r["id"] for r in graph}),
            "graph_timestamp_min": times[0], "graph_timestamp_max": times[-1],
            "graph_columns": sorted(graph[0]), "graph_distinct_timestamps": len(set(times)),
            "graph_max_gap_seconds": max(b-a for a,b in zip(times,times[1:])),
            "graph_coverage": {k: coverage[k] for k in ("complete", "rows", "pages", "meta") if k in coverage},
            "etherscan": {k: eth[k] for k in ("complete", "events", "requested_start_utc", "requested_end_exclusive_utc", "retrieved_at_utc") if k in eth},
            "etherscan_range_count": len(eth["ranges"]),
            "embedded_transfers": len(snap["transfers"]),
            "refresh_etherscan_default_false": any("REFRESH_ETHERSCAN = False" in s for s in sources)},
        "legacy_etherscan_status": json.loads((HW5 / "data/raw/etherscan_api_status.json").read_text()),
        "source_hashes": {name: hashlib.sha256((HW5/name).read_bytes()).hexdigest() for name in
            ("fetch_data.py", "analysis.ipynb", "README.md", "REPORT.md", "requirements.txt", ".env.example")}}


class Probe:
    def __init__(self):
        self.rows = []
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "FinalProject-lending-access-recon/1.0"

    def request(self, name, url, *, payload=None, params=None, limit=1024*1024):
        row = {"name": name, "at_utc": now(), "host": urlsplit(url).hostname}
        # URL and request parameters are never copied from credential-bearing requests.
        self.rows.append(row)
        try:
            with self.session.request("POST" if payload else "GET", url, json=payload,
                    params=params, timeout=(8, 18), stream=True, allow_redirects=False) as response:
                row["http_status"] = response.status_code
                chunks, size = [], 0
                for chunk in response.iter_content(16384):
                    size += len(chunk)
                    if size > limit:
                        row.update(body_limit_exceeded=True, bytes_read=size)
                        return None
                    chunks.append(chunk)
                body = b"".join(chunks)
                row["bytes_read"] = len(body)
                row["content_type"] = response.headers.get("Content-Type", "").split(";")[0]
                try:
                    obj = json.loads(body)
                except (ValueError, UnicodeError):
                    row["json"] = False
                    return None
                row["json"] = True
                return obj
        except requests.RequestException as error:
            # Exception messages may contain URL credentials. Persist type only.
            row["transport_error_type"] = type(error).__name__
            return None

    def rpc(self, name, url, method, params):
        obj = self.request(name, url, payload={"jsonrpc": "2.0", "id": 1,
                                               "method": method, "params": params})
        row = self.rows[-1]
        row.update(method=method, params=params)
        if not isinstance(obj, dict):
            return None
        if "error" in obj:
            row["rpc_error_code"] = obj["error"].get("code")
            message = str(obj["error"].get("message", "")).lower()
            row["rpc_error_category"] = ("range_limit" if "range" in message or "block" in message
                                          else "request_rejected")
            return None
        return obj.get("result")


def summarize_logs(logs):
    if not isinstance(logs, list):
        return {"valid_logs": False}
    result = []
    for log in logs:
        if log["address"].lower() != POOL.lower() or log["topics"][:2] != [TOPIC, TOPIC1]:
            raise ValueError("Unexpected log identity")
        data = log["data"][2:]
        if len(data) != 5*64:
            raise ValueError("Unexpected ReserveDataUpdated ABI")
        words = [int(data[i:i+64], 16) for i in range(0, len(data), 64)]
        result.append({k:log[k] for k in ("blockNumber", "blockHash", "transactionHash", "logIndex")})
        result[-1].update(liquidityRate=str(words[0]), liquidityIndex=str(words[3]),
                          supply_apr_fraction=str(Decimal(words[0])/RAY))
    return {"count": len(logs), "decoded": result}


def online(env):
    p = Probe()
    obj = p.request("aave_typename", "https://api.v3.aave.com/graphql",
                    payload={"query":"{ __typename }"})
    p.rows[-1]["data_returned"] = isinstance(obj, dict) and bool(obj.get("data"))
    graph_url = env.get("THEGRAPH_URL", "")
    if urlsplit(graph_url).hostname == "metisapi.0xgraph.xyz":
        obj = p.request("metis_meta_reserves", graph_url, payload={"query":
            "{ _meta { deployment block { number timestamp hash } hasIndexingErrors } reserves(first:10) { id symbol decimals } }"})
        if isinstance(obj, dict) and isinstance(obj.get("data"), dict):
            p.rows[-1]["data"] = obj["data"]
            meta = obj["data"]["_meta"]
            reserve = next(r["id"] for r in obj["data"]["reserves"] if r["symbol"] == "m.USDC")
            block = meta["block"]["number"]
            for suffix, bounds in [("2024", "timestamp_gte:1704067200,timestamp_lt:1704153600"),
                                   ("2026", "timestamp_gte:1793491200,timestamp_lt:1794096000")]:
                query = ('{ reserveParamsHistoryItems(first:3,orderBy:timestamp,orderDirection:asc,'
                         f'block:{{number:{block}}},where:{{reserve:"{reserve}",{bounds}}}) '
                         '{ id timestamp liquidityRate variableBorrowRate liquidityIndex } }')
                obj = p.request("metis_history_"+suffix, graph_url, payload={"query":query})
                p.rows[-1]["query"] = query
                if isinstance(obj, dict):
                    p.rows[-1]["graphql_error"] = bool(obj.get("errors"))
                    if isinstance(obj.get("data"), dict):
                        p.rows[-1]["data"] = obj["data"]
    # Missing Graph Network credentials: one unauthenticated diagnostic only.
    obj = p.request("graph_ethereum_no_key", "https://gateway.thegraph.com/api/subgraphs/id/"
                    "Cd2gEDVeqnjBn1hSeqFMitw8Q1iiyV9FYUZkLNRcL87g",
                    payload={"query":"{ _meta { block { number } } }"})
    if isinstance(obj, dict):
        p.rows[-1]["graphql_error"] = bool(obj.get("errors"))
        p.rows[-1]["data_returned"] = bool(obj.get("data"))
    key = env.get("ETHERSCAN_API_KEY")
    if key:
        params = {"chainid":1,"module":"logs","action":"getLogs","address":POOL,
                  "fromBlock":19000000,"toBlock":19000100,"topic0":TOPIC,
                  "topic1":TOPIC1,"topic0_1_opr":"and","page":1,"offset":3}
        obj = p.request("etherscan_usdc_historical_logs", "https://api.etherscan.io/v2/api",
                        params={**params,"apikey":key})
        p.rows[-1]["params_without_key"] = params
        if isinstance(obj, dict):
            p.rows[-1]["api_status"] = obj.get("status")
            p.rows[-1]["success"] = obj.get("status") == "1"
            if obj.get("status") == "1":
                p.rows[-1]["logs"] = summarize_logs(obj.get("result"))
            else:
                p.rows[-1]["invalid_key"] = "invalid api key" in str(obj.get("result", "")).lower()
    rpc_url = env.get("ETH_RPC_URL", "")
    if urlsplit(rpc_url).hostname == "eth-mainnet.public.blastapi.io":
        chain = p.rpc("blast_chain", rpc_url, "eth_chainId", [])
        p.rows[-1]["chain_id_hex"] = chain
        for block in (19000000, 24000000):
            tag = hex(block)
            data = p.rpc(f"blast_block_{block}", rpc_url, "eth_getBlockByNumber", [tag,False])
            if isinstance(data, dict):
                p.rows[-1]["block"] = {k:data[k] for k in ("number","hash","timestamp")}
            calldata = "0x"+keccak(b"getReserveData(address)")[:4].hex()+USDC[2:].zfill(64)
            data = p.rpc(f"blast_reserve_{block}", rpc_url, "eth_call", [{"to":POOL,"data":calldata},tag])
            if isinstance(data, str) and data.startswith("0x") and len(data[2:]) >= 7*64:
                words = [int(data[i:i+64],16) for i in range(2,len(data),64)]
                p.rows[-1]["reserve"] = {"abi_words":len(words),"liquidityIndex":str(words[1]),
                    "liquidityRate":str(words[2]),"supply_apr_fraction":str(Decimal(words[2])/RAY),
                    "last_update_timestamp":words[6]}
            calldata = "0x"+keccak(b"getReserveNormalizedIncome(address)")[:4].hex()+USDC[2:].zfill(64)
            data = p.rpc(f"blast_income_{block}", rpc_url, "eth_call", [{"to":POOL,"data":calldata},tag])
            if isinstance(data,str) and data.startswith("0x"):
                p.rows[-1]["normalized_income_ray"] = str(int(data,16))
        data = p.rpc("blast_usdc_logs_2024",rpc_url,"eth_getLogs",[{"address":POOL,
                     "fromBlock":hex(19000000),"toBlock":hex(19000100),"topics":[TOPIC,TOPIC1]}])
        if isinstance(data,list):
            p.rows[-1]["logs"] = summarize_logs(data)
    obj = p.request("defillama_yield_chart", "https://yields.llama.fi/chart/"
                    "aa70268e-4b52-42bf-a116-608b370f9501",limit=1024*1024)
    if isinstance(obj,dict):
        p.rows[-1]["data_returned"] = isinstance(obj.get("data"),list) and bool(obj["data"])
    return p.rows


def followup(env):
    p = Probe()
    key = env["ETHERSCAN_API_KEY"]
    api = "https://api.etherscan.io/v2/api"
    for label,stamp in [("2026",1793491200)]:
        params = {"chainid":1,"module":"block","action":"getblocknobytime",
                  "timestamp":stamp,"closest":"before"}
        obj = p.request("etherscan_block_"+label,api,params={**params,"apikey":key})
        p.rows[-1]["params_without_key"] = params
        if isinstance(obj,dict):
            p.rows[-1]["api_status"] = obj.get("status")
            if obj.get("status") == "1" and str(obj.get("result","")).isdigit():
                p.rows[-1]["block_number"] = int(obj["result"])
    blocks = [("crosscheck_2024",19000032)]
    if "block_number" in p.rows[0]:
        blocks.append(("2026",p.rows[0]["block_number"]))
    rpc_url = env["ETH_RPC_URL"]
    if urlsplit(rpc_url).hostname != "eth-mainnet.public.blastapi.io":
        raise ValueError("Follow-up RPC host is outside the public allowlist")
    for label,block in blocks:
        time.sleep(0.6)
        params = {"chainid":1,"module":"logs","action":"getLogs","address":POOL,
                  "fromBlock":block,"toBlock":block if "crosscheck" in label else block+100,
                  "topic0":TOPIC,"topic1":TOPIC1,"topic0_1_opr":"and","page":1,"offset":10}
        obj = p.request("etherscan_logs_"+label,api,params={**params,"apikey":key})
        p.rows[-1]["params_without_key"] = params
        if isinstance(obj,dict):
            p.rows[-1]["api_status"] = obj.get("status")
            if obj.get("status") == "1":
                p.rows[-1]["logs"] = summarize_logs(obj["result"])
        calldata = "0x"+keccak(b"getReserveData(address)")[:4].hex()+USDC[2:].zfill(64)
        data = p.rpc("blast_reserve_"+label,rpc_url,"eth_call",[{"to":POOL,"data":calldata},hex(block)])
        if isinstance(data,str) and data.startswith("0x") and len(data[2:]) == 15*64:
            words = [int(data[i:i+64],16) for i in range(2,len(data),64)]
            p.rows[-1]["reserve"] = {"liquidityIndex":str(words[1]),"liquidityRate":str(words[2]),
                                     "supply_apr_fraction":str(Decimal(words[2])/RAY)}
    # Identify why the 101-block log query failed; retry only a single block.
    data = p.rpc("blast_logs_one_block",rpc_url,"eth_getLogs",[{"address":POOL,
                 "fromBlock":hex(19000032),"toBlock":hex(19000032),"topics":[TOPIC,TOPIC1]}])
    if isinstance(data,list):
        p.rows[-1]["logs"] = summarize_logs(data)
    url = "https://yields.llama.fi/chart/aa70268e-4b52-42bf-a116-608b370f9501"
    obj = p.request("defillama_chart_metadata",url)
    if isinstance(obj,dict) and isinstance(obj.get("data"),list) and obj["data"]:
        rows = obj["data"]
        fields = ("timestamp","apy","apyBase","apyReward","apyBaseBorrow","apyRewardBorrow")
        times = sorted(datetime.fromisoformat(r["timestamp"].replace("Z","+00:00")) for r in rows)
        p.rows[-1]["chart"] = {"pool_id":"aa70268e-4b52-42bf-a116-608b370f9501",
            "rows_received_not_persisted":len(rows),"columns":sorted(rows[0]),
            "timestamp_min":times[0].isoformat(),"timestamp_max":times[-1].isoformat(),
            "duplicate_timestamps":len(times)-len(set(times)),
            "min_gap_seconds":min((b-a).total_seconds() for a,b in zip(times,times[1:])),
            "max_gap_seconds":max((b-a).total_seconds() for a,b in zip(times,times[1:])),
            "apyBase_null_count":sum(r.get("apyBase") is None for r in rows),
            "diagnostic_samples":[{k:r[k] for k in fields if k in r} for r in [rows[0],rows[-1]]]}
    return p.rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online",action="store_true",help="Run bounded free/public access checks")
    parser.add_argument("--followup",action="store_true",help="Append bounded cross-checks to existing evidence")
    parser.add_argument("--refresh-local",action="store_true",help="Refresh local audit only; preserve network evidence")
    args = parser.parse_args()
    if sum((args.online,args.followup,args.refresh_local)) > 1:
        parser.error("Choose one mode")
    started = now()
    before = inventory()
    env = env_values()
    if args.refresh_local:
        result = json.loads(OUT.read_text(encoding="utf-8"))
        result["local_review"] = local_review(env)
        result["local_refreshed_at_utc"] = started
    elif args.followup:
        result = json.loads(OUT.read_text(encoding="utf-8"))
        result["followup_requests"] = followup(env)
        result["followup_started_at_utc"] = started
    else:
        result = {"started_at_utc":started,"scope":"access reconnaissance only; not Phase 1",
                  "local_review":local_review(env)}
    if args.online:
        result["requests"] = online(env)
    after = inventory()
    result["hw5_unchanged"] = before == after
    result["hw5_verified_file_count"] = len(before)
    result["hw5_excluded_directories"] = sorted(EXCLUDED)
    result["finished_at_utc"] = now()
    serialized = json.dumps(result,ensure_ascii=False,indent=2)
    # Never persist any actual API key. Public URLs are not secrets.
    for k,v in env.items():
        if "KEY" in k and v and v in serialized:
            raise ValueError("Credential detected in allowlisted evidence; refusing to write")
    if not result["hw5_unchanged"]:
        raise ValueError("HW5 changed during audit")
    OUT.write_text(serialized+"\n",encoding="utf-8",newline="\n")
    print(json.dumps({"evidence":"docs/evidence/lending_access_probe.json",
                      "hw5_unchanged":result["hw5_unchanged"],
                      "requests":[{k:r[k] for k in ("name","http_status","transport_error_type","api_status") if k in r}
                                  for r in result.get("followup_requests" if args.followup else "requests",[])]},indent=2))


if __name__ == "__main__":
    main()
