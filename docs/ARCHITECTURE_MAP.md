# Архитектура fractal-defi: карта компонентов и границ

Проверено 06.12.2026 по [commit 5a2812054f9fba669c6c829f9d8b4b9ed7cc0586](https://github.com/Logarithm-Labs/fractal-defi/tree/5a2812054f9fba669c6c829f9d8b4b9ed7cc0586), source, локальному графу GitNexus и offline-проверкам. Все пути ниже отсчитываются от `vendor/fractal-defi`. Это описание существующей библиотеки, а не проект новой стратегии.

## Поток данных

```mermaid
flowchart TD
    API[Исторические API / raw snapshots] --> L[Loader: extract → transform → load]
    L <--> C[Локальный cache]
    L --> D[Typed pandas histories]
    D --> B[Observation builder в examples / проекте]
    B --> O[Observation: timestamp + named GlobalState]
    O --> S[BaseStrategy.run / step]
    S --> E[Entities: update_state и action_*]
    E --> S
    S --> R[StrategyResult: snapshots + execution records]
    R --> M[DataFrame и метрики]
    P[DefaultPipeline: grid + MLflow] --> X[Launcher: новый экземпляр на запуск]
    X --> S
    R --> P
```

**Факт:** loader не передаёт историю в стратегию автоматически. Преобразование DataFrame в `Observation` выполняет отдельный builder, например `get_observations` в `examples/basis/backtest.py` или `examples/tau_reset/backtest.py`. В этом месте задаются joins, доступность полей, частота и единицы. Конкретный builder исследования ещё не реализован.

## Слои и контракты

| Слой | Ключевые файлы | Ответственность и граница |
|---|---|---|
| Базовая сущность | `fractal/core/base/entity.py` | BaseEntity[GS,IS], mutable GlobalState/InternalState, `update_state`, `balance`, dispatch `execute(Action)` к `action_*` |
| Предметный интерфейс | `fractal/core/entities/base/{spot,perp,lending,pool,fixed_term}.py` | Общий словарь операций: spot buy/sell, perp size/pnl/leverage, lending borrow/repay, LP open/close |
| Простые и протокольные реализации | `fractal/core/entities/simple/`, `protocols/` | Финансовая механика и допущения конкретной сущности; Simple и protocol классы могут быть соседними наследниками, а не родитель/потомок |
| Математические функции | `fractal/core/entities/models/` | Расчёты LP, lending и fixed-term инструментов, отделённые от orchestration |
| Оркестратор | `fractal/core/base/strategy/strategy.py` | NamedEntity registry, typed params, `set_up`, `predict`, валидация имён и исполнение списка actions |
| Команда | `fractal/core/base/action.py`; ActionToTake в `strategy.py` | Название действия + аргументы + имя целевой сущности; callable-аргументы вычисляются поздно |
| Исторические входы | `fractal/loaders/base_loader.py`, `structs.py`, provider loaders | ETL и cache; истории в UTC. Price/Funding/Pool histories — DataFrame, TrajectoryBundle — список историй |
| Наблюдения и persistence | `fractal/core/base/observations/{observation,observations_storage,sqlite_storage}.py` | Timestamp и mapping состояний; optional storage входных наблюдений, не полный checkpoint портфеля |
| Результат и учёт исполнений | `fractal/core/base/strategy/result.py`, `fractal/core/base/execution.py` | Глубокие копии состояний, balances, execution records; преобразование и метрики |
| Серии запусков | `fractal/core/launcher.py` | Свежие экземпляры strategies/entities на траекторию или скользящее окно |
| Экспериментальная оболочка | `fractal/core/pipeline.py` | Последовательная grid iteration, Launcher и lazy подключение MLflow для params/metrics/artifacts |

**Проверенные примеры наследования:** HyperliquidEntity и SimplePerpEntity → BasePerpEntity; AaveEntity и SimpleLendingEntity → BaseLendingEntity; V2/V3 LP → BasePoolEntity; SimpleSpotExchange и UniswapV3SpotEntity → BaseSpotEntity. HyperliquidBasis расширяет BasisTradingStrategy, TauResetStrategy и FixedRangeLiquidityProvision расширяют BaseStrategy с собственными params. Совместимый интерфейс не делает margin/fees/liquidation разных протоколов одинаковыми.

## Жизненный цикл стратегии

`BaseStrategy.__init__` устанавливает params, затем logger, registry и ledger и вызывает `set_up()`. Именно `set_up` регистрирует сущности. Конструкторы наследников должны подготовить нужный этому методу config **до** `super().__init__`. Переданный params-instance используется как есть; params-dict преобразуется через PARAMS_CLS. Type hints/dataclass не обеспечивают автоматическую проверку всех числовых типов и финансовых ограничений.

Один шаг по [BaseStrategy.step, строка 335](https://github.com/Logarithm-Labs/fractal-defi/blob/5a2812054f9fba669c6c829f9d8b4b9ed7cc0586/fractal/core/base/strategy/strategy.py#L335):

1. `_validate_observation`: имена входных entities должны быть зарегистрированы; при STRICT_OBSERVATIONS=True требуется состояние каждой зарегистрированной сущности.
2. При наличии storage сохраняется входное Observation.
3. Для каждой пришедшей сущности вызывается `update_state`. Здесь конкретная entity начисляет funding/interest/LP fees, переоценивает позицию и проверяет liquidation, если это предусмотрено её реализацией.
4. `predict()` читает обновлённые состояния и возвращает список ActionToTake.
5. Ledger получает текущий timestamp. Действия выполняются последовательно; каждый callable-аргумент вычисляется непосредственно перед своим действием.
6. После успешного `step` метод `run` снимает balances и deepcopy InternalState/GlobalState. В конце создаётся StrategyResult с копией списка execution records.

Этот порядок **подтверждён исполнением** в [architecture_probe.json](evidence/architecture_probe.json). Список обновлений следует порядку `Observation.states`; общий семантический порядок между произвольными сущностями не задаётся отдельным scheduler.

## Что движок гарантирует, а что остаётся интеграции

| Проверенный факт | Практическое следствие |
|---|---|
| Observation проверяет структуру states; BaseStrategy — имена и полноту. Timestamp order/UTC здесь не проверяются | Дубликаты и обратный порядок реально принимаются базовым run; входной data-quality gate обязателен |
| GlobalState/InternalState — обычные mutable dataclasses; registry имеет read-only view, но entity остаётся изменяемой | Read-only market context — договорённость архитектуры, не общий запрет мутаций в Python |
| Result содержит deepcopy состояний | Изменение текущей позиции/входного state после шага не переписывает уже сохранённый результат; это проверено |
| BaseEntity.execute вызывает метод через getattr, не реализует транзакцию/rollback | Atomic validation отдельного action обеспечивается конкретной entity. Универсального отката нескольких действий нет |
| `transfer` возвращает destination deposit **до** source withdraw, чтобы delegates читали исходный cash | При неуспешном withdraw успешный deposit остаётся. Такой прерванный run нельзя использовать для финансовых результатов; нужен свежий экземпляр |
| `run` сбрасывает ledger, но не позиции, параметры или entry flags | Повторный запуск того же объекта продолжает его финансовое состояние. Для независимого run использовать новый экземпляр/Launcher |
| STRICT_OBSERVATIONS=False разрешает неполные наблюдения | Необновлённые entities сохраняют прежний state; автоматической синхронизации, resampling и начисления по elapsed time нет |
| `total_balance` суммирует entity.balance без конвертации валют и без token identity | Одна accounting unit и согласованное движение капитала — ответственность стратегии/входного builder |
| ExecutionLedger записывает только явно зарегистрированные entity trade records | Deposits/withdrawals/internal transfers не являются trades; funding/прочие компоненты нельзя восстанавливать только из fees_paid |
| SQLiteObservationsStorage пишет pickle BLOB и ISO timestamp, допускает duplicates, сортирует при чтении текстовое timestamp поле | Нужны единый UTC и provenance/version для воспроизведения. Storage не заменяет dataset manifest и статус успешности run |
| LoaderType.SQL существует, но `_load`/`_read` для него raises NotImplementedError | Не путать SQL cache loader с реализованным SQLite storage наблюдений |

В технической синтетической проверке failed transfer после успешного deposit создаёт временно несогласованный баланс двух тестовых accounts и raises. Это демонстрация **прерванного** шага, не допустимый backtest result и не доходность стратегии. Исследовательские данные не использовались.

## Расширение без изменения vendor

**Рекомендации интеграции, не выполненная реализация:** использовать существующий BaseStrategy/Launcher и entities; новые правила после утверждения модели оформлять проектным subclass `predict`/`set_up` и dataclass params. Для новых входных признаков расширять GlobalState и builder. Новый entity нужен только при действительно отсутствующей финансовой механике; одних новых данных обычно достаточно для отдельного loader/builder. `observations_storage` внедряется как зависимость и не требует переписывать run.

Штатный pipeline принимает strategy_type и params, а Launcher конструирует стратегию с params/debug/storage. Дополнительные обязательные constructor kwargs в такой цепочке автоматически не передаются; конфигурацию следует явно упаковать в совместимый тип/проектный subclass. Сам grid не выбирает train/test, не исключает leakage и не является оптимизатором со встроенным out-of-sample протоколом.

В `DefaultPipeline._log_secondary_metrics` хвост для cvar05 задаётся строгим `< q05`. На одинаковых значениях он пуст: выбранный upstream тест действительно выдаёт 5 RuntimeWarning, соответствующие mean могут стать NaN. Это ограничение **агрегатов pipeline**, отдельное от StrategyResult.cvar_95. Source не изменялся.

## Доказательства и пределы проверки

- GitNexus 1.6.12, Node.js 24.18.0: локальный граф для **fractal-defi**, commit совпадает с закреплённым; индекс от 06.12.2026 10:27:56 UTC. 451 file, 5961 nodes, 16677 edges, 395 flows. Изменяемые registry/index размещены только в `tmp/`; npm cache — `.cache/`.
- Первый bootstrap отказал при попытке создать глобальный registry. Причина устранена через поддерживаемый GITNEXUS_HOME, без изменения HOME/глобальных настроек или vendor source. FTS install также не мог записать extension вне workspace; повторный запуск явно оставляет FTS выключенным.
- `query BaseStrategy` вернул пустой список processes с предупреждением о degraded search. Это **не доказательство отсутствия flow**. `context step` нашёл связи к update_state, predict, execute; `context execute` найден, но помечен lower-bound из-за неразрешённого receiver. Сами process walks при индексации тоже ограничивались бюджетами. Граф не доказывает полноту динамического dispatch.
- `status --repo` показывает registered index, а не полную свежесть working tree; дополнительно сверены SHA commit, tracked git diff и 112 source hashes через capture_evidence.py.
- [architecture_runs.json](evidence/architecture_runs.json) и `architecture_graph_*.log`: команды graph inspection и pytest; [architecture_probe.json](evidence/architecture_probe.json): 10 выполненных synthetic contract checks.
- **52 passed, 1 skipped, 5 warnings** в шести выбранных upstream test files. Skipped — ручной `test_read_all` storage; warnings — описанный empty cvar tail. MLflow в pipeline tests заменён mocks, live server не запускался. Это дополнительные проверки архитектуры; прежние 170 финансовых тестов относятся к другому запуску.

Рыночные performance experiments, полный stress/performance profiling, полный runtime call trace всех протоколов и собственная торговая стратегия не выполнялись. Семинар и переход Phase 1 по-прежнему ожидают пользователя.
