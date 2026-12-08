"""V2 protocol: pre-2025 selection, post-hoc 2025 audit, 2026 holdout."""

import argparse
import hashlib
import itertools
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from basis_project.engine import daily_returns, run
from basis_project.extension import ForecastBasis, RiskAwareBasis, tail_inputs
from basis_project.forecast import (
    daily_features,
    forecast_scores,
    linear_prediction,
    predictions,
)

OUT = ROOT / "results/extension"
FIG = OUT / "figures"
DATA = ROOT / "results/data"
PROTOCOL = ROOT / "configs/extension_protocol.json"
LOCK = ROOT / "configs/extension_frozen.json"
P = json.loads(PROTOCOL.read_text())
C = json.loads((ROOT / "configs/protocol.json").read_text())
V1 = json.loads((ROOT / "configs/frozen.json").read_text())["best"]
FIG.mkdir(parents=True, exist_ok=True)
plt.rcParams.update(
    {
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.2,
    }
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, data):
    path.write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def read_hourly(path):
    return pd.read_csv(path, index_col=0, parse_dates=True)


def window(df, begin, end):
    return df.loc[pd.Timestamp(begin, tz="UTC") : pd.Timestamp(end, tz="UTC")]


def prepare_features(df, end):
    x = df.copy()
    for probability, series in tail_inputs(x, P).items():
        x[f"tail_{probability}"] = series
    daily = daily_features(x, P)
    forecast = {days: predictions(daily, P, days) for days in P["forecast_days"]}
    return x.loc[: pd.Timestamp(end, tz="UTC")], daily, forecast


