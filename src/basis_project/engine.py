"""Thin adapters around fractal-defi entities and BaseStrategy replay.

All fills, spot holdings, perp realized PnL, funding and lending accrual use
upstream entities; adapters add separate fill/mark prices and intrabar risk.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from fractal.core.base import Action, ActionToTake, BaseStrategy, Observation
from fractal.core.base.strategy.strategy import NamedEntity
from fractal.core.entities.simple.spot import (
    SimpleSpotExchange,
    SimpleSpotExchangeGlobalState,
)
from fractal.core.entities.simple.perp import SimplePerpEntity, SimplePerpGlobalState
from fractal.core.entities.simple.lending import (
    SimpleLendingEntity,
    SimpleLendingGlobalState,
)
from fractal.strategies.basis_trading_strategy import (
    BasisTradingStrategy,
    BasisTradingStrategyHyperparams,
)


@dataclass
class SpotState(SimpleSpotExchangeGlobalState):
    # Upstream basis strategy accesses .price, simple exchange accesses .close.
    @property
    def price(self):
        return self.close


@dataclass
class PerpState(SimplePerpGlobalState):
    trade_price: float = 0
    high: float = 0
    low: float = 0
    funding_cash_per_btc: float = 0


class ResearchPerp(SimplePerpEntity):
    def __init__(self, config):
        self.config = config
        self.funding_total = 0.0
        self.liquidations = 0
        self.liquidation_loss = 0.0
        self.liquidation_penalty = 0.0
        super().__init__(
            trading_fee=config["perp_fee"] + config["slippage"],
            max_leverage=config["initial_max_leverage"],
        )

    @property
    def maintenance_margin(self):
        return (
            abs(self.size)
            * self.global_state.mark_price
            * self.config["maintenance_margin"]
        )

    def action_open_position(self, amount_in_product):
        # Upstream accounting reused at actual futures trade price, then restore mark.
        state = self._global_state
        self._global_state = SimplePerpGlobalState(mark_price=state.trade_price)
        try:
            super().action_open_position(amount_in_product)
        finally:
            self._global_state = state

    def update_state(self, state):
        size = self.size
        # Conservatively inspect adverse hourly extreme before favorable settlement.
        if size:
            adverse = state.high if size < 0 else state.low
            pnl = size * (adverse - self.internal_state.entry_price)
            debit = min(0.0, -size * state.funding_cash_per_btc)
            eq = self.internal_state.collateral + pnl + debit
            if eq <= abs(size) * adverse * self.config["maintenance_margin"]:
                self.liquidations += 1
                self.liquidation_loss += max(
                    0,
                    self.internal_state.collateral
                    + size * (state.mark_price - self.internal_state.entry_price),
                )
                # Full margin wipe is conservative; penalty included in wipe, not double counted.
                self.liquidation_penalty += min(
                    max(0, eq), abs(size) * adverse * self.config["liquidation_fee"]
                )
                self._wipe()
        self.funding_total += -self.size * state.funding_cash_per_btc
        effective = state.funding_cash_per_btc / state.mark_price
        super().update_state(
            PerpState(
                mark_price=state.mark_price,
                funding_rate=effective,
                trade_price=state.trade_price,
                high=state.high,
                low=state.low,
                funding_cash_per_btc=state.funding_cash_per_btc,
            )
        )


class OriginalBasis(BasisTradingStrategy):
    def __init__(self, config, leverage=2, **kwargs):
        self.config = config
        self.target = leverage
        self.stopped = False
        self.row = None
        super().__init__(
            params=BasisTradingStrategyHyperparams(
                MIN_LEVERAGE=leverage / 2,
                TARGET_LEVERAGE=leverage,
                MAX_LEVERAGE=2 * leverage,
                INITIAL_BALANCE=config["capital"],
            ),
            **kwargs,
        )

    def set_up(self):
        self.register_entity(
            NamedEntity(
                "SPOT",
                SimpleSpotExchange(
                    trading_fee=self.config["spot_fee"] + self.config["slippage"]
                ),
            )
        )
        self.register_entity(NamedEntity("HEDGE", ResearchPerp(self.config)))
        super().set_up()

    def predict(self):
        if self.stopped:
            return []
        if self.row is not None and not self.row.get("tradable", True):
            return []
        if self.get_entity("HEDGE").liquidations:
            self.stopped = True
            return [
                ActionToTake(
                    "SPOT",
                    Action(
                        "sell",
                        {
                            "amount_in_product": self.get_entity(
                                "SPOT"
                            ).internal_state.amount
                        },
                    ),
                )
            ]
        return super().predict()


class StaticBasis(OriginalBasis):
    def predict(self):
        if not self._deposited or self.get_entity("HEDGE").liquidations:
            return super().predict()
        return []


class AdaptiveBasis(OriginalBasis):
    """H1 carry-vs-lending gate; H2 lagged volatility target and no-trade band."""

    def __init__(
        self, config, leverage=2, lookback=30, hurdle=0, mode="carry", **kwargs
    ):
        self.lookback, self.hurdle, self.mode = lookback, hurdle, mode
        self.row = None
        self.t = 0
        self.last_switch = -(10**9)
        self.active = False
        self.gas = 0.0
        self.switches = 0
        super().__init__(config, leverage, **kwargs)

    def set_up(self):
        super().set_up()
        self.register_entity(NamedEntity("LEND", SimpleLendingEntity()))

    def _act(self, name, action, **kw):
        return ActionToTake(name, Action(action, kw))

    def _open(self):
        lend = self.get_entity("LEND")
        spot = self.get_entity("SPOT")
        wealth = lend.balance + spot.internal_state.cash
        gas = self.config["gas_per_transfer_usdt"]
        self.gas += gas
        self.active = True
        self.switches += 1
        self.last_switch = self.t
        self._params.INITIAL_BALANCE = wealth - gas
        self._deposited = True
        return [
            self._act(
                "LEND", "withdraw", amount_in_notional=lend.internal_state.collateral
            ),
            self._act("SPOT", "withdraw", amount_in_notional=spot.internal_state.cash),
        ] + self._deposit_into_strategy()

    def _close(self):
        spot = self.get_entity("SPOT")
        self.active = False
        self.switches += 1
        self.last_switch = self.t
        self.gas += self.config["gas_per_transfer_usdt"]

        def all_cash(strategy):
            return strategy.get_entity("SPOT").internal_state.cash

        def all_margin(strategy):
            return strategy.get_entity("HEDGE").balance

        def cash_less_gas(strategy):
            return (
                strategy.get_entity("SPOT").internal_state.cash
                - self.config["gas_per_transfer_usdt"]
            )

        return [
            self._act("HEDGE", "close_position"),
            self._act("SPOT", "sell", amount_in_product=spot.internal_state.amount),
            self._act("SPOT", "deposit", amount_in_notional=all_margin),
            self._act("HEDGE", "withdraw", amount_in_notional=all_margin),
            self._act("LEND", "deposit", amount_in_notional=cash_less_gas),
            self._act("SPOT", "withdraw", amount_in_notional=all_cash),
        ]

    def _abort_to_cash(self):
        # An intraday deposit cannot earn the next full daily index increment.
        self.stopped = True
        self.active = False
        return [
            self._act(
                "SPOT", "sell",
                amount_in_product=self.get_entity("SPOT").internal_state.amount,
            )
        ]

    def predict(self):
        self.t += 1
        if self.t == 1:
            self.gas += self.config["gas_per_transfer_usdt"]
            return [
                self._act(
                    "LEND",
                    "deposit",
                    amount_in_notional=self.config["capital"]
                    - self.config["gas_per_transfer_usdt"],
                )
            ]
        if self.stopped:
            return []
        if not self.row.get("tradable", True):
            return []
        if self.get_entity("HEDGE").liquidations:
            return self._abort_to_cash()
        row = self.row
        lev = self.target
        if self.mode == "vol":
            # Fixed 40% annual BTC volatility risk scale, bound to [1,target].
            lev = max(1.0, min(self.target, self.target * 0.4 / max(row.vol_30, 0.1)))
        self._params.TARGET_LEVERAGE = lev
        self._params.MIN_LEVERAGE = lev / 2
        self._params.MAX_LEVERAGE = 2 * lev
        # Round trip fees + gas amortized over minimum holding horizon.
        cost = (
            2
            * (
                self.config["spot_fee"]
                + self.config["perp_fee"]
                + 2 * self.config["slippage"]
            )
            * lev
            / (1 + lev)
        )
        cost += 2 * self.config["gas_per_transfer_usdt"] / self.config["capital"]
        threshold = (
            row.lend_apr
            + cost * 365 / self.config.get("amortization_days", self.config["min_holding_days"])
            + self.hurdle
        )
        signal = row[f"carry_{self.lookback}"] * lev / (1 + lev)
        can_switch = (
            self.t - self.last_switch >= self.config["min_holding_days"] * 24
            and self.stamp.hour == 0
        )
        if not self.active and can_switch and signal > threshold:
            return self._open()
        # Hysteresis: don't charge entry hurdle again to an already open trade.
        if self.active and can_switch and signal < row.lend_apr:
            return self._close()
        if self.active:
            return super().predict()
        return []


class LendingOnly(BaseStrategy):
    def __init__(self, config):
        self.config = config
        self.started = False
        self.gas = config["gas_per_transfer_usdt"]
        super().__init__()

    def set_up(self):
        self.register_entity(NamedEntity("LEND", SimpleLendingEntity()))

    def predict(self):
        if not self.started:
            self.started = True
            return [
                ActionToTake(
                    "LEND",
                    Action(
                        "deposit",
                        {"amount_in_notional": self.config["capital"] - self.gas},
                    ),
                )
            ]
        return []


def run(df, config, kind="original", leverage=2, lookback=30, hurdle=0, band=None, policy=None):
    has_lending = kind in ("carry", "vol", "lending", "forecast")
    if has_lending:
        if (
            not np.isfinite(df.lend_return.to_numpy()).all()
            or not df.get("lend_available", pd.Series(True, index=df.index)).all()
        ):
            raise ValueError(
                "Aave unavailable or undefined index return in selected simulation window"
            )
    if policy is None:
        cls = {
            "original": OriginalBasis,
            "static": StaticBasis,
            "carry": AdaptiveBasis,
            "vol": AdaptiveBasis,
            "lending": LendingOnly,
        }[kind]
        kwargs = {"leverage": leverage} if kind != "lending" else {}
        if kind in ("carry", "vol"):
            kwargs.update(lookback=lookback, hurdle=hurdle, mode=kind)
        strategy = cls(config, **kwargs)
    else:
        strategy = policy
    if band is not None and kind in ("original", "static"):
        strategy._params.MIN_LEVERAGE = leverage / band
        strategy._params.MAX_LEVERAGE = leverage * band
    records = []
    lending_income = 0.0
    # Drive the actual upstream step; avoid retaining 26k deep-copy states per grid run.
    for stamp, row in df.iterrows():
        strategy.row = row
        strategy.stamp = stamp
        strategy.is_terminal = stamp == df.index[-1]
        states = {}
        if kind != "lending":
            states.update(
                SPOT=SpotState(close=row.spot),
                HEDGE=PerpState(
                    mark_price=row.mark,
                    trade_price=row.perp,
                    high=row.mark_high,
                    low=row.mark_low,
                    funding_cash_per_btc=row.funding_cash_per_btc,
                ),
            )
        if has_lending:
            lending_income += (
                strategy.get_entity("LEND").internal_state.collateral * row.lend_return
            )
            states["LEND"] = SimpleLendingGlobalState(
                collateral_price=1, debt_price=1, lending_rate=row.lend_return
            )
        strategy.step(Observation(timestamp=stamp, states=states))
        entities = strategy.get_all_available_entities()
        wealth = sum(x.balance for x in entities.values())
        hedge = entities.get("HEDGE")
        q = entities["SPOT"].internal_state.amount if "SPOT" in entities else 0
        records.append(
            {
                "timestamp": stamp,
                "equity": wealth,
                "quantity": q,
                "leverage": hedge.leverage if hedge and hedge.size else 0,
                "funding": hedge.funding_total if hedge else 0,
                "liquidations": hedge.liquidations if hedge else 0,
                "gas": getattr(strategy, "gas", 0),
                "lend_balance": entities["LEND"].balance if "LEND" in entities else 0,
                "lending_income": lending_income,
                "execution_costs": strategy.execution_ledger.total_fees_paid,
            }
        )
    # Terminal liquidation costs for comparable cash NAV across all strategies.
    spot = strategy.get_all_available_entities().get("SPOT")
    hedge = strategy.get_all_available_entities().get("HEDGE")
    terminal_cost = 0.0
    if spot:
        terminal_cost += (
            spot.internal_state.amount
            * spot.current_price
            * (config["spot_fee"] + config["slippage"])
        )
    if hedge:
        terminal_cost += (
            abs(hedge.size)
            * hedge.global_state.trade_price
            * (config["perp_fee"] + config["slippage"])
        )
    terminal_mark_to_fill = (
        hedge.size * (hedge.global_state.trade_price - hedge.global_state.mark_price)
        if hedge
        else 0.0
    )
    terminal_gas = (
        config["gas_per_transfer_usdt"]
        if "LEND" in strategy.get_all_available_entities()
        and strategy.get_entity("LEND").balance > 0
        else 0.0
    )
    records[-1]["equity"] += terminal_mark_to_fill - terminal_cost - terminal_gas
    records[-1]["gas"] += terminal_gas
    records[-1]["execution_costs"] += terminal_cost
    result = pd.DataFrame(records).set_index("timestamp")
    ledger = strategy.execution_ledger
    executions = list(ledger.records)
    # ledger is upstream source of filled turnover and combined trading costs.
    turnover = sum(x.traded_notional for x in executions)
    fees = sum(x.fee_paid for x in executions)
    if spot:
        turnover += spot.internal_state.amount * spot.current_price
    if hedge:
        turnover += abs(hedge.size) * hedge.global_state.trade_price
    summary = metrics(result, config["capital"])
    summary.update(
        turnover=turnover,
        execution_costs=fees + terminal_cost,
        gas_costs=records[-1]["gas"],
        funding=records[-1]["funding"],
        lending_income=lending_income,
        liquidations=records[-1]["liquidations"],
        liquidation_margin_loss=hedge.liquidation_loss if hedge else 0.0,
        trade_actions=len(executions),
        switches=getattr(strategy, "switches", 0),
        max_leverage=float(result.leverage.max()),
        active_fraction=float((result.quantity > 0).mean()),
    )
    if policy is not None:
        summary.update(
            rebalances=getattr(policy, "rebalances", 0),
            cap_breaches_pre_action=getattr(policy, "chance_breaches", 0),
            cap_actions=getattr(policy, "cap_actions", 0),
            horizon_entries=str(getattr(policy, "entries", {})),
        )
    return result, summary


def daily_returns(eq, capital):
    """UTC midnight-to-midnight returns, including opening cost in first day."""
    daily = eq.resample("D", closed="right", label="right").last().dropna()
    returns = daily.pct_change().iloc[1:]
    if len(returns):
        returns.iloc[0] = daily.iloc[1] / capital - 1
    else:
        returns = pd.Series([eq.iloc[-1] / capital - 1])
    return returns


def metrics(df, capital):
    # Include initial costs against pre-trade capital in all metrics.
    eq = df.equity
    elapsed = (df.index[-1] - df.index[0]).total_seconds() / 86400
    returns = daily_returns(eq, capital)
    cagr = (eq.iloc[-1] / capital) ** (365 / max(elapsed, 1)) - 1
    peak = np.maximum.accumulate(np.r_[capital, eq.to_numpy()])[1:]
    dd = eq.to_numpy() / peak - 1
    sd = returns.std(ddof=1) if len(returns) > 1 else 0.0
    return {
        "net_pnl": float(eq.iloc[-1] - capital),
        "total_return": float(eq.iloc[-1] / capital - 1),
        "cagr": float(cagr),
        "sharpe_zero_rf": float(returns.mean() / sd * np.sqrt(365)) if sd else 0.0,
        "max_drawdown": float(min(dd)),
        "daily_vol": float(sd * np.sqrt(365)),
        "daily_cvar_95": float(returns[returns <= returns.quantile(0.05)].mean()),
    }
