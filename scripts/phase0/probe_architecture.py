"""Tiny offline checks of framework contracts using an upstream test harness.

All inputs below are synthetic technical fixtures, never research observations.
No new trading strategy, network call, calibration or performance metric.
"""
import importlib.util
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fractal.core.base import BaseStrategyParams, Observation
from fractal.core.base.observations import ObservationsStorage, SQLiteObservationsStorage
from fractal.core.entities import SimpleSpotExchangeGlobalState
from fractal.core.launcher import Launcher
from fractal.loaders.binance import BinanceSpotPriceLoader
from fractal.loaders.base_loader import LoaderType
from fractal.strategies.tau_reset_strategy import TauResetParams


def main():
    root = Path(__file__).resolve().parents[2]
    os.chdir(root)
    os.environ["DATA_PATH"] = str(root / "tmp/architecture-loader-cache")
    commit = subprocess.check_output(["git", "-C", "vendor/fractal-defi", "rev-parse", "HEAD"], text=True).strip()
    assert commit == "5a2812054f9fba669c6c829f9d8b4b9ed7cc0586"
    spec = importlib.util.spec_from_file_location("upstream_transfer_harness", root / "vendor/fractal-defi/tests/core/test_strategy_transfer.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    harness = module._TransferStrategy
    time0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    state = lambda: SimpleSpotExchangeGlobalState(close=100.0)
    observation = lambda stamp: Observation(stamp, {"A": state(), "B": state()})
    checks = {}
    events = []

    class TraceStorage(ObservationsStorage):
        def write(self, value):
            events.append("storage.write")

        def read(self, start_time=None, end_time=None):
            return []

    strategy = harness(params=BaseStrategyParams(), observations_storage=TraceStorage())
    strategy.get_entity("A").action_deposit(100.0)
    validate = strategy._validate_observation

    def trace_validation(value):
        events.append("validate")
        return validate(value)

    strategy._validate_observation = trace_validation
    for name in ("A", "B"):
        entity = strategy.get_entity(name)
        original_update, original_execute = entity.update_state, entity.execute

        def update(value, original=original_update, label=name):
            events.append("update." + label)
            return original(value)

        def execute(action, original=original_execute, label=name):
            events.append("execute." + label + "." + action.action)
            return original(action)

        entity.update_state, entity.execute = update, execute

    def delegate(instance):
        events.append("delegate")
        return instance.get_entity("A").internal_state.cash / 2.0

    actions = strategy.transfer("A", "B", delegate)

    def predict():
        events.append("predict")
        return actions

    strategy.predict = predict
    obs = observation(time0)
    result = strategy.run([obs])
    expected = ["validate", "storage.write", "update.A", "update.B", "predict",
                "delegate", "execute.B.deposit", "delegate", "execute.A.withdraw"]
    assert events == expected, events
    assert strategy.get_entity("A").internal_state.cash == 50.0
    assert strategy.get_entity("B").internal_state.cash == 50.0
    checks["step_order_and_lazy_arguments"] = dict(status="passed", observed_trace=events.copy())
    strategy.get_entity("A").action_deposit(1.0)
    obs.states["A"].close = 999.0
    assert result.internal_states[0]["A"].cash == 50.0
    assert result.global_states[0]["A"].close == 100.0
    checks["result_snapshots_detached_from_live_state"] = dict(status="passed")
    strategy.run([])
    assert strategy.total_balance == 101.0
    checks["run_does_not_reset_positions"] = dict(status="confirmed", synthetic_balance_after_empty_rerun=101.0)

    temporal = harness(params=BaseStrategyParams())
    unordered = temporal.run([observation(time0), observation(time0), observation(time0 - timedelta(hours=1))])
    assert unordered.timestamps == [time0, time0, time0 - timedelta(hours=1)]
    checks["base_run_accepts_duplicate_and_reversed_timestamps"] = dict(status="confirmed")
    rejected = False
    try:
        temporal.step(Observation(time0, {"A": state()}))
    except ValueError:
        rejected = True
    assert rejected
    checks["strict_missing_entity_rejected"] = dict(status="passed")

    failed = harness(params=BaseStrategyParams())
    failed.get_entity("A").action_deposit(100.0)
    failed.predict = lambda: failed.transfer("A", "B", 200.0)
    error = None
    try:
        failed.run([observation(time0)])
    except Exception as exc:
        error = type(exc).__name__
    assert error is not None
    assert failed.get_entity("A").internal_state.cash == 100.0
    assert failed.get_entity("B").internal_state.cash == 200.0
    checks["multi_action_step_has_no_rollback"] = dict(status="confirmed", exception=error,
        synthetic_A_cash_after_abort=100.0, synthetic_B_cash_after_abort=200.0,
        interpretation="Aborted run only; no valid return or PnL exists")

    launcher = Launcher(harness, BaseStrategyParams())
    first, second = launcher.strategy_instance(False), launcher.strategy_instance(False)
    assert first is not second and first.get_entity("A") is not second.get_entity("A")
    checks["launcher_creates_fresh_positions"] = dict(status="passed")

    cache_dir = root / "tmp/architecture-sqlite"
    cache_dir.mkdir(parents=True, exist_ok=True)
    # A fresh unique filename; no prior user file is overwritten.
    from uuid import uuid4
    with SQLiteObservationsStorage(str(cache_dir / (str(uuid4()) + ".db"))) as storage:
        storage.write(observation(time0))
        storage.write(observation(time0))
        assert len(storage.read()) == 2
    checks["sqlite_storage_allows_duplicate_timestamps"] = dict(status="confirmed")

    loader = BinanceSpotPriceLoader("BTCUSDT", loader_type=LoaderType.SQL, start_time=time0, end_time=time0)
    import pandas as pd
    loader._data = pd.DataFrame({"fixture": [1.0]})
    try:
        loader.load()
        raise AssertionError("Expected unimplemented SQL backend")
    except NotImplementedError:
        pass
    checks["loader_sql_backend_is_not_implemented"] = dict(status="confirmed")

    params = TauResetParams(TAU="not-a-number", INITIAL_BALANCE=100.0)
    assert isinstance(params.TAU, str)
    checks["dataclass_annotations_do_not_enforce_numeric_types"] = dict(status="confirmed", executed_strategy=False)
    doc = dict(checked_at_utc=datetime.now(timezone.utc).isoformat(), commit=commit,
        scope="Synthetic technical framework contracts only; no valid market or strategy-performance results",
        checks=checks)
    (root / "docs/evidence/architecture_probe.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(checks)} architecture checks completed; all synthetic, no strategy experiment")


if __name__ == "__main__":
    main()
