"""Synthetic unit scenarios only, never research observations."""

import json
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from basis_project.engine import ResearchPerp, PerpState, run

CONFIG = json.loads(
    (Path(__file__).resolve().parents[1] / "configs/protocol.json").read_text()
)


def frame(n=72, rate=0.0):
    idx = pd.date_range("2024-01-01", periods=n, freq="h", tz="UTC")
    return pd.DataFrame(
        {
            "spot": 100.0,
            "perp": 100.0,
            "mark": 100.0,
            "mark_high": 100.0,
            "mark_low": 100.0,
            "funding": rate,
            "funding_cash_per_btc": 100 * rate,
            "lend_return": 0.0,
            "lend_apr": 0.03,
            "carry_7": 0.3,
            "carry_30": 0.3,
            "carry_90": 0.3,
            "vol_30": 0.4,
        },
        index=idx,
    )


def test_short_funding_sign_and_mark_payment():
    p = ResearchPerp(CONFIG)
    p.update_state(PerpState(mark_price=100, trade_price=101, high=100, low=100))
    p.action_deposit(1000)
    p.action_open_position(-2)
    before = p.balance
    p.update_state(
        PerpState(
            mark_price=100, trade_price=101, high=100, low=100, funding_cash_per_btc=0.1
        )
    )
    assert p.balance - before == pytest.approx(0.2)
    assert p.funding_total == pytest.approx(0.2)


def test_perp_trade_price_distinct_from_mark():
    p = ResearchPerp({**CONFIG, "perp_fee": 0, "slippage": 0})
    p.update_state(PerpState(mark_price=100, trade_price=102, high=100, low=100))
    p.action_deposit(1000)
    p.action_open_position(-2)
    assert p.internal_state.entry_price == 102
    assert p.pnl == 4


def test_flat_market_costs_reconcile():
    _, m = run(frame(), CONFIG, "original", leverage=2)
    assert m["net_pnl"] == pytest.approx(-m["execution_costs"])


def test_no_cost_delta_neutral_funding_identity():
    cfg = {**CONFIG, "spot_fee": 0, "perp_fee": 0, "slippage": 0}
    _, m = run(frame(rate=0.0001), cfg, "static", leverage=1)
    assert m["net_pnl"] == pytest.approx(m["funding"])


def test_lending_actual_index_compounding():
    df = frame()
    df.loc[df.index.hour == 0, "lend_return"] = 0.001
    c, m = run(df, CONFIG, "lending")
    expected = (CONFIG["capital"] - 10) * 1.001**2 - 10
    assert c.equity.iloc[-1] == pytest.approx(expected)


def test_intrabar_liquidation_even_when_close_recovers():
    df = frame()
    df.iloc[1, df.columns.get_loc("mark_high")] = 200
    _, m = run(df, CONFIG, "static", leverage=3)
    assert m["liquidations"] == 1
    assert m["net_pnl"] < 0


def test_initial_cost_in_drawdown():
    c, m = run(frame(), CONFIG, "original")
    assert m["max_drawdown"] <= m["total_return"] < 0


def test_future_price_change_does_not_change_prefix():
    a = frame(200)
    b = a.copy()
    b.iloc[150:, b.columns.get_loc("spot")] = 110
    x, _ = run(a, CONFIG, "carry")
    y, _ = run(b, CONFIG, "carry")
    pd.testing.assert_frame_equal(x.iloc[:150], y.iloc[:150])


def test_rebalance_preserves_coin_hedge():
    df = frame(200)
    growth = np.linspace(100, 145, 200)
    for col in ("spot", "mark", "perp", "mark_high", "mark_low"):
        df[col] = growth
    c, m = run(df, CONFIG, "original", leverage=3)
    assert m["liquidations"] == 0
    assert m["trade_actions"] > 2
    assert c.equity.min() > 99000