def audit_gate(df):
    x = window(df, P["calibration_end"], P["post_hoc_end"])
    days = x.loc[x.index.hour == 0].copy()
    days = days.iloc[1:]  # first decision unconditionally initializes lending
    rows = []
    for mode in ("carry", "vol"):
        config = V1[mode]
        lev = config["leverage"]
        if mode == "vol":
            lev = (lev * 0.4 / days.vol_30.clip(lower=0.1)).clip(1, lev)
        weight = lev / (1 + lev)
        funding = days[f"carry_{config['lookback']}"]
        fees = 2 * weight * (C["spot_fee"] + C["perp_fee"] + 2 * C["slippage"])
        gas = 2 * C["gas_per_transfer_usdt"] / C["capital"]
        edge = weight * funding - days.lend_apr - config["hurdle"]
        for horizon, multiplier in itertools.product(
            (7, 14, 21, 30, 60), (0, 0.5, 1, 2)
        ):
            threshold = (fees * multiplier + gas) * 365 / horizon
            margin = edge - threshold
            rows.append(
                {
                    "mode": mode,
                    "amortization_days": horizon,
                    "trading_cost_multiplier": multiplier,
                    "decision_days": len(days),
                    "days_edge_positive": int((edge > 0).sum()),
                    "signal_passes": int((margin > 0).sum()),
                    "maximum_gap_pp": float(margin.max() * 100),
                    "best_date": str(margin.idxmax()),
                }
            )
        if mode == "carry":
            days["expected_funding_apr"] = funding
            days["portfolio_carry_apr"] = weight * funding
            days["threshold_apr"] = (
                days.lend_apr + (fees + gas) * 365 / 14 + config["hurdle"]
            )
            days["trade_cost_apr"] = fees * 365 / 14
            days["gas_apr"] = gas * 365 / 14
            days["break_even_horizon"] = (fees + gas) * 365 / edge.where(edge > 0)
    table = pd.DataFrame(rows)
    table.to_csv(OUT / "gate_2025_grid.csv", index=False)
    days[
        [
            "expected_funding_apr",
            "portfolio_carry_apr",
            "lend_apr",
            "threshold_apr",
            "trade_cost_apr",
            "gas_apr",
            "break_even_horizon",
        ]
    ].to_csv(OUT / "gate_2025_daily.csv")
    lending = pd.read_csv(ROOT / "results/test_lending.csv")
    checks = {}
    for name in ("carry", "vol"):
        legacy = pd.read_csv(ROOT / f"results/test_{name}.csv")
        for col in (
            "timestamp",
            "equity",
            "lend_balance",
            "lending_income",
            "gas",
            "quantity",
            "funding",
            "execution_costs",
        ):
            assert np.array_equal(legacy[col].to_numpy(), lending[col].to_numpy()), (
                name,
                col,
            )
        replay, info = run(
            x, C, name, **{k: V1[name][k] for k in ("leverage", "lookback", "hurdle")}
        )
        assert info["switches"] == 0
        difference = np.max(
            np.abs(replay.equity.to_numpy() - lending.equity.to_numpy())
        )
        assert difference < 1e-7
        checks[name] = {
            "max_archived_equity_difference_usdt": 0,
            "max_replay_difference_usdt": float(difference),
        }
    for horizon, multiplier in ((14, 1), (14, 0), (30, 1), (60, 1)):
        cfg = scaled_cost(multiplier)
        cfg["min_holding_days"] = horizon
        _, summary = run(x, cfg, "carry", leverage=3, lookback=7)
        checks[f"carry_{horizon}d_{multiplier}x"] = summary
    _, isolated = run(
        x, {**C, "amortization_days": 30}, "carry", leverage=3, lookback=7
    )
    checks["carry_30d_amortization_14d_minimum"] = isolated
    checks["min_profitable_horizon_in_days"] = float(days.break_even_horizon.min())
    checks["max_expected_funding_apr"] = float(days.expected_funding_apr.max())
    write_json(OUT / "gate_2025_replay.json", checks)
    fig, axes = plt.subplots(2, 1, figsize=(9, 6), layout="constrained")
    for col, label in [
        ("portfolio_carry_apr", "Expected portfolio funding"),
        ("threshold_apr", "Entry threshold"),
        ("lend_apr", "Aave supply APR"),
    ]:
        axes[0].plot(days.index, days[col] * 100, label=label)
    axes[0].set(
        ylabel="Annualized rate, %",
        title="2025 post-hoc | H1 at eligible daily decisions",
    )
    axes[0].legend(loc="upper right", fontsize=8)
    pivot = table.loc[table["mode"] == "carry"].pivot(
        index="amortization_days",
        columns="trading_cost_multiplier",
        values="signal_passes",
    )
    axes[1].imshow(pivot, aspect="auto", cmap="Blues", vmin=0)
    for i, j in itertools.product(range(len(pivot.index)), range(len(pivot.columns))):
        axes[1].text(
            j,
            i,
            str(pivot.iloc[i, j]),
            ha="center",
            va="center",
            color="white" if pivot.iloc[i, j] > 80 else "#162a35",
        )
    axes[1].set(
        xticks=range(len(pivot.columns)),
        xticklabels=pivot.columns,
        xlabel="Trading cost multiplier (gas fixed)",
        yticks=range(len(pivot.index)),
        yticklabels=pivot.index,
        ylabel="Amortization days",
        title="Days with positive entry surplus",
    )
    fig.savefig(FIG / "gate_2025.png", dpi=170)
    plt.close(fig)


