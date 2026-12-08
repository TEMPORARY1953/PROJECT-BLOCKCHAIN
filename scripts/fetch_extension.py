"""Use the original public data collectors in a separate raw directory."""

import argparse
import json

import fetch_data

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=["binance", "aave"])
    args = parser.parse_args()
    protocol = json.loads(
        (fetch_data.ROOT / "configs/extension_protocol.json").read_text()
    )
    fetch_data.RAW = fetch_data.ROOT / "data/raw_extension"
    fetch = {"binance": fetch_data.binance_rest, "aave": fetch_data.aave}[args.source]
    fetch(protocol["post_hoc_end"], protocol["holdout_end"])
