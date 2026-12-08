# DeFi Strategy Research Project

## General information

Учебный финальный проект по курсу DeFi.

Deadline: 11.12.2026.

Формат сдачи: GitHub-репозиторий со всеми артефактами
исследования и итоговым whitepaper в PDF.

Проект является частью экзамена.

## Objective

Разработать воспроизводимое исследование DeFi-стратегии:

1. Выбрать существующую базовую стратегию.
2. Изучить ее математическую модель.
3. Получить реальные исторические данные.
4. Провести исследовательский анализ данных.
5. Сформулировать гипотезу улучшения.
6. Формализовать предлагаемую модификацию.
7. Реализовать стратегию с использованием fractal-defi.
8. Провести калибровку и бэктестинг.
9. Сравнить результаты с baseline.
10. Проанализировать доходность и риски.
11. Подготовить итоговый whitepaper.

Положительный результат гипотезы не является
обязательным. Отрицательный результат допустим,
если он корректно получен и объяснен.

## Strategy options

Основные варианты из официального задания:

### Option A. Basis Trading

- Spot-perpetual basis trading.
- Perpetual-perpetual funding rate arbitrage.

### Option B. Tau-Reset Liquidity Management

Управление диапазонами концентрированной
ликвидности в AMM, например Uniswap V3.

### Other options

Другие семейства стратегий, обсуждавшиеся
на семинаре, необходимо предварительно уточнить
у преподавателя.

Собственная стратегия требует согласования.

## Mandatory requirements

- Problem statement.
- Formal mathematical or algorithmic description.
- Data description.
- Strategy improvement.
- Parameter calibration.
- Backtesting protocol.
- Implementation using fractal-defi.
- Baseline comparison.
- Performance and risk metrics.
- References.
- Full LLM transcripts.

## Baselines

Для Basis Trading:

- Исходная стратегия.
- Risk-neutral yield through lending protocols.
- Fixed static leverage without rebalancing.

Для Tau-Reset:

- Исходная стратегия.
- Buy and hold.
- Uniswap V2 pool.
- Uniswap V3 passive liquidity management.

Если используется стратегия из существующей работы,
необходимо учитывать результаты этой работы
в качестве baseline.

## Metrics

Основные рассматриваемые метрики:

- Net PnL.
- Annualized return.
- Sharpe ratio.
- Maximum drawdown.
- Turnover.
- Fees.
- Transaction costs.

Дополнительные метрики определяются после
выбора стратегии.

## Deliverables

- Reproducible GitHub repository.
- Python source code.
- Historical data or reproducible data loading scripts.
- Research notebooks.
- Experiment configurations.
- Backtest results.
- Tables and figures.
- README with reproduction instructions.
- Whitepaper PDF, maximum 4–5 content pages.
- Full LLM transcripts.

## Additional points

+1: Verified pull request to fractal-defi.
+2: Significant contribution to fractal-defi.
+3: Approved custom DeFi strategy.

Дополнительные баллы не являются приоритетом
до завершения обязательной части проекта.

## Roles

### User

- Самостоятельный исследовательский анализ данных.
- Поиск закономерностей.
- Формулирование гипотез.
- Принятие научных решений.
- Интерпретация результатов.
- Защита проекта.

### ChatGPT

- Научное консультирование.
- Изучение литературы.
- Формализация гипотез.
- Математическое моделирование.
- Подготовка технических заданий.
- Анализ результатов.
- Подготовка whitepaper.

### Codex

- Техническая реализация проекта.
- Получение и обработка данных.
- Исследовательские ноутбуки.
- Реализация baseline и модифицированной стратегии.
- Тестирование.
- Калибровка.
- Бэктестинг.
- Визуализация.
- Воспроизводимость.
- Техническая документация.

## Main resources

https://github.com/Logarithm-Labs/fractal-defi

https://app.uniswap.org/whitepaper-v3.pdf

https://arxiv.org/abs/2605.05089

https://arxiv.org/html/2106.12033v5

https://arxiv.org/abs/2505.15338

## Advanced resources

https://panoptic.xyz/research

https://github.com/yield-basis/yb-paper/blob/master/leveraged-liquidity-paper.pdf

https://arxiv.org/abs/2601.14005

https://arxiv.org/abs/2608.24206

https://arxiv.org/abs/2603.01344

https://arxiv.org/html/2411.12375v2

## Current research decisions

Selected strategy: Spot-Perpetual Basis Trading, BTCUSDT Binance + Aave V3 Ethereum USDT.

Research hypotheses: lagged funding/lending allocation and volatility-constrained leverage; docs/HYPOTHESES.md.

Mathematical model: MODEL.md. Пользователь разрешил научные решения и все переходы 08.12.2026.

Data sources: Binance public REST; Aave native Ethereum archive state; Etherscan V2 block lookup.

Historical period: 2023-02–2025-12; EDA2023, calibration2024, test2025.

Расширение V2 сохраняет V1 и проверяет H4–H8 на отдельном интервале
02.01–01.12.2026 UTC. В исследовании V2 год 2025 используется для post-hoc
аудита совпадения H1, H2 и Lending. См. [протокол V2](docs/EXTENSION_PROTOCOL.md)
и [итог](results/extension/SUMMARY.md).
