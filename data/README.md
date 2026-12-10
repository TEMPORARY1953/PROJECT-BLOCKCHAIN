# Исследовательские данные

## Снимок 2023–2025 годов

Уточнение финального аудита: первые 13 Aave snapshots имеют нулевой индекс.
Первый положительный индекс - 14.02.2023, первый определённый daily return -
15.02.2023. Переход 0→положительный индекс не является бесконечной доходностью.
Такие returns сохраняются NaN, недоступные APR исключены из EDA; симуляция на
недоступном участке запрещена. Все calibration/test timestamps доступны.

Binance BTCUSDT spot / linear perpetual / mark hourly, funding events;
Aave V3 Ethereum USDT daily normalized income и native liquidity APR.
Период: 01.02.2023–01.01.2026 UTC. Все наблюдения реальные, кроме явно
отмеченной stale valuation одного пропущенного spot-бара (сделки запрещены).

Для офлайн-воспроизведения release snapshot хранится в results/data/:
hourly.csv.gz, aave_daily.csv, manifest.json. Проверка SHA256 обязательна;
`python scripts/restore_data.py` восстанавливает локальный Parquet.
API-ключ для повторения бэктестов не требуется.

Полная повторная загрузка: `python scripts/fetch_data.py binance-rest`,
`python scripts/fetch_data.py aave`, `python scripts/research.py build`.
Raw API responses сохраняются в игнорируемом data/raw; каждый Aave-day имеет
номер/хеш блока, reserve и pool, timestamp и фактический ray index.
Manifest release содержит raw SHA256. Ключ Etherscan читается только из
../HW5/.env, не копируется и отправляется только api.etherscan.io.
RPC - публичный eth-mainnet.public.blastapi.io; все вызовы read-only.

В Binance2023 часть funding rows не содержит markPrice: для учета той части
EDA используется prior hourly mark close как явно ограниченная proxy, ставка
funding не меняется. На calibration2024 и test2025 actual event marks полные.
Сами исторические бэктесты не используют отсутствующие settlement marks.

UTC timestamps исходных klines обозначают open. В исследовании index сдвинут
на 1 час до close availability. Funding settlement offsets в миллисекундах
округлены вниз до nominal hour после проверки <2 секунд. Доход Aave - native
daily index ratio, не равномерно распределённый daily APY. Полный index return
виден только accounting слою в момент завершения суток; сигналы lagged.

USDT - единица учёта, $1 и отсутствие depeg не являются проверенной рыночной
гарантией. Incentives, quote conversion и yield на CEX margin не начисляются.
См. results/data_quality.json, MODEL.md и docs/LITERATURE.md.

## Расширение V2

В `results/data/extension_hourly.csv.gz` находятся почасовые наблюдения 2026. Снимки `extension_aave_daily.csv` включают block ID, timestamp, hash, целочисленный normalized income и APR в ray (1e27). `extension_manifest.json` фиксирует хеши release-файлов, источники и покрытие. Spot/mark/perp бар с началом t привязан к торговому close в t+1h. Funding из REST приведён к номинальной часовой границе с обязательной проверкой смещения менее 2 секунд. Терминальный settlement учитывается до оценки закрытия. Исполнение и учёт такого settlement идеализируют порядок событий в пределах нескольких миллисекунд после конца бара.

Для офлайн-пересчёта V2 достаточно сохранённых снимков за 2023–2025 и 2026 годы. Если нужны исходные данные 2026 года, выполните из корня проекта в подготовленной среде PowerShell:

```powershell
& ./.venv/Scripts/python.exe scripts/fetch_extension.py binance
& ./.venv/Scripts/python.exe scripts/fetch_extension.py aave
& ./.venv/Scripts/python.exe scripts/prepare_extension_data.py
```

Загрузчик использует бесплатный Binance REST, архивные вызовы Ethereum на чтение и отдельный каталог `data/raw_extension/`. Для поиска блоков Aave задайте бесплатный `ETHERSCAN_API_KEY` локально в `../HW5/.env`. Сборка использует также сохранённый снимок 2023–2025 годов и обновляет снимок и манифест 2026 года в `results/data/`. Для восстановления исторических снимков из исходных источников используйте отдельную копию проекта.
