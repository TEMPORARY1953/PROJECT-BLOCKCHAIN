"""Meaningful causal and account-conservation checks, synthetic fixtures only."""

import pytest
from basis_project.engine import run, daily_returns
import numpy as np
from test_finance import frame, CONFIG


def test_lending_gas_conservation_without_income():
    _, m = run(frame(), CONFIG, "lending")
    assert m["net_pnl"] == pytest.approx(-m["gas_costs"])
    assert m["execution_costs"] == 0


def test_carry_funding_and_cost_identity_on_flat_basis():
    _, m = run(frame(1000, rate=0.0001), CONFIG, "carry")
    assert m["net_pnl"] == pytest.approx(
        m["funding"] + m["lending_income"] - m["gas_costs"] - m["execution_costs"]
    )


def test_no_trade_during_missing_spot_quote():
    df = frame(200)
    df["tradable"] = True
    df.iloc[1, df.columns.get_loc("tradable")] = False
    for col in ("spot", "perp", "mark", "mark_high", "mark_low"):
        df.iloc[1, df.columns.get_loc(col)] = 140
    c, _ = run(df, CONFIG, "original", leverage=2)
    assert c.quantity.iloc[1] == c.quantity.iloc[0]


def test_negative_funding_is_paid_by_short():
    _, m = run(frame(rate=-0.0001), CONFIG, "static")
    assert m["funding"] < 0
    assert m["net_pnl"] == pytest.approx(m["funding"] - m["execution_costs"])


def test_terminal_cash_uses_futures_fill_not_mark():
    df = frame()
    df.loc[df.index[-1], "perp"] = 101
    _, a = run(frame(), CONFIG, "static")
    _, b = run(df, CONFIG, "static")
    q = CONFIG["capital"] * 2 / 3 * (1 - CONFIG["spot_fee"] - CONFIG["slippage"]) / 100
    assert b["net_pnl"] - a["net_pnl"] == pytest.approx(
        -q * (1 + CONFIG["perp_fee"] + CONFIG["slippage"])
    )


def test_native_daily_lending_no_midday_switches():
    df = frame(2000)
    c, m = run(df, CONFIG, "carry")
    changes = c.quantity.diff().fillna(0) != 0
    # Flat market means all quantity changes correspond to regime switches.
    assert (c.index[changes].hour == 0).all()


def test_full_year_has_365_daily_returns_and_entry_cost():
    df = frame(8761)
    c, m = run(df, CONFIG, "static")
    returns = daily_returns(c.equity, CONFIG["capital"])
    assert len(returns) == 365
    assert returns.iloc[0] < 0
    assert (1 + returns).prod() - 1 == pytest.approx(m["total_return"])


def test_opening_after_settlement_does_not_collect_that_payment():
    cfg = {**CONFIG, "spot_fee": 0.0, "perp_fee": 0.0, "slippage": 0.0}
    _, m = run(frame(72, rate=0.0001), cfg, "static", leverage=1)
    q = CONFIG["capital"] / 2 / 100
    assert m["funding"] == pytest.approx(q * 100 * 0.0001 * 71)


def test_undefined_lending_return_rejected():
    df = frame()
    df.iloc[10, df.columns.get_loc("lend_return")] = np.inf
    with pytest.raises(ValueError, match="Aave unavailable"):
        run(df, CONFIG, "lending")


def test_uninitialized_reserve_cannot_be_simulated():
    df = frame()
    df["lend_available"] = False
    with pytest.raises(ValueError, match="Aave unavailable"):
        run(df, CONFIG, "carry")
