"""Phased study: EDA -> calibration lock -> independent test -> descriptive stress."""

import argparse
import hashlib
import itertools
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from basis_project.data import build_dataset
from basis_project.engine import run, daily_returns

OUT = ROOT / "results"
FIG = OUT / "figures"
FIG.mkdir(parents=True, exist_ok=True)
CONFIG = json.loads((ROOT / "configs/protocol.json").read_text())
plt.rcParams.update(
    {
        "figure.dpi": 140,
        "font.size": 9,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.2,
    }
)


def load():
    return pd.read_parquet(ROOT / "data/processed/hourly.parquet")


def eda(df):
    # This function is structurally limited to exploration slice.
    x = df.loc[df.index < CONFIG["exploration_end"]]
    daily = x.funding.resample("D").sum() * 365
    stats = {
        "period": "2023-02 to 2023-12 only",
        "hours": len(x),
        "funding_apr_mean": float(daily.mean()),
        "negative_funding_day_share": float((daily < 0).mean()),
        "basis_mean_bps": float(x.basis.mean() * 1e4),
        "basis_1pct_bps": float(x.basis.quantile(0.01) * 1e4),
        "basis_99pct_bps": float(x.basis.quantile(0.99) * 1e4),
        "funding_daily_lag1_corr": float(daily.autocorr()),
        "lending_apr_mean": float(x.lend_apr.mean()),
        "volatility_min": float(x.vol_30.min()),
        "volatility_max": float(x.vol_30.max()),
    }
    (OUT / "eda.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    fig, ax = plt.subplots(3, 1, figsize=(9, 7), sharex=True)
    ax[0].plot(x.index, x.spot, color="#246a91")
    ax[0].set_ylabel("BTC / USDT")
    ax[1].plot(daily.index, daily * 100, label="Daily funding x 365", alpha=0.5)
    ax[1].plot(x.index, x.carry_30 * 100, label="Lagged 30d funding APR")
    ax[1].plot(x.index, x.lend_apr * 100, label="Aave USDT APR")
    ax[1].legend(fontsize=7)
    ax[1].set_ylabel("APR, %")
    ax[2].plot(x.index, x.basis * 1e4, lw=0.5)
    ax[2].set_ylabel("Trade basis, bps")
    fig.suptitle("Exploration only: 2023 | actual Binance and Aave observations")
    fig.tight_layout()
    fig.savefig(FIG / "exploration.png")
    plt.close(fig)
    print(stats, flush=True)


def calibrate(df):
    x = df.loc[
        (df.index >= CONFIG["exploration_end"])
        & (df.index <= CONFIG["calibration_end"])
    ]
    grid = []
    # Baseline leverage selection uses same objective, no test observations.
    for lev in CONFIG["candidate_leverage"]:
        _, m = run(x, CONFIG, "original", leverage=lev)
        m.update(kind="original", leverage=lev, lookback=30, hurdle=0)
        grid.append(m)
    for mode, lev, lookback, hurdle in itertools.product(
        ("carry", "vol"),
        CONFIG["candidate_leverage"],
        CONFIG["candidate_lookback_days"],
        CONFIG["candidate_hurdle_apr"],
    ):
        _, m = run(x, CONFIG, mode, leverage=lev, lookback=lookback, hurdle=hurdle)
        m.update(kind=mode, leverage=lev, lookback=lookback, hurdle=hurdle)
        grid.append(m)
        if len(grid) % 6 == 0:
            print(f"Calibration {len(grid)}/39", flush=True)
    table = pd.DataFrame(grid)
    table["objective"] = table.cagr - 2 * table.max_drawdown.abs()
    table.loc[table.liquidations > 0, "objective"] = -np.inf
    table.to_csv(OUT / "calibration.csv", index=False)
    best = {}
    for kind in ("original", "carry", "vol"):
        row = (
            table[table.kind == kind]
            .sort_values(["objective", "turnover"], ascending=[False, True])
            .iloc[0]
        )
        best[kind] = {
            "leverage": int(row.leverage),
            "lookback": int(row.lookback),
            "hurdle": float(row.hurdle),
            "objective": float(row.objective),
        }
    winner = (
        table[table.kind.isin(["carry", "vol"])]
        .sort_values(["objective", "turnover"], ascending=[False, True])
        .iloc[0]
    )
    frozen = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "protocol_sha256": hashlib.sha256(
            (ROOT / "configs/protocol.json").read_bytes()
        ).hexdigest(),
        "calibration_end": "2025-01-01T00:00:00Z",
        "selected": winner.kind,
        "best": best,
        "vol_regime_threshold": float(
            df.loc[df.index < CONFIG["exploration_end"], "vol_30"].median()
        ),
        "warning": "All policies, including losing variants, retained. No test tuning allowed.",
    }
    (ROOT / "configs/frozen.json").write_text(
        json.dumps(frozen, indent=2), encoding="utf-8"
    )
    print("Parameters frozen:", best, "winner", winner.kind, flush=True)