def eda(x, daily, forecasts):
    exploration = x.loc[x.index < P["training_end"]]
    d = daily.loc[daily.index < P["training_end"]]
    stats = {
        "hours": len(exploration),
        "days": len(d),
        "funding_daily_lag1": float(d.funding.autocorr()),
        "funding_daily_lag7": float(d.funding.autocorr(7)),
        "trade_basis_hourly_lag1": float(exploration.basis.autocorr()),
        "trade_basis_hourly_lag24": float(exploration.basis.autocorr(24)),
        "funding_daily_basis_lag_corr": float(d.funding.corr(d.basis_lag)),
        "basis_bps_quantiles": {
            str(k): float(v * 1e4)
            for k, v in exploration.basis.quantile([0.01, 0.5, 0.99]).items()
        },
    }
    basis_tests = []
    for h in (1, 7, 14, 30):
        target = (daily.basis_value - daily.basis_value.shift(-h)) / daily.spot
        cutoff = pd.Timestamp(P["training_end"], tz="UTC")
        fit = daily.index + pd.Timedelta(days=h) < cutoff
        predicted = linear_prediction(daily[["basis_lag"]], target, fit, 0)
        begin = pd.Timestamp(P["calibration_start"], tz="UTC")
        end = pd.Timestamp(P["calibration_end"], tz="UTC") - pd.Timedelta(days=h)
        valid = target.loc[begin:end].index
        basis_tests.append(
            {
                "days": h,
                "actual_mean_bps": float(target.loc[valid].mean() * 1e4),
                "lagged_basis_corr": float(
                    target.loc[valid].corr(daily.basis_lag.loc[valid])
                ),
                "zero_rmse_bps": float(np.sqrt((target.loc[valid] ** 2).mean()) * 1e4),
                "ols_rmse_bps": float(
                    np.sqrt(((predicted - target).loc[valid] ** 2).mean()) * 1e4
                ),
                "basis_only_over_roundtrip_cost_share": float(
                    (
                        predicted.loc[valid]
                        > 2 * (C["spot_fee"] + C["perp_fee"] + 2 * C["slippage"])
                    ).mean()
                ),
            }
        )
    pd.DataFrame(basis_tests).to_csv(OUT / "basis_eda.csv", index=False)
    write_json(OUT / "eda.json", stats)
    fig, axes = plt.subplots(2, 2, figsize=(9, 5), layout="constrained")
    axes[0, 0].plot(d.index, d.funding * 1e4, lw=0.8)
    axes[0, 0].set(title="2023 daily realized funding", ylabel="bps")
    basis = exploration.basis.dropna() * 1e4
    axes[0, 1].hist(
        basis[basis.between(basis.quantile(0.005), basis.quantile(0.995))], bins=45
    )
    axes[0, 1].set(title="2023 hourly trade basis, central 99%", xlabel="bps")
    axes[1, 0].scatter(d.basis_lag * 1e4, d.funding * 1e4, s=6, alpha=0.5)
    axes[1, 0].set(xlabel="Lagged trade basis, bps", ylabel="Daily funding, bps")
    cal = forecasts[7].loc["2024"].dropna()
    axes[1, 1].plot(cal.index, cal.actual * 1e4, lw=0.8, label="Actual")
    axes[1, 1].plot(cal.index, cal.sma * 1e4, lw=0.8, label="SMA")
    axes[1, 1].set(title="2024 cumulative 7-day funding", ylabel="bps")
    axes[1, 1].legend(fontsize=8)
    for ax in (axes[0, 0], axes[1, 1]):
        locator = mdates.AutoDateLocator(minticks=3, maxticks=5)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    fig.savefig(FIG / "eda.png", dpi=170)
    plt.close(fig)


def rules(high, fraction, probability):
    return {
        "low_multiple": P["asymmetric_low_multiple"],
        "high_multiple": high,
        "fraction": fraction,
        "probability": probability,
        "funding_buffer": P["tail_funding_buffer"],
        "target_fraction": P["cap_target_fraction"],
    }


def run_risk(x, specification, components=(1, 1, 1), costs=C):
    policy = RiskAwareBasis(costs, P["leverage"], specification, *components)
    return run(x, costs, "risk", policy=policy)


def run_forecast(x, adaptive, costs=C):
    horizons = (
        P["adaptive_amortization_days"] if adaptive else [P["fixed_amortization_days"]]
    )
    policy = ForecastBasis(costs, P["leverage"], horizons, P["minimum_holding_days"])
    return run(x, costs, "forecast", policy=policy)


def attach_forecasts(x, forecasts, selection):
    return x.assign(
        **{
            f"forecast_{h}": forecasts[h][selection[str(h)]].reindex(
                x.index, method="ffill"
            )
            for h in forecasts
        }
    )


