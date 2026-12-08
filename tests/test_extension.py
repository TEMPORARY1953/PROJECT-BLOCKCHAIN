"""V2 calculation and timing checks; all fixtures are synthetic."""

import numpy as np
import pandas as pd
import pytest
from test_finance import CONFIG, frame

from basis_project.engine import run
from basis_project.extension import (
    ForecastBasis,
    RiskAwareBasis,
    leverage_cap,
    tail_inputs,
)
from basis_project.forecast import daily_features, forward_sum, linear_prediction

RULES = {
    "low_multiple": 0.5,
    "high_multiple": 1.25,
    "fraction": 0.25,
    "probability": 0.01,
    "funding_buffer": 0.002,
    "target_fraction": 0.8,
}


def test_cap_places_quantile_at_maintenance_boundary():
    jump, maintenance, debit = 0.22, 0.01, 0.002
    cap = leverage_cap(jump, maintenance, debit)
    assert 1 / cap - jump - debit == pytest.approx((1 + jump) * maintenance)


def test_tail_has_no_information_from_current_hour():
    x = frame(100)
    p = {"tail_days": 1, "tail_history_days": 2, "tail_probability_grid": [0.01]}
    original = tail_inputs(x, p)[0.01]
    x.loc[x.index[90], "mark_high"] = 1000
    bumped = tail_inputs(x, p)[0.01]
    pd.testing.assert_series_equal(original.iloc[:91], bumped.iloc[:91])
    assert bumped.iloc[91] > original.iloc[91]


@pytest.mark.parametrize("partial", [False, True])
def test_resize_preserves_hedge_and_reconciles_cost(partial):
    x = frame(5)
    x["tradable"] = True
    x.loc[x.index[1:], ["spot", "perp", "mark", "mark_high", "mark_low"]] = 110
    policy = RiskAwareBasis(CONFIG, 3, RULES, True, partial, False)
    curve, metrics = run(x, CONFIG, "risk", policy=policy)
    assert policy.get_entity("HEDGE").size == pytest.approx(
        -policy.get_entity("SPOT").internal_state.amount
    )
    assert metrics["net_pnl"] == pytest.approx(-metrics["execution_costs"], abs=1e-8)
    assert policy.rebalances == 1
    expected = 3.75 + 0.25 * (3 - 3.75) if partial else 3
    assert curve.leverage.iloc[1] == pytest.approx(expected)


def test_buy_branch_and_basis_reconcile_at_terminal():
    x = frame(5)
    x["tradable"] = True
    x.loc[x.index[1] :, ["spot", "mark", "mark_high", "mark_low"]] = 74
    x.loc[x.index[1] :, "perp"] = 73.90
    policy = RiskAwareBasis(CONFIG, 3, RULES, False, False, False)
    curve, info = run(x, CONFIG, "risk", policy=policy)
    assert info["rebalances"] == 1
    assert curve.leverage.iloc[1] == pytest.approx(3)
    assert info["net_pnl"] == pytest.approx(
        -info["execution_costs"] + curve.quantity.iloc[0] * 0.10, abs=1e-8
    )


def test_forecast_does_not_open_at_terminal_or_credit_prior_lending():
    x = frame(49)
    x["tradable"] = True
    x["forecast_7"] = 0.05
    x["forecast_14"] = 0.05
    x.loc[x.index.hour == 0, "lend_return"] = 0.001
    x["forecast_14"] = np.where(x.index == x.index[-1], 0.05, 0)
    policy = ForecastBasis(CONFIG, 3, [14], 7)
    curve, info = run(x, CONFIG, "forecast", policy=policy)
    assert info["switches"] == 0
    assert curve.equity.iloc[-1] == pytest.approx((100000 - 10) * 1.001**2 - 10)


def test_forward_target_and_rolling_inputs_align_to_utc():
    x = frame(24 * 20, rate=0.00001)
    x["trend_30"], x["basis"] = 0, 0
    daily = daily_features(x, {"ema_days": 7, "ar_lags_days": 3})
    target = forward_sum(daily.funding, 7)
    assert target.iloc[2] == pytest.approx(7 * 24e-5)
    cutoff = daily.index[10]
    x.loc[x.index >= cutoff, "funding"] = 0.5
    changed = daily_features(x, {"ema_days": 7, "ar_lags_days": 3})
    pd.testing.assert_series_equal(daily.sma.loc[:cutoff], changed.sma.loc[:cutoff])


def test_fit_does_not_use_holdout_outcomes():
    series = pd.Series(np.arange(20, dtype=float))
    features = series.to_frame("f")
    train = series < 10
    prediction = linear_prediction(features, series * 3, train, 0)
    changed = linear_prediction(features, (series * 3).where(train, -10000), train, 0)
    pd.testing.assert_series_equal(changed, prediction)


def test_liquidated_carry_does_not_receive_aave_income_after_intraday_exit():
    x = frame(73)
    x["tradable"] = True
    x.loc[x.index.hour == 0, "lend_return"] = 0.001
    x.loc[x.index[25], "mark_high"] = 220
    path, info = run(x, CONFIG, "carry", leverage=3, lookback=7)
    assert info["liquidations"] == 1
    assert path.lend_balance.iloc[24:].eq(0).all()
    assert path.equity.iloc[25:].nunique() == 1
