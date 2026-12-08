"""Causal features and V2 strategies using fractal-defi entity accounting."""

import math

import numpy as np
from fractal.core.base import Action, ActionToTake

from .engine import AdaptiveBasis, OriginalBasis


def tail_inputs(df, protocol):
    hours = protocol["tail_days"] * 24
    # At t the last eligible sample covers (t-h, t]; feed policy with t-1.
    jump = df.mark_high.rolling(hours).max() / df.mark.shift(hours) - 1
    history = protocol["tail_history_days"] * 24
    return {
        probability: jump.rolling(history).quantile(1 - probability).shift(1)
        for probability in protocol["tail_probability_grid"]
    }


def leverage_cap(jump, maintenance, funding_buffer):
    # E_after/N = 1/L - jump - funding_buffer. MM/N = theta*(1+jump).
    return 1 / max(maintenance * (1 + jump) + jump + funding_buffer, 1e-8)


class RiskAwareBasis(OriginalBasis):
    """Rebalance with selected component switches and match BTC quantity exactly."""

    def __init__(
        self, config, leverage, rules, asym=False, partial=False, chance=False
    ):
        self.rules = rules
        self.asym, self.partial, self.chance = asym, partial, chance
        self.rebalances = 0
        self.chance_breaches = 0
        self.cap_actions = 0
        super().__init__(config, leverage)

    def predict(self):
        hedge = self.get_entity("HEDGE")
        if self.stopped or not self.row.tradable or hedge.liquidations:
            return super().predict()
        if self.is_terminal:
            return []
        cap = math.inf
        if self.chance:
            jump = self.row[f"tail_{self.rules['probability']}"]
            if not np.isfinite(jump):
                raise ValueError("Tail window missing at a strategy decision")
            cap = leverage_cap(
                jump, self.config["maintenance_margin"], self.rules["funding_buffer"]
            )
        target = min(self.target, self.rules["target_fraction"] * cap)
        lower = self.rules["low_multiple"] * target
        high_mult = self.rules["high_multiple"] if self.asym else 2
        upper = min(high_mult * target, cap)
        if not self._deposited:
            # Start with margin funding and apply the same fee-adjusted sizing as resets.
            self._deposited = True
            return self._resize(target, initial=self.config["capital"])
        current = hedge.leverage
        self.chance_breaches += int(current > cap)
        if lower <= current <= upper:
            return []
        reset = target
        if self.partial:
            edge = upper if current > upper else lower
            reset = edge + self.rules["fraction"] * (target - edge)
        self.cap_actions += int(current > cap)
        self.rebalances += 1
        return self._resize(reset)

    def _resize(self, leverage, initial=0.0):
        spot = self.get_entity("SPOT")
        hedge = self.get_entity("HEDGE")
        q = spot.internal_state.amount
        price, mark, fill = (
            spot.current_price,
            hedge.global_state.mark_price,
            hedge.global_state.trade_price,
        )
        spot_fee, perp_fee = spot.trading_fee, hedge.trading_fee
        wealth = initial + spot.balance + hedge.balance
        unit = price + mark / leverage
        gap = wealth - q * unit
        # With signed change dq the new marked wealth is W - k_side*abs(dq).
        if gap > 0:
            buy_cost = price * spot_fee / (1 - spot_fee) + fill * perp_fee + mark - fill
            change = gap / (unit + buy_cost)
            cash = change * price / (1 - spot_fee)
            actions = []
            if initial:
                # External deposit occurs once. No transient uncollateralized short.
                actions.append(action("HEDGE", "deposit", initial))
            return actions + [
                action("HEDGE", "withdraw", cash),
                action("SPOT", "deposit", cash),
                action("SPOT", "buy", cash),
                action("HEDGE", "open_position", -change, product=True),
            ]
        if gap < 0:
            sell_cost = price * spot_fee + fill * perp_fee + fill - mark
            change = gap / (unit - sell_cost)
            cash = -change * price * (1 - spot_fee)
            return [
                action("SPOT", "sell", -change, product=True),
                action("SPOT", "withdraw", cash),
                action("HEDGE", "deposit", cash),
                action("HEDGE", "open_position", -change, product=True),
            ]
        return []


def action(entity, name, amount, *, product=False):
    key = "amount_in_product" if product else "amount_in_notional"
    return ActionToTake(entity, Action(name, {key: amount}))


class ForecastBasis(AdaptiveBasis):
    """Aave/carry policy with direct forward funding forecasts and duration choice."""

    def __init__(self, config, leverage, horizons, minimum_days):
        self.horizons = tuple(horizons)
        self.minimum_days = minimum_days
        self.entries = {h: 0 for h in horizons}
        super().__init__(config, leverage)

    def predict(self):
        if self.t == 0:
            return super().predict()
        self.t += 1
        hedge = self.get_entity("HEDGE")
        if self.stopped or not self.row.tradable:
            return []
        if hedge.liquidations:
            return self._abort_to_cash()
        if self.is_terminal:
            return []
        if self.stamp.hour == 0 and self.t - self.last_switch >= self.minimum_days * 24:
            if self.active:
                expected = (
                    self.row[f"forecast_{self.minimum_days}"]
                    * self.target
                    / (1 + self.target)
                )
                if expected < self.row.lend_apr * self.minimum_days / 365:
                    return self._close()
            else:
                lend = self.get_entity("LEND").balance
                weight = self.target / (1 + self.target)
                cost = 2 * (
                    weight
                    * (
                        self.config["spot_fee"]
                        + self.config["perp_fee"]
                        + 2 * self.config["slippage"]
                    )
                    + self.config["gas_per_transfer_usdt"] / lend
                )
                surplus = {
                    h: weight * self.row[f"forecast_{h}"]
                    - self.row.lend_apr * h / 365
                    - cost
                    for h in self.horizons
                }
                # Compare like units across horizons (expected net return per day).
                chosen = max(surplus, key=lambda h: surplus[h] / h)
                if surplus[chosen] > 0:
                    self.entries[chosen] += 1
                    return self._open()
        if self.active:
            return OriginalBasis.predict(self)
        return []