def calibrate(old):
    end = P["calibration_end"]
    x, daily, forecasts = prepare_features(window(old, P["training_start"], end), end)
    audit_gate(old)
    eda(x, daily, forecasts)
    x = window(x, P["calibration_start"], end)
    scores = pd.DataFrame(
        [
            row
            for h, pred in forecasts.items()
            for row in forecast_scores(pred, P["calibration_start"], end, h)
        ]
    )
    scores.to_csv(OUT / "forecast_calibration.csv", index=False)
    selection = scores.sort_values(["rmse_bps", "model"]).drop_duplicates("horizon")
    models = {str(r.horizon): r.model for r in selection.itertuples()}
    grid = []
    for high, fraction, probability in itertools.product(
        P["asymmetric_high_grid"],
        P["partial_fraction_grid"],
        P["tail_probability_grid"],
    ):
        spec = rules(high, fraction, probability)
        _, m = run_risk(x, spec)
        grid.append({**spec, **m, "objective": m["cagr"] - 2 * abs(m["max_drawdown"])})
        print("Calibrated risk", high, fraction, probability, flush=True)
    table = pd.DataFrame(grid)
    table.to_csv(OUT / "risk_calibration.csv", index=False)
    best = (
        table.loc[table.liquidations == 0]
        .sort_values(["objective", "turnover"], ascending=[False, True])
        .iloc[0]
    )
    specific = rules(best.high_multiple, best.fraction, best.probability)
    fx = attach_forecasts(x, forecasts, models)
    calibration = []
    for adaptive in (False, True):
        _, m = run_forecast(fx, adaptive)
        calibration.append({"adaptive": adaptive, **m})
    pd.DataFrame(calibration).to_csv(
        OUT / "forecast_economic_calibration.csv", index=False
    )
    frozen = {
        "created_utc": datetime.now(UTC).isoformat(),
        "protocol_sha256": digest(PROTOCOL),
        "v1_data_sha256": digest(DATA / "hourly.csv.gz"),
        "model_fit_end_exclusive": P["training_end"],
        "calibration_end": end,
        "risk_rules": specific,
        "forecast_model_by_horizon": models,
        "regime_daily_vol_median": float(x.vol_30.median()),
    }
    if LOCK.exists():
        existing = json.loads(LOCK.read_text())
        frozen["created_utc"] = existing["created_utc"]
        if existing != frozen:
            raise ValueError("Recalibration differs from the pre-holdout lock")
    else:
        write_json(LOCK, frozen)
    print("Selected", specific, models, flush=True)


def scaled_cost(multiplier):
    return {**C, **{k: C[k] * multiplier for k in ("slippage", "spot_fee", "perp_fee")}}


