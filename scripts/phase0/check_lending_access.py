"""Offline verification of actual lending access evidence and ray arithmetic."""
import ast
import hashlib
import importlib.metadata as metadata
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from probe_lending_access import HW5, ROOT, TOPIC, env_values


def main():
    evidence_path = ROOT / "docs/evidence/lending_access_probe.json"
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    rows = {r["name"]:r for r in evidence["requests"]+evidence["followup_requests"]}
    checks = {}
    checks["hw5_unchanged_during_probes"] = evidence["hw5_unchanged"]
    checks["hw5_sources_still_match"] = all(hashlib.sha256((HW5/name).read_bytes()).hexdigest() == digest
        for name,digest in evidence["local_review"]["source_hashes"].items())
    checks["aave_403_recorded"] = rows["aave_typename"]["http_status"] == 403
    checks["graph_ethereum_no_data"] = not rows["graph_ethereum_no_key"]["data_returned"]
    checks["etherscan_key_works_2024_2026"] = all(rows[n]["api_status"] == "1" and rows[n]["logs"]["count"] > 0
        for n in ("etherscan_usdc_historical_logs","etherscan_logs_crosscheck_2024","etherscan_logs_2026"))
    checks["independent_log_values_match"] = (rows["etherscan_logs_crosscheck_2024"]["logs"]["decoded"] ==
                                               rows["blast_logs_one_block"]["logs"]["decoded"])
    checks["event_signature"] = TOPIC == "0x804c9b842b2748a22bb64b345453a3de7ca54a6ca45ce00d415894979e22897a"
    normalized_checks = []
    ray = 10**27
    for block in (19000000,24000000):
        stamp = int(rows[f"blast_block_{block}"]["block"]["timestamp"],16)
        reserve = rows[f"blast_reserve_{block}"]["reserve"]
        elapsed = stamp-reserve["last_update_timestamp"]
        assert elapsed >= 0
        linear = ray + int(reserve["liquidityRate"])*elapsed//31536000
        normalized = (int(reserve["liquidityIndex"])*linear+ray//2)//ray
        actual = int(rows[f"blast_income_{block}"]["normalized_income_ray"])
        checks[f"normalized_income_exact_{block}"] = normalized == actual
        checks[f"apr_units_{block}"] = Decimal(reserve["liquidityRate"])/Decimal(ray) == Decimal(reserve["supply_apr_fraction"])
        normalized_checks.append({"block":block,"elapsed_since_last_update_seconds":elapsed,
                                   "exact_ray_match":normalized == actual})
    checks["metis_old_and_recent_rows"] = all(len(rows[name]["data"]["reserveParamsHistoryItems"]) == 3
        for name in ("metis_history_2024","metis_history_2026"))
    local = evidence["local_review"]
    checks["embedded_graph_unique_ids"] = local["notebook"]["graph_rows"] == local["notebook"]["graph_unique_ids"] == 683
    checks["no_detected_graph_key"] = not local["graph_gateway_key_present_in_env"] and local["graph_credential_pattern_scan"]["candidates"] == 0
    checks["key_absent_from_decoded_snapshot"] = local["configured_api_key_absent_from_decoded_snapshot"]
    files = [ROOT / p for p in ("docs/LENDING_DATA_ACCESS.md","docs/evidence/lending_access_probe.json",
             "scripts/phase0/probe_lending_access.py","scripts/phase0/check_lending_access.py",
             "PLAN.md","PROGRESS.md","DECISIONS.md","requirements-phase0.lock.txt")]
    files += list((ROOT/"llm_transcripts").glob("*.jsonl"))
    secrets = [v.encode() for k,v in env_values().items() if "KEY" in k and v]
    checks["configured_key_absent_from_outputs"] = all(not any(s in p.read_bytes() for s in secrets) for p in files)
    checks["probe_scripts_parse"] = all(ast.parse((ROOT/p).read_text(encoding="utf-8")) is not None
        for p in ("scripts/phase0/probe_lending_access.py","scripts/phase0/check_lending_access.py"))
    pins = dict(line.strip().split("==",1) for line in (ROOT/"requirements-phase0.lock.txt").read_text().splitlines() if "==" in line)
    checks["all_lock_versions_installed"] = all(metadata.version(name)==version for name,version in pins.items())
    checks["no_whitespace_errors_new_docs"] = all(not any(l.endswith(" ") or l.endswith("\t") for l in p.read_text(encoding="utf-8").splitlines()) for p in files[:8])
    output = {"checked_at_utc":datetime.now(timezone.utc).isoformat(),"checks":checks,
              "passed":sum(checks.values()),"total":len(checks),"normalized_income":normalized_checks,
              "network_requests":len(rows),"response_bytes_read":sum(r.get("bytes_read",0) for r in rows.values()),
              "lock_pins":len(pins),"evidence_sha256":hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
              "limits":"No notebook execution, full-period quality audit, strategy or backtest. 429 responses retained."}
    (ROOT/"docs/evidence/lending_access_checks.json").write_text(json.dumps(output,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(output,indent=2))
    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
