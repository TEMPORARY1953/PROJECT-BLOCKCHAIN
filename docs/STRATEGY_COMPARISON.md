# Сравнение направлений и baseline

Дата 06.12.2026. **Ни одно направление не выбрано. Гипотезы улучшений не предлагаются.**

Основание: [требования](REQUIREMENTS_ANALYSIS.md), [код fractal-defi](FRACTAL_REVIEW.md), [доступность данных](DATA_AVAILABILITY.md). Проверенная версия: [commit 5a2812054f9fba669c6c829f9d8b4b9ed7cc0586](https://github.com/Logarithm-Labs/fractal-defi/tree/5a2812054f9fba669c6c829f9d8b4b9ed7cc0586). PDF `materials/project_blockchain.pdf`, стр. 1, п. 8 задаёт обязательные benchmark; сверка семинара после 30:00 завершена в REQUIREMENTS_ANALYSIS.md. Устные дополнительные семейства не расширяют эту сравнительную тройку без согласования.

## Сравнительная таблица

Факты отмечены **Ф**, инженерные оценки — **О**. Сложность относительная для этого проекта и текущего набора компонентов, а не универсальная характеристика стратегии.

| Критерий | Spot–perpetual basis | Perpetual–perpetual funding arbitrage | Tau-Reset liquidity management |
|---|---|---|---|
| Реальные данные | **Ф:** отдельные Binance spot/perp/funding BTC/ETH доступны; старые BTC окна тоже. Lending пока блокирован | **Ф:** Binance и HL funding доступны; HL 1h candles старого окна пусты, последние доступны | **Ф:** loaders есть; Graph key не использован; архивные eth_call проверенного public RPC требуют токена |
| Готовый baseline | **Ф:** BasisTradingStrategy/HyperliquidBasis есть, но пример с одной ценой и venue proxy | **Ф:** готового dual-perp runner в strategies не найдено; есть компоненты perps/loaders | **Ф:** TauResetStrategy + FixedRangeLiquidityProvision; V2HoldStrategy и B&H есть в quick_start.ipynb; общего Tau/V2/V3/B&H runner ещё нет |
| Математическая модель | **О:** средняя — cash flows, delta, funding, drift плеча, margin | **О:** средняя–высокая — две маржи, funding clocks, contracts/quotes, capital transfers | **О:** высокая — CLMM, ticks/liquidity, fee accrual, token inventory, gas |
| Реализация | **О:** средняя; основной оркестратор есть, observations и benchmarks требуют работы | **О:** высокая; нужен двухногий orchestration и venue-correct риск | **О:** высокая; код reset готов, но dataset/fees/baselines/costs трудоёмки |
| Самостоятельный анализ пользователем | **О:** удобен: понятные временные ряды и cash-flow decomposition | **О:** широкие возможности сравнивать две площадки, после сложной синхронизации | **О:** содержателен, но требует предварительного объяснения tick/fees/inventory и качества pool fields |
| Разнообразие рыночных признаков | **Ф/О:** funding, basis, OHLCV; mark/index и OI/depth требуют дополнительных loaders/доступа | **Ф/О:** два набора funding/price/volume/premium; многолетняя доступность всех признаков не подтверждена | **Ф/О:** price/tick, TVL, liquidity, volume, feeGrowth, gas; native event detail зависит от API |
| Содержательные эксперименты | **О:** достаточно возможностей измерять performance, риск, costs и устойчивость; конкретные идеи остаются пользователю | **О:** достаточно, если оба venue feeds и cash flows сопоставимы; иначе сравнение некорректно | **О:** достаточно и много официальных benchmark; точность fee model может доминировать над исследовательским эффектом |
| Воспроизводимость | **О:** выше после snapshot REST/archives; lending и venue mismatch остаются условиями | **О:** средняя — нужно заморозить rolling HL историю и спецификации площадок | **О:** средняя–низкая до фиксации Graph deployment/raw data и механики fees; после этого достижима |
| Основные риски | **Ф/О:** close-at-open leakage, одна цена в примере, funding join, proxy liquidation, lending 403 | **Ф/О:** candle retention, несовпадение clocks/quotes, ликвидация отдельной ноги, нет готового runner | **Ф/О:** pseudo-hourly Ethereum loader, intrabar crossing, pool price/decimals, gas defaults, Graph credentials |
| До 11.12.2026 | **О:** условно реалистично при скором устранении lending/данных и ограниченном согласованном scope | **О:** напряжённо; дополнительный orchestration/venue model оставляет меньше времени исследователю | **О:** напряжённо без быстрого доступа к нативным данным и готового общего V2/V3 окна |

Время пользователя на самостоятельный EDA, формулирование гипотезы и защиту нельзя исключать из оценки реализуемости. Ни высокая доходность, ни положительная гипотеза не оценивались.

## Basis Trading: что воспроизводится и чего не хватает

| Baseline | Готовый компонент и путь от `vendor/fractal-defi` | Недостающая работа | Данные и технический риск | Оценка усилий после доступа к данным |
|---|---|---|---|---|
| Исходный spot–perp | `fractal/strategies/basis_trading_strategy.py`, `hyperliquid_basis.py`; `examples/basis/backtest.py` | Две реальные price series, корректная привязка funding и execution, настройки fees/leverage, вход/выход и контроль начального NAV | Spot/perp одной базы, funding, mark/спецификации, fees; пример использует одну цену и proxy venue | 0.5–1.5 инженерных дня |
| Lending / risk-neutral yield | SimpleLendingEntity, AaveEntity; `examples/quick_start/quick_start.py` показывает механизм | Исторический supply-rate feed, правила депозита/withdrawal и конвенция APY; константные 5% из quick start не годятся | Supply APY того же окна/валюты, gas при применимости; Aave API 403, Graph/альтернативы ещё не обеспечены | 0.5–1 день **после** разблокировки данных |
| Fixed static leverage, no rebalance | Spot/perp entities уже есть | Однократная капитализация и открытие сопоставимого исходного плеча, далее без ребалансировок; сохранить funding/liquidation и выход | Те же серии, капитал, fees, funding calendar; плечо затем дрейфует | 0.25–0.75 дня |
| Исходный perp–perp | BasePerpEntity/SimplePerpEntity/HyperliquidEntity | Два perp slots, спецификация другой площадки, отдельные collateral pools, начальное финансирование и выход | Два mark/price feeds, rates, units, quotes, fees, margin; воспроизведение Binance риска через HL entity без оговорки недопустимо | 1–2.5 дня плюс dataset |

Эти оценки не результаты реализации и не гарантированный календарь. Для perp–perp PDF относится к Basis Trading, поэтому lending и static-no-rebalance также нужны. Сравнение с опубликованной стратегией добавляется при выборе конкретного источника; техническая готовность baseline этой статьи до выбора источника не доказана.

Проверенные ограничения текущего backtesting:

- HyperliquidEntity моделирует isolated market, MMR = 1/(2×max_leverage), single-tier; не полный движок всех реальных margin tiers, cross-margin/ADL/insurance/частичных liquidations.
- Цена наблюдения определяет mark-to-market, funding и liquidation; intrabar highs/lows автоматически не проигрываются.
- События funding начисляются до `predict` текущего шага. Нужно сохранить это при alignment; сигнал не должен знать будущий платёж до его доступности.
- Fixed per-notional fees не воспроизводят реальную глубину, spread и execution latency. Отдельных end-to-end исторических benchmark в Phase 0 не запускалось.

## Tau-Reset: обязательные сравнения

| Baseline | Готовое | Недостающие компоненты | Необходимые данные / риск | Оценка усилий после доступа к данным |
|---|---|---|---|---|
| Исходный Tau-Reset | `fractal/strategies/tau_reset_strategy.py` | Честный Observation builder, gas/slippage/fee tier/notional_side wiring, единый старт с benchmark, верификация price range/fees | Native V3 pool history; штатный пример использует pseudo-hourly pool data и Binance futures price | 0.75–1.5 дня |
| Buy & hold | `SimpleSpotExchange`; отдельная B&H 50/50 кривая в `examples/quick_start/quick_start.ipynb`, ячейка 27 | Адаптировать готовую кривую к единому benchmark runner, начальному составу токенов и fees входа/выхода | Та же пара и цена; LP.hodl_value с накопленным cash не подменяет независимый B&H | 0.25–0.5 дня |
| Uniswap V2 pool | `fractal/core/entities/protocols/uniswap_v2_lp.py`; `fractal/loaders/thegraph/uniswap_v2/uniswap_v2_pool.py`; **V2HoldStrategy в quick_start.ipynb**, раздел 4 | Переиспользовать notebook-код; унифицировать старт, единицы, LP supply и fee convention | V2 reserves/TVL, volume, totalSupply и цена; исправить futures proxy, который notebook называет spot; нужен Graph key | 0.5–1 день |
| Uniswap V3 passive | `fractal/strategies/fixed_range_liquidity_provision.py` | Заранее заданный range, общий token inventory, одинаковые cost/data rules | Тот же V3 pool и окно; отсутствие движения range не отменяет fees/gas/IL | 0.25–0.75 дня |
| Baseline исходной публикации | Зависит от выбранной работы | Выяснить точный reset/τ, assumptions, период и reference results | Конкретная paper implementation может отличаться от TAU в bucket текущего кода | Не оценено до выбора источника |

У Tau-Reset больше обязательных benchmark. Трудоёмкость создания нативного dataset (особенно swaps/ticks/archive RPC) **не включена** в маленькие оценки runner: она может превысить оставшийся срок. Проверка одного fee model на статических позициях не подтверждает точность динамического reset в каждом рынке.

**Уточнение 06.12 после отдельного чтения README:** V2/B&H примеры в notebook ранее были упущены. Это уменьшает объём кода, который потребуется писать заново, но не закрывает доступ к данным, единый протокол и замечания к price feed. Оценки времени выше оставлены как предварительные оценки интеграции и проверки, а не разработки с нуля. Notebook не запускался на исторических данных.

## Условия реализуемости и неизвестное

На 06.12 остаётся около пяти календарных дней до указанной даты. Следующие диапазоны — **субъективная инженерная оценка**, не календарное обязательство; задачи перекрываются, а ожидание ключей/согласований не ограничено:

- Spot–perp: примерно 2–3.5 дня технической работы с данными, baseline и проверками; затем время на пользовательский EDA, утверждение модели, итоговые эксперименты и оформление.
- Perp–perp: примерно 3–5 технических дней; риск не оставить времени на научную часть выше.
- Tau-Reset: примерно 3–5+ технических дней при доступном native dataset; без него срок не оценивается надёжно.

Это сравнение технической готовности, а не выбор стратегии и не предпочтение исследовательской идеи. Даже для наиболее готового компонента весь проект до дедлайна не гарантирован.

Для следующего согласованного шага необходимы: выбор пользователем семейства и явное разрешение Phase 1; доступ к семинару для сверки требований. Внутри Phase 1 Codex сможет самостоятельно подготовить короткий data-coverage отчёт, диагностический baseline и технические инструменты. Научные гипотезы и критерии эксперимента останутся решениями пользователя до любых масштабных прогонов.