def bootstrap(a, b, block):
    diff = a.to_numpy() - b.to_numpy()
    n = len(diff)
    rng = np.random.default_rng(P["bootstrap_seed"])
    starts = rng.integers(0, n, (P["bootstrap_draws"], (n + block - 1) // block))
    indices = ((starts[:, :, None] + np.arange(block)) % n).reshape(len(starts), -1)[
        :, :n
    ]
    estimates = diff[indices].mean(axis=1) * 365 * 100
    lo, hi = np.quantile(estimates, [0.0125, 0.9875])
    return {
        "days": n,
        "block": block,
        "annualized_diff_pp": float(diff.mean() * 365 * 100),
        "ci_low_pp": float(lo),
        "ci_high_pp": float(hi),
    }


def holdout(old):
    locked = json.loads(LOCK.read_text())
    assert locked["protocol_sha256"] == digest(PROTOCOL)
    assert locked["v1_data_sha256"] == digest(DATA / "hourly.csv.gz")
    manifest = json.loads((DATA / "extension_manifest.json").read_text())
    assert manifest["market_sha256"] == digest(DATA / "extension_hourly.csv.gz")
    assert manifest["aave_sha256"] == digest(DATA / "extension_aave_daily.csv")
    new = read_hourly(DATA / "extension_hourly.csv.gz")
    combined = pd.concat([old, new])
    assert combined.index.is_unique and combined.index.is_monotonic_increasing
    end = new.index[-1].strftime("%Y-%m-%d")
    x, _, forecasts = prepare_features(combined, end)
    x = attach_forecasts(
        window(x, P["holdout_start"], end),
        forecasts,
        locked["forecast_model_by_horizon"],
    )
    scores = [
        row
        for h, pred in forecasts.items()
        for row in forecast_scores(pred, P["holdout_start"], end, h)
    ]
    pd.DataFrame(scores).to_csv(OUT / "forecast_holdout.csv", index=False)
    tail_hours = P["tail_days"] * 24
    adverse = x.mark_high.rolling(tail_hours).max().shift(-tail_hours) / x.mark - 1
    tail_results = []
    for probability in P["tail_probability_grid"]:
        samples = pd.concat([adverse, x[f"tail_{probability}"]], axis=1).dropna()
        samples.columns = ["realized", "quantile"]
        for spacing in (1, tail_hours):
            part = samples.iloc[::spacing]
            tail_results.append(
                {
                    "nominal_probability": probability,
                    "spacing_hours": spacing,
                    "windows": len(part),
                    "exceedances": int((part.realized > part["quantile"]).sum()),
                }
            )
    pd.DataFrame(tail_results).to_csv(OUT / "tail_coverage.csv", index=False)
    curves, summaries = {}, []

    def save(name, result):
        curve, m = result
        curves[name] = curve
        summaries.append({"policy": name, **m})
        print("Holdout", name, round(m["total_return"] * 100, 4), flush=True)

    for name in ("original", "static", "lending", "carry", "vol"):
        key = name if name in V1 else "original"
        save(
            name,
            run(
                x,
                C,
                name,
                **{k: V1[key][k] for k in ("leverage", "lookback", "hurdle")},
            ),
        )
    for bits in itertools.product((0, 1), repeat=3):
        name = "risk_" + "".join(map(str, bits))
        save(name, run_risk(x, locked["risk_rules"], bits))
    save("forecast_fixed", run_forecast(x, False))
    save("forecast_adaptive", run_forecast(x, True))
    sma = attach_forecasts(x, forecasts, {str(h): "sma" for h in forecasts})
    save("forecast_sma_fixed", run_forecast(sma, False))
    m = pd.DataFrame(summaries)
    m.to_csv(OUT / "holdout_metrics.csv", index=False)
    equity = pd.DataFrame({name: curve.equity for name, curve in curves.items()})
    equity.to_csv(
        OUT / "holdout_equity.csv.gz", compression={"method": "gzip", "mtime": 0}
    )
    curves["risk_111"][["leverage", "quantity", "funding", "execution_costs"]].to_csv(
        OUT / "risk_path.csv.gz", compression={"method": "gzip", "mtime": 0}
    )
    episodes = []
    for name in ("forecast_sma_fixed", "forecast_fixed", "forecast_adaptive"):
        path = curves[name]
        active = path.quantity.gt(0)
        starts = path.index[active & ~active.shift(fill_value=False)]
        closes = path.index[~active & active.shift(fill_value=False)]
        for i, entered in enumerate(starts):
            closed = closes[i] if i < len(closes) else path.index[-1]
            pre = entered - pd.Timedelta(hours=1)
            before, after = path.loc[pre], path.loc[closed]
            lend_reference = (
                equity.at[closed, "lending"] / equity.at[pre, "lending"] - 1
            )
            episodes.append(
                {
                    "policy": name,
                    "opened_utc": entered,
                    "closed_utc": closed,
                    "days": (closed - entered).total_seconds() / 86400,
                    "forecast_14_rate_bps": x.at[entered, "forecast_14"] * 1e4
                    if name != "forecast_sma_fixed"
                    else sma.at[entered, "forecast_14"] * 1e4,
                    "forecast_30_rate_bps": x.at[entered, "forecast_30"] * 1e4
                    if name != "forecast_sma_fixed"
                    else sma.at[entered, "forecast_30"] * 1e4,
                    "funding_usdt": after.funding - before.funding,
                    "execution_cost_usdt": after.execution_costs
                    - before.execution_costs,
                    "gas_usdt": after.gas - before.gas,
                    "delta_vs_lending_usdt": after.equity
                    - before.equity * (1 + lend_reference),
                }
            )
    pd.DataFrame(episodes).to_csv(OUT / "forecast_episodes.csv", index=False)
    m.assign(
        basis_and_rounding_residual=m.net_pnl
        - m.funding
        - m.lending_income
        + m.execution_costs
        + m.gas_costs
        + m.liquidation_margin_loss
    )[
        [
            "policy",
            "net_pnl",
            "funding",
            "lending_income",
            "execution_costs",
            "gas_costs",
            "liquidation_margin_loss",
            "basis_and_rounding_residual",
        ]
    ].to_csv(OUT / "pnl_attribution.csv", index=False)
    returns = pd.DataFrame(
        {name: daily_returns(series, C["capital"]) for name, series in equity.items()}
    )
    ci = [
        {"policy": a, "reference": b, **bootstrap(returns[a], returns[b], block)}
        for a, b in (
            ("risk_111", "original"),
            ("forecast_adaptive", "forecast_fixed"),
            ("risk_111", "lending"),
        )
        for block in P["bootstrap_blocks_days"]
    ]
    pd.DataFrame(ci).to_csv(OUT / "paired_bootstrap.csv", index=False)
    regimes = (
        pd.DataFrame(
            {
                "high_vol": x.vol_30 > locked["regime_daily_vol_median"],
                "uptrend": x.trend_30 > 0,
                "positive_carry": x.carry_7 * P["leverage"] / (1 + P["leverage"])
                > x.lend_apr,
            }
        )
        .resample("1D")
        .first()
        .shift(1)
        .reindex(returns.index)
    )
    rows = []
    for label in regimes:
        for level in (False, True):
            part = returns.loc[regimes[label] == level]
            for name in (
                "original",
                "static",
                "lending",
                "risk_111",
                "forecast_adaptive",
            ):
                rows.append(
                    {
                        "regime": label,
                        "level": level,
                        "policy": name,
                        "days": len(part),
                        "average_daily_bps": part[name].mean() * 1e4,
                        "worst_daily_bps": part[name].min() * 1e4,
                    }
                )
    pd.DataFrame(rows).to_csv(OUT / "regimes.csv", index=False)
    report_holdout(equity, curves, m)
    stress = []
    scenarios = [(f"cost_{v}x", scaled_cost(v)) for v in P["cost_multipliers"]]
    scenarios.extend(
        (f"maintenance_{t}", {**C, "maintenance_margin": t})
        for t in P["maintenance_stress"]
    )
    for label, config in scenarios:
        for name, result in [
            ("original", run(x, config, "original", leverage=P["leverage"])),
            ("risk_111", run_risk(x, locked["risk_rules"], costs=config)),
            ("forecast_adaptive", run_forecast(x, True, costs=config)),
        ]:
            stress.append({"scenario": label, "policy": name, **result[1]})
        print("Stress", label, flush=True)
    pd.DataFrame(stress).to_csv(OUT / "stress.csv", index=False)
    write_json(
        OUT / "holdout_receipt.json",
        {
            "start": x.index[0].isoformat(),
            "end": x.index[-1].isoformat(),
            "hourly_observations": len(x),
            "lock_sha256": digest(LOCK),
            "data_sha256": manifest["market_sha256"],
            "evaluated_utc": datetime.now(UTC).isoformat(),
        },
    )


def report_holdout(equity, curves, metrics):
    fig, axes = plt.subplots(2, 1, figsize=(9, 6), sharex=True, layout="constrained")
    for name in ("original", "static", "lending", "risk_111", "forecast_adaptive"):
        axes[0].plot(
            equity.index, (equity[name] / C["capital"] - 1) * 100, label=name, lw=1.1
        )
    for name in ("original", "static", "risk_111"):
        axes[1].plot(
            curves[name].index,
            curves[name].leverage.replace([np.inf], np.nan),
            label=name,
            lw=0.8,
        )
    axes[0].set(
        ylabel="Net return, %", title="2026 independent holdout | BTCUSDT and Aave USDT"
    )
    axes[1].set(ylabel="Hedge leverage", yscale="log")
    for ax in axes:
        ax.legend(ncol=3, fontsize=8)
    fig.savefig(FIG / "holdout.png", dpi=170)
    plt.close(fig)
    risk = metrics.loc[metrics.policy.str.startswith("risk_")]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.1), layout="constrained")
    labels = risk.policy.str.removeprefix("risk_")
    axes[0].bar(labels, risk.total_return * 100, color="#1e7272")
    axes[0].set(title="Net return", ylabel="%", xlabel="H4, H5, H6 enabled (1)")
    axes[1].bar(labels, risk.max_leverage, color="#4373a0")
    axes[1].set(
        title="Maximum closing leverage", ylabel="x", xlabel="H4, H5, H6 enabled (1)"
    )
    fig.savefig(FIG / "ablation.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["calibrate", "holdout"])
    args = parser.parse_args()
    old = read_hourly(DATA / "hourly.csv.gz")
    {"calibrate": calibrate, "holdout": holdout}[args.phase](old)
