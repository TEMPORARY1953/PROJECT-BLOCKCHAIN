# Spot-Perpetual Basis Trading

Расширенное исследование BTCUSDT Binance и Aave V3 Ethereum USDT. Модели обучены на 2023, параметры выбраны по 2024, 2025 использован для post-hoc диагностики. Независимый интервал V2 охватывает январь–ноябрь 2026 года. Проект проверяет асимметричное и частичное восстановление плеча, эмпирический маржинальный барьер, прогноз funding и разделение горизонтов.

- [Итоговый whitepaper V2](output/pdf/whitepaper-v2.pdf) и [результаты V2](results/extension/SUMMARY.md).
- [Выполненный notebook](notebooks/extension.ipynb), [протокол и гипотезы](docs/EXTENSION_PROTOCOL.md), [модель](MODEL.md), [подготовка к защите](DEFENSE.md).
- [Часовые данные и контрольные суммы](results/data/extension_manifest.json), [параметры перед holdout](configs/extension_frozen.json).
- V1 сохранена на локальном Git checkpoint `4e7907c`. [Whitepaper V1](output/pdf/whitepaper.pdf), [результаты V1](results/SUMMARY.md), [ноутбук V1](notebooks/research.ipynb).

## Воспроизведение V2

С чистого окружения выполните `scripts/bootstrap.ps1`. Затем запустите команды из корня проекта в подготовленной среде. Два portable snapshots в `results/data/` позволяют пересчитать результаты без внешних API и учётных данных. Калибровка проверяет совпадение с сохранённым lock.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
powershell -ExecutionPolicy Bypass -File scripts/reproduce_extension.ps1
```

Для повторной загрузки источников выполните `fetch_extension.py binance`, `fetch_extension.py aave` и `prepare_extension_data.py`. Aave требует локальной настройки бесплатного Etherscan block lookup, описанной в [данных](data/README.md). Исторические команды V1 ниже.

## Исходное исследование V1

Финальный учебный проект DeFi. Воспроизводимое исследование long BTC spot /
short BTCUSDT perpetual Binance с альтернативным размещением USDT в Aave V3 Ethereum.
Реальные данные: февраль 2023–декабрь 2025. EDA2023, calibration2024, test2025.
Все решения и параметры документированы; положительный результат не предполагается.

Основные материалы:

- [Whitepaper, PDF, до 5 содержательных страниц](output/pdf/whitepaper.pdf).
- [Фактические результаты](results/SUMMARY.md), [таблица метрик](results/test_metrics.csv).
- [Объяснение и подготовка к защите](DEFENSE.md), [математическая модель](MODEL.md).
- [Выполненный notebook](notebooks/research.ipynb), [гипотезы](docs/HYPOTHESES.md).
- [Аудит официальных требований](docs/SUBMISSION_CHECKLIST.md), [машинные проверки](results/final_audit.json).
- [Источники и литературный baseline](docs/LITERATURE.md), [качество данных](results/data_quality.json).

## Быстрое воспроизведение

Проверяемая среда: Windows x64, CPython3.12.14. Python пакеты закреплены
в requirements.lock.txt; upstream fractal-defi1.4.0, commit
`5a2812054f9fba669c6c829f9d8b4b9ed7cc0586`. Bootstrap создаёт отдельную .venv
и устанавливает upstream отдельно от exact pins. Глобальные Jupyter kernels
не устанавливаются. Доступ к платным API не нужен.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
powershell -ExecutionPolicy Bypass -File scripts/reproduce.ps1
```

