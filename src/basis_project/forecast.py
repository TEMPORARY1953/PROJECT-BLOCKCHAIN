"""Direct cumulative funding targets with a chronological training boundary."""

import numpy as np
import pandas as pd


def daily_features(hourly, protocol):
    day = hourly.resample("1D", closed="right", label="right")
    daily = day.agg(
        funding=("funding", "sum"),
        basis=("basis", "last"),
        spot=("spot", "last"),
        perp=("perp", "last"),
        vol=("vol_30", "last"),
        trend=("trend_30", "last"),
    )
    daily["basis_value"] = daily.perp - daily.spot
    funding = daily.funding
    prior = funding.shift(1)
    daily["sma"] = prior.rolling(7).mean()
    daily["ema"] = prior.ewm(
        span=protocol["ema_days"], min_periods=7, adjust=False
    ).mean()
    for lag in range(1, protocol["ar_lags_days"] + 1):
        daily[f"lag{lag}"] = funding.shift(lag)
    daily["basis_lag"] = daily.basis.shift(1)
    return daily


def forward_sum(series, days):
    """Target for decision at t: sum of complete UTC payouts (t, t+h]."""
    return series.rolling(days).sum().shift(-days)


def linear_prediction(features, response, train, penalty):
    x = features.loc[train].to_numpy(dtype=float)
    y = response.loc[train].to_numpy(dtype=float)
    good = np.isfinite(y) & np.isfinite(x).all(axis=1)
    x, y = x[good], y[good]
    mu, sigma = x.mean(axis=0), x.std(axis=0)
    sigma = np.where(sigma > 0, sigma, 1)
    x = (x - mu) / sigma
    if penalty:
        beta = np.linalg.solve(
            x.T @ x + penalty * np.eye(x.shape[1]), x.T @ (y - y.mean())
        )
    else:
        beta = np.linalg.lstsq(x, y - y.mean(), rcond=None)[0]
    return pd.Series(
        y.mean() + ((features.to_numpy() - mu) / sigma) @ beta, index=features.index
    )


def predictions(daily, protocol, days):
    target = forward_sum(daily.funding, days)
    cutoff = pd.Timestamp(protocol["training_end"], tz="UTC")
    train = (daily.index >= protocol["training_start"]) & (
        daily.index + pd.Timedelta(days=days) < cutoff
    )
    lags = [f"lag{lag}" for lag in range(1, protocol["ar_lags_days"] + 1)]
    return pd.DataFrame(
        {
            "actual": target,
            "sma": daily.sma * days,
            "ema": daily.ema * days,
            "ar": linear_prediction(daily[lags], target, train, 0),
            "ridge": linear_prediction(
                daily[lags + ["sma", "ema", "basis_lag", "vol", "trend"]],
                target,
                train,
                protocol["ridge_penalty"],
            ),
        }
    )


def forecast_scores(predicted, start, end, days):
    boundary = pd.Timestamp(end, tz="UTC")
    x = predicted.loc[
        (predicted.index >= start)
        & (predicted.index + pd.Timedelta(days=days) <= boundary)
    ].dropna()
    rows = []
    for name in ("sma", "ema", "ar", "ridge"):
        error = x[name] - x.actual
        rows.append(
            {
                "model": name,
                "horizon": days,
                "n": len(x),
                "rmse_bps": float(np.sqrt((error**2).mean()) * 1e4),
                "mae_bps": float(error.abs().mean() * 1e4),
                "bias_bps": float(error.mean() * 1e4),
                "sign_accuracy": float((np.sign(x[name]) == np.sign(x.actual)).mean()),
            }
        )
    return rows
