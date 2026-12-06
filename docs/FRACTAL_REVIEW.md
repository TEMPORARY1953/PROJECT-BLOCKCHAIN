# Технический обзор fractal-defi

Дата: 06.12.2026. **Проверено по локальному коду** [Logarithm-Labs/fractal-defi, commit 5a2812054f9fba669c6c829f9d8b4b9ed7cc0586](https://github.com/Logarithm-Labs/fractal-defi/tree/5a2812054f9fba669c6c829f9d8b4b9ed7cc0586). Checkout: `vendor/fractal-defi`; пакет `1.4.0`, лицензия BSD-3-Clause. Ссылки вида `fractal/...` ниже отсчитываются от vendor checkout. Метаданные и хеши: [evidence/upstream.json](evidence/upstream.json).

## Окружение и воспроизводимость

Подробная сверка Python range, runtime/dev/test extras, optional example dependencies, wheel tags и переносимости freeze: [ENVIRONMENT_REVIEW.md](ENVIRONMENT_REVIEW.md). Проверка текущего окружения повторно подтверждена `audit_dependencies.py`, без установки/обновления пакетов.

`setup.py` допускает Python `>=3.10,<3.14`. Runtime dependencies: `mlflow>=3.17.2`, `pandas>=2.3.3`, `numpy>=2.2.6`, `loguru>=0.7.3`, `requests>=2.34.2`, `scikit-learn>=1.7.2`. Верхние границы не зафиксированы, поэтому одна команда `pip install .` не обеспечивает одинаковое окружение в будущем.

Для диагностики создано `.venv-phase0` на CPython 3.12.14 из установленного runtime Codex. Итоговый freeze: `requirements-phase0.lock.txt`; команды и результаты: [evidence/VALIDATION.md](evidence/VALIDATION.md). Это снимок Windows-окружения Phase 0, а не переносимый lock для всех ОС и не среда выбранного исследования. Полный MLflow приносит много транзитивных зависимостей. Docker и удалённый MLflow не нужны для простого `strategy.run()`.

Исходный код vendor не менялся. Установка обычная, не editable. Первое клонирование получило `SEC_E_NO_CREDENTIALS` в Schannel; повтор с `git -c http.sslBackend=openssl clone ...` успешен, проверка сертификатов сохранена, глобальная конфигурация не менялась.

## Архитектура и механизм бэктеста

Подробная карта с диаграммой, границами ответственности, graph/source evidence и 10 offline contract checks: [ARCHITECTURE_MAP.md](ARCHITECTURE_MAP.md). Дополнительные архитектурные тесты: 52 passed, 1 skipped, 5 warnings; это отдельный запуск от исходных 170 финансовых тестов.

Основные исходники:

| Компонент | Путь | Роль |
|---|---|---|
| Контракт сущности | `fractal/core/base/entity.py` | GlobalState рынка, InternalState позиции, dispatch `action_*`, balance |
| Наблюдения | `fractal/core/base/observations/observation.py`, `observations_storage.py`, `sqlite_storage.py` | Типизированные состояния на timestamp, хранение/replay |
| Стратегия | `fractal/core/base/strategy/strategy.py`, `fractal/core/base/action.py` | `set_up`, `predict`, `step`, `run`, NamedEntity и ActionToTake |
| Результат | `fractal/core/base/strategy/result.py` | Снимки, DataFrame, метрики |
| Execution telemetry | `fractal/core/base/execution.py` | Traded notional, комиссии, журнал исполнений |
| Сценарии | `fractal/core/launcher.py` | Свежий экземпляр стратегии на run, траектории и скользящие окна |
| Pipeline | `fractal/core/pipeline.py` | Grid + MLflow, артефакты и сравнение окон |
| Loader | `fractal/loaders/base_loader.py`, `structs.py` | `extract → transform → load`, typed pandas-истории и cache |

Порядок одного шага в `BaseStrategy.step`: validate observation → `entity.update_state` для каждой сущности (funding/interest/LP fees и liquidation в реализации entity) → `predict()` → последовательное исполнение actions → глубокие копии состояний и balance в `run`. Callable-аргументы вычисляются в момент исполнения. Валидация действия не делает весь набор действий атомарной транзакцией: ошибка второго действия не откатывает первое.

**Наблюдаемые ограничения:** движок не добавляет задержку исполнения и не задаёт доступность полей во времени. Это обязанность observation builder. Close свечи с меткой open-time и суточные fees в начале суток способны дать look-ahead. Нет универсальной модели ордербука, latency, partial fills, bridge/custody или MEV. Повторный `run` на том же объекте не является автоматическим сбросом финансового состояния; Launcher создаёт свежие экземпляры. Строгая проверка имён entities не заменяет проверку монотонности и качества временного ряда.

**Уточнение, подтверждённое маленькими runtime checks:** базовый run действительно принимает duplicate/reversed timestamps; SQLite storage также допускает duplicates. Transfer deposit-first/withdraw-second не атомарен на уровне шага. SQL в LoaderType пока не реализован; это не то же самое, что готовый SQLiteObservationsStorage. Numeric type hints параметров не заменяют валидацию. Универсальный per-action rollback в BaseEntity.execute отсутствует — он остаётся обязанностью конкретной реализации entity. Подробности и synthetic-only evidence приведены в карте архитектуры.

## Метрики: что именно считается

**Проверено:** `StrategyResult.to_dataframe()` суммирует `*_balance` в `net_balance`. `get_metrics()` считает:

- total return = `NAV_last / NAV_first - 1`;
- `apy` = total return / длительность в годах по ACT/365, **линейная** годовая доходность; `cagr` хранится отдельно;
- Sharpe: средний простой bar return / sample std (`pandas.std`) × `sqrt(n_observations / years)`, risk-free равен нулю;
- max drawdown = минимум `NAV / running_peak - 1`, значение неположительное;
- Sortino, Calmar, VaR/CVaR 95%, Omega, доля наблюдений в drawdown;
- `fees_paid` из execution telemetry; turnover = суммарный traded notional / средний положительный NAV; fee_drag = комиссии / начальный NAV.

**Ограничения:** NAV_first — снимок после первого набора actions, поэтому entry costs могут не попасть в return относительно заявленного INITIAL_BALANCE. Для net PnL нужен явный контроль стартового капитала и всех cash flows; отдельного поля net PnL в StrategyMetrics нет. Частота оценивается по числу строк: нерегулярные интервалы требуют отдельной проверки. Все execution records берутся за целый run даже при передаче среза DataFrame в `get_metrics`; для split нужен отдельный результат/ledger. Отсутствие telemetry даёт нулевые fees/turnover, что не доказывает отсутствия издержек. Funding и gas нельзя автоматически отождествлять с `fees_paid`.

`fractal/core/base/strategy/bootstrap.py` предоставляет moving-block bootstrap доверительных интервалов. Это готовая техническая возможность, не проведённый здесь анализ и не замена независимому тесту.

## Оптимизация параметров

**Проверено по коду:** `DefaultPipeline` + `ExperimentConfig.params_grid` + `sklearn.model_selection.ParameterGrid`; один run на комбинацию, логирование параметров, CSV траектории и метрик в MLflow. Launcher поддерживает `window_size` и `step_size`, pipeline — дополнительные метрики по окнам. Подключение MLflow ленивое. Примеры: `examples/basis/grid.py`, `examples/tau_reset/grid.py`.

Это перебор сетки, а не готовая Bayesian optimization или автоматическая защита от overfitting. Разделение train/calibration/test, objective, фиксирование параметров и запрет просмотра test нужно организовать в проекте. Скользящие перекрывающиеся окна не являются независимыми экспериментами. В Phase 0 grid не запускался.

## Реализованные стратегии и расширение

| Направление | Готовое | Что отсутствует для полного задания |
|---|---|---|
| Spot–perpetual | `fractal/strategies/basis_trading_strategy.py`: long spot + short perp с диапазоном допустимого плеча; `hyperliquid_basis.py`: HyperliquidEntity + UniswapV3SpotEntity | Раздельные spot/perp цены и единый accounting, реальная lending-история, static-no-rebalance runner, протокол execution/costs |
| Perpetual–perpetual | `BasePerpEntity`, SimplePerpEntity, HyperliquidEntity; loaders Binance и Hyperliquid | Готовая двухплощадочная perp–perp стратегия в `fractal/strategies` не найдена; нужны orchestration двух ног, отдельная маржа, корректные спецификации обеих площадок |
| Tau-Reset | `tau_reset_strategy.py`: reset при выходе цены из диапазона; `fixed_range_liquidity_provision.py`: пассивный V3 | Честные наблюдения внутри периода, gas/slippage wiring, сопоставимые B&H/V2 baseline и верификация комиссий |

`TauResetParams.TAU` в этом commit — **число bucket по tick_spacing**, не количество минут или часов: границы `P × 1.0001^(±TAU × tick_spacing)`. Это конкретный price-exit вариант задания. Первый шаг только вносит cash, второй открывает LP — есть один бар задержки начального размещения. Границы вычислены вокруг текущей цены; точность привязки к допустимой сетке on-chain ticks требует проверки при строгой репликации.

Расширение делается вне vendor через наследование `BaseStrategy`, `predict`, dataclass параметров и композицию существующих entities. Настройки LP можно передать в config или через проектный subclass `set_up`. Это способ интеграции, а не предложенная модификация стратегии. Стратегии Morpho/Pendle/Boros тоже есть в пакете, но их выбор и исследование не входят в три запрошенных направления.

## Проверка готовых примеров: найденные проблемы

### Basis

`examples/basis/backtest.py` по умолчанию использует **Binance futures** и их funding, но обеим ногам присваивает одну цену, а исполняет их через HyperliquidEntity/UniswapV3SpotEntity. Это демонстрация механики funding carry с venue proxy, а не подтверждённый spot–perp arbitrage backtest. Default `BinancePriceLoader` не является spot loader; явный `BinanceSpotPriceLoader` существует.

`get_observations` делает точный join timestamp и `rate.fillna(0)`. Ноль между funding events допустим только после проверки полноты event-календаря. Ненулевые миллисекунды/секунды settlement могут не совпасть с hourly grid: тогда реальные funding events теряются. Binance loader помечает **close** ценой с open-time, Hyperliquid loader отдаёт **open**; прямое совмещение требует разных правил availability. Данные Binance в HyperliquidEntity не воспроизводят Binance margin tiers и liquidation.

В `HyperliquidBasisParams.EXECUTION_COST` комментарий говорит round-trip, но код устанавливает per-leg fee = параметр / 2 и списывает её на каждом открытии/сокращении соответствующей ноги. Полное открытие и закрытие обеих ног даёт два таких набора расходов. Перед исследованием нужно проверить интерпретацию на ledger и зафиксировать единицы издержек.

### Tau-Reset

`examples/tau_reset/backtest.py` соединяет pool data с Binance **futures** ценой ETHUSDT, отбрасывает NaN и tvl<=0, не ограничивает API-запрос pool start/end (фильтрует позднее). Его нельзя запускать как «маленькую проверку»: он может скачать всю историю пула.

`UniswapV3EthereumPoolHourDataLoader` и `...MinuteDataLoader` в `fractal/loaders/thegraph/uniswap_v3/uniswap_v3_pool.py` используют `_stretch_daily`: ffill суточных TVL/L и деление суточных volume/fees на 24 или 1440. Это **не наблюдаемые внутридневные данные**. Такая раскладка дневного итога по ранним часам может раскрыть будущие объёмы/fees. Синтетическая интерполяция не соответствует требованию реальных minute/hourly наблюдений без явной оговорки.

В том же файле `_UniswapV3PoolHourBase` и публичный `UniswapV3BasePoolHourDataLoader` для Base получают нативные `poolHourDatas`, tick-derived price и delta feeGrowth. Для Ethereum/Arbitrum аналогичный готовый public native-hour class не найден. `onchain/uniswap_v3_swaps.py` — альтернативный компонент для событий swaps, не полный готовый LP dataset.

`UniswapV3LPEntity` поддерживает `auto`/`aggregate`/`fee_growth`, per-leg fees, notional_side, swap fee/slippage/protocol fee и **фиксированные** gas cost mint/burn/collect. TauResetStrategy создаёт config только с decimals: gas/slippage defaults остаются нулевыми, notional_side=token0. Pool fee по умолчанию 0.003. Fee model на coarse bars использует gate in-range по текущей цене и не восстанавливает траекторию tick-crossing внутри бара. Наличие feeGrowth не гарантирует точность для произвольного динамического диапазона. Исходные reference results `examples/dex_replication_backtest/README.md` относятся к конкретным позициям и не являются нашим прогоном.

### Остальные baseline

- Lending: SimpleLendingEntity/AaveEntity и offline `examples/quick_start/quick_start.py` есть. Его постоянная ставка — учебная синтетика, не исторический lending baseline.
- Static basis: готового выделенного runner без rebalance не найдено. Нужно однократное открытие и дальнейшее сохранение позиции; liquidation остаётся возможной. Простое отключение всех проверок рисков недопустимо.
- B&H: `SimpleSpotExchange` (`fractal/core/entities/simple/spot.py`) пригодна для однократного buy и hold. В предыдущей редакции обзора ошибочно использовалось имя SimpleSpotEntity. `examples/holder/holder_strategy.py` покупает/продаёт по порогам, это не строгий B&H. В `examples/quick_start/quick_start.ipynb`, ячейка 27 (нумерация с нуля), есть отдельная кривая B&H 50/50.
- V2: UniswapV2LPEntity и EthereumUniswapV2PoolDataLoader реализованы. **Уточнение после чтения README:** в `examples/quick_start/quick_start.ipynb`, раздел 4, ячейки 20–27, уже есть real-data loader pipeline, `V2HoldStrategy` и сравнение с B&H. Прежняя формулировка об отсутствии готового полного примера была неполной. Общий runner всех Tau/V2/V3/B&H benchmark по единым правилам ещё требуется. Notebook требует Graph key и называет цену spot, хотя использует BinanceHourPriceLoader (futures); повторные `read(with_run=True)` перезагружают данные. Историческая часть notebook здесь не выполнялась.
- V3 passive: FixedRangeLiquidityProvision готова, нужны совместимые range, pool data и начальная token composition. `hodl_value` LP-сущности включает её cash, в том числе fees, поэтому не заменяет независимую B&H-траекторию.

## Что подтверждено запуском

Итоговые exit codes, число тестов и результаты smoke см. [evidence/VALIDATION.md](evidence/VALIDATION.md), [loader_smoke.json](evidence/loader_smoke.json). Прогоны ограничены диагностикой схем/cache и upstream offline tests. Исторический baseline, калибровка и полноценное сравнение стратегий не проводились.

## Дополнительное чтение README и документации — 06.12.2026

**Проверенные источники того же commit:** [README.md](https://github.com/Logarithm-Labs/fractal-defi/blob/5a2812054f9fba669c6c829f9d8b4b9ed7cc0586/README.md), `ARCHITECTURE.md`, `CONTRIBUTING.md`, релевантные release notes `CHANGELOG.md`, `CITATION.cff`, `docs/README.md`, `docs/source/{index,introduction,installation}.rst`, `docs/source/conf.py`, `docs/agentic-setup.md`, `docs/profiles/README.md` и `examples/dex_replication_backtest/README.md`. API reference — преимущественно Sphinx-страницы с `automodule`, то есть рендер docstrings, а не отдельное описание поведения. Структурно проверены все **114 RST-страниц**, **91 automodule** соответствует существующему файлу/пакету, проверенные toctree targets существуют. Это не гарантия корректности всех docstrings или полноты HTML.

Подтверждённая карта использования: сначала README/quick start; затем `ARCHITECTURE.md` для contracts/units/actions/cache; `docs/source/` и docstrings для точных параметров; `CONTRIBUTING.md` для upstream tests/PR; `CHANGELOG.md` для изменений поведения. Для академической ссылки `CITATION.cff` задаёт version 1.4.0, concept DOI `10.5281/zenodo.20049904` и version DOI `10.5281/zenodo.23982036`. DOI прочитаны из checkout; доступность архива отдельно не проверялась.

Найдены следующие документированные несоответствия и ограничения:

| Наблюдаемый факт | Последствие для проекта |
|---|---|
| README называет source установку «dev», но команда clone не указывает branch; фактически закреплён main commit | Всегда задавать commit, не полагаться на словесную метку ветки |
| `docs/source/installation.rst` содержит старый SSH URL `Logarithm-Labs/Fractal.git` и только `pip install -r requirements.txt`, без перехода в checkout и установки самого пакета | Использовать уже проверенные команды в `evidence/VALIDATION.md`; redirect старого URL не проверялся |
| Inline README quick start использует `from datetime import UTC` при заявленной поддержке Python 3.10; отдельный `examples/quick_start/quick_start.py` использует `timezone.utc` | Для Python 3.10 inline пример несовместим с stdlib API (вывод по API, интерпретатор 3.10 здесь не запускался); на нашем 3.12 ранее выполнен отдельный script |
| `CONTRIBUTING.md` ссылается на отсутствующий `examples/quick_start.py` | Фактический путь — `examples/quick_start/quick_start.py` |
| `ARCHITECTURE.md` упоминает `MLflowConfig.debug=True`, но такого поля в установленной dataclass нет; `debug` есть у ExperimentConfig | Настраивать `ExperimentConfig.debug`; это проверено по signatures/fields без запуска MLflow |
| README заявляет exact LP replication; специализированный DEX README описывает dilution bias и приращение окна до chain head | Не переносить точность reference runs на любую динамическую позицию или произвольный период |

По `examples/dex_replication_backtest/README.md` опубликованы три reference runs на 13 Base-позициях. В позднем окне авторы указывают около −1% ошибки USD fees у EURC/USDC из-за dilution при растущей доле позиции в active liquidity. Это **заявление upstream и сохранённые reference outputs, не наши независимые результаты**. Ground truth зависит от head-state; повтор сегодня увеличивает окно и не воспроизводит CSV побайтно. Mint correction с archive RPC точна, fallback time-proration приблизителен; per-event replay тоже приблизителен при tick-crossings. Эти оговорки сужают общий тезис README об exact replication.

`docs/profiles/README.md` описывает offline benchmarks/cProfile, отдельно от рыночных экспериментов. `docs/agentic-setup.md` описывает локальный GitNexus index и настройки агентов. При первоначальном чтении документации индекс не создавался; в последующей углублённой проверке архитектуры он построен отдельно в `tmp/`, см. ARCHITECTURE_MAP.md. Команды, меняющие vendor AGENTS/skills, не выполнялись.

Проверка воспроизводится `python scripts/phase0/audit_documentation.py`; signatures, структурные результаты и SHA256 источников: [evidence/documentation_audit.json](evidence/documentation_audit.json). Sphinx в диагностическом venv отсутствует; полный HTML build не запускался. Его успешность с `-W` также не доказывала бы полноту импорта: `docs/source/conf.py` подавляет ряд autodoc/import warnings. Новые сетевые загрузки и исторические эксперименты не проводились.