В существующей исследовательской среде:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/reproduce.ps1 -Python './.venv-phase0/Scripts/python.exe'
```

Последовательные команды (из корня, Python активного venv):

```powershell
python scripts/restore_data.py
python -m pytest tests -q
python scripts/research.py eda
python scripts/research.py calibrate
python scripts/research.py test
python scripts/make_deliverables.py
python scripts/run_notebook.py
python scripts/audit_submission.py
```

Replay работает офлайн по release snapshot с SHA256, без ключей. Повторный запуск
перезаписывает только производные результаты/графики/frozen.json по неизменному
протоколу; timestamp lock обновляется, стратегия/сетка не меняются.
Визуальный просмотр пересозданного PDF проводится отдельно от автоматического аудита.
Генератор PDF использует системные Arial/Arial Bold в C:/Windows/Fonts.
Linux/macOS и другие Python версии этим lock не проверены (есть Windows pins).

## Повторное получение данных

```powershell
python scripts/fetch_data.py binance-rest
python scripts/fetch_data.py aave
python scripts/research.py build
```

Binance: публичный market-data REST, без trading API/учётной записи. Крупные ZIP
в этой среде зависали при чтении, поэтому используется эквивалентный REST fallback.
Aave: `getReserveNormalizedIncome` и `getReserveData(USDT)` на архивных Ethereum
блоках, выбранных EtherscanV2 по 00:00 UTC. Ранее существующий ключ читается в память
из ../HW5/.env, не копируется и не выводится; без этого локального файла для свежей
загрузки нужен собственный бесплатный Etherscan key. Для replay он не требуется.
Raw загрузка занимает десятки минут и возобновляется по сохранённым дням/месяцам.
Схема, timestamps, единицы и ограничения: [data/README.md](data/README.md).

## Устройство и эксперимент

`src/basis_project/data.py` проверяет coverage, дубликаты, OHLC, UTC, settlement
calendar, единицы ray и отсутствие неполных рядов. Единственный missing spot quote
24.03.2023 отмечен stale, сделки в нём запрещены. Нет интерполяции mark/perp/funding.
Сигналы используют только прошедшие данные: funding lag1h, Aave APR lag1d.

`src/basis_project/engine.py` переиспользует fractal `BaseStrategy.step`,
`BasisTradingStrategy`, `SimpleSpotExchange`, `SimplePerpEntity`,
`SimpleLendingEntity`, `Action` и `ExecutionLedger`. Адаптеры добавляют отдельные
trade/mark prices, intrabar margin и политику переключения. Собственный движок
бэктестинга не заменяет библиотеку.

Сравнения: исходное управление плечом, matched original с тем же target,
неизменное начальное q без ребалансировки, Aave lending, carry gate (H1),
carry gate с volatility target (H2). Capital100000USDT; spotfee10bps,
perpfee5bps, slippage2bps/сторону, фиксированный gas10USDT/перевод.
Начальное hedge leverage≤10, maintenance1%; liquidation - полное списание
изолированной маржи, закрытие spot и запрет перезапуска. Terminal costs включены.

Grid39 конфигураций на 2024; J=CAGR-2|MDD| при 0liquidation. Winner и параметры
фиксируются до теста в configs/frozen.json. Test2025 не участвует в отборе.
Sensitivity (costs/MMR/gas), рыночные режимы и block bootstrap - описательный анализ.
Полный набор вариантов и проигравшие гипотезы сохраняются.

## Ограничения и сдача

Один актив и один test год; исторические fee/margin tiers, order book и задержки
переводов не восстановлены. Gas и slippage - явно заданные допущения. Реальная
DeFi составляющая - Aave; spot/perp исполнение - Binance, а не permissionless DEX.
Не моделируются USDT depeg, CEX/protocol default, ADL и withdrawal failures.
Lending «risk-neutral» в терминах задания не означает отсутствие этих рисков.
Цифры исходной статьи приведены отдельно и не объявлены нашими результатами.

Доступная полная история сообщений сохранена в llm_transcripts. Внешние ChatGPT
чаты, использованные в проекте/HW5, нужно приложить вручную; точный список
недоступных диалогов в llm_transcripts/README.md. Текущая сессия дополняется
после её завершения. Это оставшаяся граница полноты требования преподавателя.

Git-история содержит ранее описанные локальные пути/IP; она не переписывалась.
Публикация/push/LMS submission не выполнялись и не разрешены текущей задачей.
Перед открытой публикацией см. docs/REPOSITORY_PRIVACY.md. Для сдачи следует
передать преподавателю репозиторий/архив с полными диалогами и PDF.
Следующий этап пользователя - изучить DEFENSE.md, добавить внешние чаты и сдать.

Продолжение работы из новой сессии: PLAN.md, PROGRESS.md, DECISIONS.md и
results/final_audit.json. Синтетические данные находятся только в tests/.

## Итог независимого теста

2025, после издержек: original3.49%, static4.02%, lending/carry/vol4.13%.
Carry/vol весь год выбирают Aave: улучшения доходности самого basis не выявлено;
95% bootstrap-интервал разницы с original включает0. На2024 original также
лучше модификаций по заранее заданному критерию. Все результаты сохранены.
Чистое воспроизведение:19тестов, все машинные проверки пройдены, метрики совпадают.
Нулевой Aave индекс до14.02.2023 явно отмечен как недоступность; доход определён
с15.02.2023, эти дни не используются в lending EDA/calibration/test.
