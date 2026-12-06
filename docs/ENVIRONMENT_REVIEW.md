# Python и зависимости fractal-defi

**Дополнение 06.12.2026 (проверка lending access по отдельному поручению):** в существующий `.venv-phase0` добавлены только `eth-hash==0.7.1` и `pycryptodome==3.24.1` для Keccak event signature и RPC selectors; lock обновлён до **111 pins**, `pip check` пройден. Остальные версии не менялись. Ниже сохранён первоначальный аудит 109 pins и его исторические результаты; они не пересчитаны для 111 пакетов. Текущие pins отдельно проверены в `docs/evidence/lending_access_checks.json`. Подробности: [LENDING_DATA_ACCESS.md](LENDING_DATA_ACCESS.md). Phase 1 не начата.

Проверено 06.12.2026 в рамках Phase 0. Источник: [setup.py закреплённого commit](https://github.com/Logarithm-Labs/fractal-defi/blob/5a2812054f9fba669c6c829f9d8b4b9ed7cc0586/setup.py), `requirements.txt`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, requirements примеров и Dockerfile; все пути ниже относительны `vendor/fractal-defi`. Пакет `1.4.0`, commit `5a2812054f9fba669c6c829f9d8b4b9ed7cc0586`.

**Факты, проверенные offline:** AST установочных файлов, metadata установленного пакета, все 109 записей текущего freeze и `pip check`. Новая установка, cross-version resolver и бэктесты не проводились. Полные результаты: [evidence/dependency_audit.json](evidence/dependency_audit.json).

## Python: заявленный диапазон и проверенная среда

`setup.py` и installed metadata совпадают: **Python >=3.10,<3.14**, то есть 3.10–3.13. Python 3.9 и 3.14 исключены metadata самого fractal-defi.

**Фактически использовано:** CPython **3.12.14**, Windows **win-amd64**, изолированное `.venv-phase0`; sys.prefix отличается от sys.base_prefix. `python`/`py` из PATH в исходной среде недоступны, поэтому воспроизводимые команды используют явный путь к интерпретатору и `./.venv-phase0/Scripts/python.exe`.

Upstream CI **настроен** на Ubuntu core tests с 3.10, 3.11, 3.12, 3.13 и wheel smoke на 3.10/3.13. Это проверка workflow-файла, а не утверждение, что нами запущены эти четыре среды или проверены их актуальные GitHub run results. Здесь выполнены только ранее описанные проверки на 3.12.14.

**Важное различие:** диапазон пакета не означает, что нынешний freeze можно установить на любую из этих версий. Он был разрешён pip именно для 3.12/Windows.

## Обязательные runtime dependencies

| Пакет | Ограничение upstream | Установлено | Requires-Python установленной версии | Назначение |
|---|---|---|---|---|
| mlflow | >=3.17.2 | 3.18.0 | >=3.10 | Experiment tracking и artifacts |
| pandas | >=2.3.3 | 3.1.2 | >=3.11 | Истории, joins, таблицы и метрики |
| numpy | >=2.2.6 | 2.5.5 | >=3.12 | Численные вычисления |
| loguru | >=0.7.3 | 0.8.0 | >=3.5 | Логирование |
| requests | >=2.34.2 | 2.34.2 | >=3.10 | HTTP transport loaders |
| scikit-learn | >=1.7.2 | 1.9.1 | >=3.11 | ParameterGrid и вспомогательные средства |

Все шесть установленных версий удовлетворяют source constraints и текущему Python. Runtime Requires-Dist установленного пакета совпадает с `setup.py`. **Верхних границ у этих шести зависимостей нет**: `pip install .` в другой момент или на другом Python может разрешить иной набор, включая другие major versions. Успешные текущие проверки не сертифицируют все комбинации >= upstream floors.

MLflow — обязательная зависимость пакета даже для простого локального бэктеста. **Работающий MLflow server, Docker и AWS credentials при этом не требуются** для BaseStrategy.run; нужны только для соответствующих сценариев tracking. В текущий freeze входят транзитивные пакеты MLflow и диагностические PDF/test tools, поэтому 109 строк — размер всей среды Phase 0, а не список 109 прямых требований fractal-defi.

## Extras и требования разработчика

`pip install "... [test]"` добавляет к runtime только **pytest>=9.2.0** и **pytest-timeout>=2.4.0**. Для локального source правильная форма аргумента — `"./vendor/fractal-defi[test]"`, для уже выбранной версии из index — `"fractal-defi[test]==1.4.0"`; это пояснение синтаксиса, не новый выполненный install.

`[dev]` добавляет:

| Группа | Зависимости и минимумы |
|---|---|
| Тесты | pytest 9.2.0, pytest-timeout 2.4.0, pytest-cov 7.1.0, pytest-benchmark 5.3.0 |
| Profiling | snakeviz 2.2.2 |
| Стиль | pylint 4.1.3, ruff 0.17.3, pre-commit 4.6.2 |
| Документация | sphinx 8.1.3, sphinx-rtd-theme 3.1.0 |
| Сборка/релизы | build 1.6.1, twine 7.0.0 |

Все числа в таблице `[dev]` — **нижние границы >=**, не exact pins. Полный `[dev]` здесь не устанавливался: для выполненных проверок установлены pytest/timeout; Sphinx отсутствует. `requirements.txt` содержит **runtime + dev**, а не минимальные зависимости пользователя. Их совпадение с двумя списками setup.py проверено автоматически. `.pre-commit-config.yaml` повторяет runtime floors для pylint environments, ruff hook имеет свой pinned rev; это не полный lock остальных зависимостей.

Jupyter/ipykernel не входят в эти два extras. `ipykernel` в диагностической среде отсутствует; интерактивное выполнение `.ipynb` потребует отдельного notebook environment после разрешения следующей фазы. Наличие notebook-файла не означает готовность Jupyter.

## Примеры имеют дополнительные зависимости

| Пример / источник | Что требуется сверх основного runtime | Фактический статус Phase 0 |
|---|---|---|
| `examples/quick_start/quick_start.py` | Для offline lending-примера — только основной пакет | Уже запускался на 3.12.14, синтетика; matplotlib есть в среде, но это не прямое requirement fractal-defi |
| Basis / Tau-reset | Основной пакет; для Graph data — отдельный API key | Пример не требует отдельного SDK биржи для существующих REST loaders. Длинные stock backtests не выполнялись |
| `examples/dex_replication_backtest/requirements.txt` | fractal-defi>=1.4.0, **web3>=7.0.0**, matplotlib>=3.8 | web3 отсутствует; on-chain replication example не готов к запуску одним basic install |
| `examples/ml_funding_rate_forecasting/requirements.txt` | scipy>=1.14, statsmodels>=0.14.4, catboost>=1.2.8, hdbscan>=0.8.40, tqdm>=4.67.1; fractal>=1.3.1 | Дополнительные ML-пакеты не устанавливались; это не необходимый baseline для трёх направлений |
| `examples/agentic_trader/requirements.txt` | openai-agents==0.24.0, dash==4.4.1; fractal>=1.3.0 | Не относится к текущему выбранному объёму разведки, не устанавливалось/не запускалось |

API keys относятся к доступу к данным, а не к Python installation. Их статус описан в DATA_AVAILABILITY.md; установка web3 или другого SDK сама по себе не предоставляет архивный RPC или Graph access.

## Platform, build и внешний инструментарий

- У самого fractal wheel tag — `py3-none-any`. У установленных NumPy, SciPy и pywin32 — **cp312-cp312-win_amd64**. Текущие binary artifacts относятся к CPython 3.12/64-bit Windows. Наличие source-level OS-independent classifier не делает всю среду платформонезависимой.
- Source содержит `setup.py`, но **не содержит pyproject.toml**. В исходной успешной установке pip запустил isolated build, что отражено в install.log. В рабочем venv сейчас pip **25.0.1**, setuptools/wheel не установлены как отдельные distributions; это не опровергает успешную сборку — build dependencies были временными изолированными.
- Версии transient build dependencies не сохранены в runtime freeze. Поэтому rebuild wheel с теми же runtime pins не обязан совпадать побайтно. В evidence есть SHA256 ранее собранного fractal wheel и 112 source-file hashes; отдельного versioned wheelhouse не создавали.
- `Makefile` учитывает Windows `Scripts`, но default `PYTHON=python3`, ряд targets и smoke scripts используют GNU make/Bash/POSIX utilities. Для уже выполненных проверок использованы прямые PowerShell/Python команды; Make/Bash не являются обязательными компонентами основного Python API.
- Docker нужен только для отдельного MLflow harness. Его Dockerfile использует **python:3.11-slim, mlflow==2.14.1, sqlalchemy<2.1**, тогда как текущий клиент MLflow — 3.18.0. Это наблюдаемое расхождение client/server versions, **не доказанная несовместимость**: Docker end-to-end harness нами не запускался. Его отдельное server environment нельзя включать в тот же client lock как равные ограничения.
- Node.js/GitNexus относятся к вспомогательной разведке архитектуры, не к Python runtime fractal-defi. Их версии/изоляция описаны в ARCHITECTURE_MAP.md; они не нужны для использования BaseStrategy.

## Переносимость текущего lock

`requirements-phase0.lock.txt`: **109 pins**, все совпадают с текущим `pip freeze` по именам/версиям (локальный fractal file URL ранее нормализован до `fractal-defi==1.4.0`). `pip check` заново завершён с exit 0: No broken requirements found.

Offline сравнение Requires-Python **текущих pins**, не новые установки:

| Python | Разрешён metadata fractal | Сколько текущих pins отвергают версию через Requires-Python | Что это доказывает |
|---|---|---|---|
| 3.10.0 | Да | 25 | Этот freeze не годится как есть; другой допустимый resolver result не проверен |
| 3.11.0 | Да | 4 | NumPy, SciPy, contourpy, networkx текущих версий требуют >=3.12 |
| 3.12.14 | Да | 0 | Эта среда действительно установлена и ранее проверялась тестами |
| 3.13.0 | Да | 0 | Только metadata-фильтр пройден; wheels, resolution и runtime на 3.13 не проверены |
| 3.14.0 | Нет | 1 | Сам fractal исключает 3.14; остальные metadata не расширяют его поддержку |

Этот snapshot **не переносимый cross-platform/cross-Python lock**: нет environment markers для отдельных Windows-only pins и hashes артефактов. В нём также есть PDF-инструменты разведки; его не следует считать минимальным production/research environment. После разрешения Phase 1 можно отдельно зафиксировать среду конкретного исследования, переиспользуя уже проверенный Python 3.12; такое окружение сейчас не создавалось.

## Воспроизведение проверки

Из корня уже настроенного проекта:

```powershell
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/audit_dependencies.py
```

Скрипт не устанавливает пакеты и не выполняет trading code. Он сверяет source и package metadata, exact pins, Requires-Python, wheel tags, optional module presence и запускает pip check. Полную повторную установку/бэктесты не выполняли: runtime код и зависимости не менялись. Source vendor остался чистым.