def test(df):
    started_at = datetime.now(timezone.utc).isoformat()
    frozen = json.loads((ROOT / "configs/frozen.json").read_text())
    assert (
        frozen["protocol_sha256"]
        == hashlib.sha256((ROOT / "configs/protocol.json").read_bytes()).hexdigest()
    )
    x = df.loc[(df.index >= CONFIG["calibration_end"]) & (df.index <= CONFIG["end"])]
    curves = {}
    summaries = []
    selected = frozen["best"][frozen["selected"]]
    specs = [
        ("original", frozen["best"]["original"]),
        ("matched_original", selected),
        ("static", selected),
        ("lending", {}),
        ("carry", frozen["best"]["carry"]),
        ("vol", frozen["best"]["vol"]),
    ]
    for name, p in specs:
        params = {k: p[k] for k in ("leverage", "lookback", "hurdle") if k in p}
        curve, m = run(
            x, CONFIG, "original" if name == "matched_original" else name, **params
        )
        curve.to_csv(OUT / f"test_{name}.csv")
        curves[name] = curve
        m["strategy"] = name
        summaries.append(m)
    # Paired moving-block bootstrap of daily excess returns, not selection evidence.
    winner = frozen["selected"]
    ret = pd.concat(
        {
            name: daily_returns(c.equity, CONFIG["capital"])
            for name, c in curves.items()
        },
        axis=1,
    ).dropna()
    for summary in summaries:
        excess = ret[summary["strategy"]] - ret.lending
        sd = excess.std(ddof=1)
        summary["excess_sharpe_vs_lending"] = (
            float(excess.mean() / sd * np.sqrt(365)) if sd > 1e-14 else 0.0
        )
    pd.DataFrame(summaries).set_index("strategy").to_csv(OUT / "test_metrics.csv")
    run_manifest = {
        "started_at": started_at,
        "frozen_at": frozen["created_at"],
        "frozen_sha256": hashlib.sha256(
            (ROOT / "configs/frozen.json").read_bytes()
        ).hexdigest(),
        "protocol_sha256": frozen["protocol_sha256"],
        "source_sha256": {
            p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (ROOT / "src/basis_project").glob("*.py")
        },
        "test_start": str(x.index.min()),
        "test_end": str(x.index.max()),
        "test_rows": len(x),
        "holdout_used_for_selection": False,
    }
    (OUT / "run_manifest.json").write_text(
        json.dumps(run_manifest, indent=2), encoding="utf-8"
    )
    rng = np.random.default_rng(20261208)
    delta = (ret[winner] - ret.matched_original).to_numpy()
    boots = []
    for _ in range(5000):
        starts = rng.integers(0, len(delta), size=int(np.ceil(len(delta) / 14)))
        sample = np.concatenate(
            [delta[(np.arange(14) + s) % len(delta)] for s in starts]
        )[: len(delta)]
        boots.append(sample.mean() * 365)
    ci = {
        "comparison": f"{winner} minus matched_original",
        "block_days": 14,
        "replicates": 5000,
        "seed": 20261208,
        "annual_mean_return_diff": float(delta.mean() * 365),
        "ci95": [float(v) for v in np.quantile(boots, [0.025, 0.975])],
        "interpretation": "Descriptive paired interval; one market/year, candidate multiplicity not adjusted.",
    }
    (OUT / "bootstrap.json").write_text(json.dumps(ci, indent=2), encoding="utf-8")
    # Post-test stress surface: never feeds frozen config.
    stress = []
    for multiplier, mm, gas in [
        (0, 0.01, 10),
        (1, 0.01, 10),
        (2, 0.01, 10),
        (3, 0.01, 10),
        (1, 0.005, 10),
        (1, 0.02, 10),
        (1, 0.01, 50),
    ]:
        c = dict(CONFIG)
        for key in ("spot_fee", "perp_fee", "slippage"):
            c[key] *= multiplier
        c["maintenance_margin"] = mm
        c["gas_per_transfer_usdt"] = gas
        for name in (winner, "original", "static"):
            p = selected if name != "original" else frozen["best"]["original"]
            _, m = run(
                x, c, name, **{k: p[k] for k in ("leverage", "lookback", "hurdle")}
            )
            m.update(
                strategy=name, cost_multiplier=multiplier, mmr=mm, gas_per_transfer=gas
            )
            stress.append(m)
    pd.DataFrame(stress).to_csv(OUT / "sensitivity.csv", index=False)
    # Classifiers are lagged and thresholds fitted using 2023 only.
    regime = []
    for name, curve in curves.items():
        rr = curve.equity.pct_change().fillna(
            curve.equity.iloc[0] / CONFIG["capital"] - 1
        )
        for vol in (False, True):
            for up in (False, True):
                mask = (x.vol_30 > frozen["vol_regime_threshold"]) == vol
                mask &= (x.trend_30 > 0) == up
                r = rr.loc[mask]
                regime.append(
                    {
                        "strategy": name,
                        "regime": ("high_vol" if vol else "low_vol")
                        + "_"
                        + ("up" if up else "down"),
                        "hours": len(r),
                        "annualized_mean_return": float(r.mean() * 8760),
                        "active_fraction": float(
                            (curve.loc[mask, "quantity"] > 0).mean()
                        ),
                    }
                )
    pd.DataFrame(regime).to_csv(OUT / "regimes.csv", index=False)
    fig, ax = plt.subplots(
        2, 1, figsize=(9, 6), sharex=True, gridspec_kw={"height_ratios": [2, 1]}
    )
    for name, c in curves.items():
        if name == "matched_original":
            continue
        ax[0].plot(
            c.index, (c.equity / CONFIG["capital"] - 1) * 100, label=name, lw=1.2
        )
        if name in (winner, "original", "lending"):
            peak = np.maximum.accumulate(np.r_[CONFIG["capital"], c.equity.to_numpy()])[
                1:
            ]
            ax[1].plot(c.index, (c.equity.to_numpy() / peak - 1) * 100, label=name)
    ax[0].set_ylabel("Net return, %")
    ax[0].legend(ncol=3, fontsize=8)
    ax[1].set_ylabel("Drawdown, %")
    fig.suptitle("Independent test 2025 | entry + exit costs included")
    fig.tight_layout()
    fig.savefig(FIG / "test_performance.png")
    plt.close(fig)
    fig, ax = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
    ax[0].plot(x.index, x.carry_30 * 100, label="Lagged 30d funding APR")
    ax[0].plot(x.index, x.lend_apr * 100, label="Lagged Aave APR")
    ax[0].legend()
    ax[0].set_ylabel("APR, %")
    for name in (winner, "original", "static"):
        ax[1].plot(curves[name].index, curves[name].leverage, label=name, lw=0.8)
    ax[1].set_ylabel("Hedge leverage")
    ax[1].legend()
    fig.tight_layout()
    fig.savefig(FIG / "risk_and_carry.png")
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 3))
    z = pd.DataFrame(stress)
    z = z[(z.mmr == 0.01) & (z.gas_per_transfer == 10)]
    for name, g in z.groupby("strategy"):
        ax.plot(g.cost_multiplier, g.cagr * 100, marker="o", label=name)
    ax.set(xlabel="Execution cost multiplier (descriptive stress)", ylabel="CAGR, %")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "cost_sensitivity.png")
    plt.close(fig)
    print(
        pd.DataFrame(summaries)[
            ["strategy", "total_return", "max_drawdown", "liquidations"]
        ].to_string(index=False),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "phase",
        choices=["build", "explore", "eda", "calibrate", "calibrate-2024", "test"],
    )
    args = parser.parse_args()
    if args.phase == "build":
        build_dataset()
    elif args.phase == "explore":
        eda(build_dataset(exploration=True))
    elif args.phase == "calibrate-2024":
        calibrate(build_dataset(through="2025-01-01"))
    else:
        {"eda": eda, "calibrate": calibrate, "test": test}[args.phase](load())
