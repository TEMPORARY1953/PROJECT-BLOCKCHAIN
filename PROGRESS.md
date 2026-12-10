# Ход работы

## 2026-12-06 — Phase 0: Technical reconnaissance

**Статус:** технические задачи разведки выполнены; сверка семинара остаётся незавершённой из-за отсутствия источника. Следующая фаза не начата. Стратегия, гипотеза и математическая модель не выбраны.

### Сделано и подтверждено

1. Прочитаны AGENTS/PROJECT/PLAN и две страницы официального PDF; выполнены текстовое извлечение и визуальная проверка обеих страниц. Обязательные требования и бонусы отделены от дополнительных локальных правил.
2. Клонирован официальный fractal-defi в `vendor/fractal-defi`. Закреплён commit `5a2812054f9fba669c6c829f9d8b4b9ed7cc0586`, пакет `1.4.0`, upstream дата 03.12.2026. `git status --porcelain --untracked-files=no` пуст. **112 установленных Python-файлов пакета побайтно совпадают с checkout** по SHA256.
3. Изучены движок, метрики, grid/MLflow, стратегии, LP/perp/lending сущности и loaders. Определены недостающие benchmark runner, ограничения execution и качества примеров.
4. Создана изолированная диагностическая `.venv-phase0` с CPython 3.12.14; зафиксированы 109 строк freeze. `pip check` пройден. Это среда Phase 0, не начало реализации исследования.
5. Выполнены публичные микропробы API: цены и funding BTC/ETH Binance/Hyperliquid; несколько старых окон, checksum архива, metadata/gas RPC. Первый набор: 20 запросов и 29 154 байта ответов. Большие datasets/ZIP не скачивались; follow-up диагностировал отказ Aave и требования archive RPC.
6. Все 5 проверенных библиотечных loaders вернули непустые данные, UTC, сортированный уникальный индекс без NaN; чтение cache совпало. Проверка ограничена 01.12.2026 00:00–03:00 UTC, не доказывает полноту длинного периода.
7. Готовый `examples/quick_start/quick_start.py` выполнен offline на **синтетической** постоянной ставке. Он проверяет начисление/движок, не историческую доходность. Несовпадение с его closed-form: около `7.64e-11`.
8. Пройдены **170 upstream offline tests**, 2 RuntimeWarning в тестах вырожденных NAV/returns. Проверены basis rebalance, Tau-reset, funding order/liquidation, финансовые метрики, LP fees/gas. Live integration tests, калибровка и полноценные исторические бэктесты не запускались.
9. Проверены 17 правил `.gitignore` во временном локальном git-репозитории: venv/vendor/secrets/data игнорируются, notebooks/evidence/lock/transcripts сохраняются.
10. Сохранены полные доступные пользовательские/ассистентские сообщения текущего диалога, без пересказа. Экспорт сделан до окончания сессии; финальный ответ требует обновления экспорта. Внутренние инструкции, рассуждения и tool telemetry в пользовательскую историю не включены.

### Артефакты

- `docs/REQUIREMENTS_ANALYSIS.md` — требования и разделение ролей.
- `docs/FRACTAL_REVIEW.md` — архитектура, метрики, baseline, ограничения кода.
- `docs/DATA_AVAILABILITY.md` — данные, API, ключи, глубина, качество и малые проверки.
- `docs/STRATEGY_COMPARISON.md` — сравнительная таблица и **оценки** трудоёмкости/срока, без выбора стратегии.
- `docs/evidence/` — raw API-пробы, результаты loaders/tests, provenance и команды в `VALIDATION.md`.
- `.gitignore`, `requirements-phase0.lock.txt`, `scripts/phase0/` — техническая воспроизводимость разведки.
- `llm_transcripts/` — доступный диалог, metadata и правила финального экспорта.
- `PLAN.md` обновлён по фактическому выполнению; `DECISIONS.md` фиксирует только технические решения.

### Выполненные команды

Основные команды: `git clone --depth 1` (после TLS-ошибки с разовым `-c http.sslBackend=openssl`), `git rev-parse HEAD`, `python -m venv`, `pip install ./vendor/fractal-defi pypdf pymupdf pytest pytest-timeout`, `pip freeze`, `pip check`, `pdftoppm`, три API/loader скрипта и `run_validation.py` (quick start + выбранный pytest), `capture_evidence.py`, `export_session.py`. Полные воспроизводимые команды и exit codes: [docs/evidence/VALIDATION.md](docs/evidence/VALIDATION.md), [validation_runs.json](docs/evidence/validation_runs.json).

### Проблемы и ограничения

- Семинар не найден: его содержание, включая после 30:00, **не анализировалось**.
- Aave API: HTTP 403 Cloudflare на трёх вариантах запроса; historical lending baseline остаётся незакрытой зависимостью.
- The Graph: ключ не использовался, V2/V3 histories через gateway не подтверждены.
- Publicnode: исторические eth_call на V2/V3 требуют personal token; доступ к block metadata не означает доступ к archive state. Бесплатность/условия такого токена не выяснены, платные сервисы не использовались.
- HL старые 1h candles пусты при наличии funding; official retention 5000 свечей.
- Basis example использует одну futures цену для обеих ног и venue proxy. Ethereum Tau pool loaders Hour/Minute растягивают daily data. Эти примеры нельзя без исправления observation builders считать корректным baseline проекта.
- Vendor source не исправлялся; найденные ограничения подробно описаны, PR не создавался.
- Python не был в PATH; использован установленный runtime по абсолютному пути. Установка заняла несколько минут. В корне workspace нет `.git`; `git status` из корня пытался подниматься к недоступному home. Git операции проводились только в явных vendor/tmp репозиториях; пользовательский репозиторий не создавался и не публиковался.
- Метрики/fees финансовой стратегии на реальных данных здесь не оценивались. Длинные data-quality проверки не проводились.

### Что требуется от пользователя и что далее

Для завершения сверки требований нужен путь/ссылка на расшифровку семинара. Затем пользователь выбирает семейство и явно разрешает Phase 1. Предлагаемый следующий этап по существующему PLAN — Environment and baseline: реальные согласованные данные, их качество и воспроизведение исходного baseline. Автоматического перехода нет.

После финального ответа нужно обновить транскрипт этой сессии и сохранить полные отдельные диалоги ChatGPT, если они использовались. Это не заменяется PROGRESS/DECISIONS.

## 2026-12-06 — дополнение: README и документация fractal-defi

**Выполнено в Phase 0:** изучены README, ARCHITECTURE, CONTRIBUTING, relevant release notes, narrative Sphinx pages/config, docs об agent setup и profiling, DEX replication README и real-data раздел quick_start notebook. Структурный offline audit всех 114 RST-страниц нашёл 91 automodule, для каждого существует source file/package; проверенные toctree targets существуют. Это не полный Sphinx build и не проверка каждого docstring.

**Исправлены прежние выводы:**

- В quick_start.ipynb есть готовые V2HoldStrategy и B&H 50/50; раньше обзор их упустил. Для общего benchmark их нужно адаптировать; историческая часть не выполнялась. Notebook называет цену spot, но фактически использует Binance futures loader.
- FRED loader **без ключа**, через fredgraph.csv. Предыдущая отметка FRED key была ошибочной. Ряд Treasury yield не заменяет DeFi lending baseline.
- Корректное имя generic spot entity — `SimpleSpotExchange`, не SimpleSpotEntity.

**Ограничения документации:** старый SSH install recipe, отсутствующий путь quick_start в CONTRIBUTING, datetime.UTC в inline README при поддержке Python 3.10, ошибочное поле MLflowConfig.debug. Подробный DEX README ограничивает общий exact replication тезис: dilution bias, head-dependent reference window, approximate mint correction fallback и per-event tick crossing. Числа upstream не объявляются нашими результатами.

**Артефакты:** обновлены FRACTAL_REVIEW, DATA_AVAILABILITY, STRATEGY_COMPARISON, PLAN, PROGRESS, DECISIONS, VALIDATION; созданы `scripts/phase0/audit_documentation.py` и `docs/evidence/documentation_audit.json`. В .gitignore добавлены документированные runs/profiles и генерируемый quick_start_result.csv, расширены проверки capture_evidence.py.

**Команды/проверки:** `python -X utf8 scripts/phase0/audit_documentation.py` — exit 0; `python scripts/phase0/capture_evidence.py` — неизменённый vendor, 112 совпадающих source files, 20/20 ignore checks. Новые API-запросы, calibration и исторические backtests не выполнялись. Ранее пройденные 170 тестов не запускались повторно, так как изменены только отчёты и технический audit.

**Нерешённое и далее:** Sphinx отсутствует в диагностическом venv, HTML build не проводился; это не мешает чтению исходной документации. Источник семинара по-прежнему отсутствует. Решения о стратегии и Phase 1 остаются за пользователем. Экспорт диалога дополнен доступными сообщениями; финальный ответ снова потребует обновления snapshot.

## 2026-12-06 — углублённая проверка архитектуры

**Сделано:** разобраны слои loader → typed histories → Observation builder → strategy/entities → result/ledger, lifecycle конструктора и run, интерфейсы spot/perp/lending/pool, persistence и Launcher/MLflow. Создана `docs/ARCHITECTURE_MAP.md` с Mermaid-диаграммой, путями source, проверенными контрактами и пределами применимости. Обновлены FRACTAL_REVIEW, PLAN, DECISIONS и VALIDATION.

**Graph inspection:** использована инструкция GitNexus из vendor. В свежем clone runner/index отсутствовали. Bootstrap сначала отказал из-за записи registry/FTS extension вне workspace; причина найдена, registry перенесён поддерживаемым GITNEXUS_HOME в `tmp/`. Index-only успешно создал граф закреплённого commit: 451 file, 5961 nodes, 16677 edges, 395 flows. FTS недоступен; keyword query пустой с warning, точечные context step/execute работают. Execute context lower-bound, process walks ограничены; полнота graph не заявляется. Vendor tracked source clean, все 112 установленных files совпадают по hashes.

**Реальные технические запуски:** `scripts/phase0/probe_architecture.py` — 10 checks на явно синтетических fixtures и upstream test harness, без новой trading strategy/market dataset. Подтверждены порядок шага, lazy args, deepcopy snapshots, fresh Launcher entities, сохранение позиций при повторном run; обнаружены принимаемые duplicate/reversed timestamps, неатомарный transfer, duplicate storage rows, unimplemented SQL loader и отсутствие runtime numeric type enforcement dataclass.

`scripts/phase0/run_architecture_checks.py` выполнил graph list/status/query/context и 6 выбранных offline test files: **52 passed, 1 skipped, 5 warnings**, exit 0. Пропущен ручной test_read_all; warnings в pipeline empty cvar tail (строгое < q05 на одинаковых window metrics). MLflow замокан, сервер и рыночные API не использовались. Это новый отдельный прогон, не повтор исходных 170 тестов.

**Новые артефакты:** ARCHITECTURE_MAP.md, два architecture-скрипта, `docs/evidence/architecture_probe.json`, `architecture_runs.json`, `architecture_tests.log`, graph/bootstrap/retry logs. Регенерирован upstream/hash/ignore evidence; доступный transcript обновлён. Команды воспроизведения — VALIDATION.md.

**Ограничения/решения:** исследования доходности, calibration и новая стратегия не выполнялись. Graph FTS/полнота динамических связей остаются ограничениями; source не исправлялся. Семинар не появился. От пользователя по-прежнему нужен его источник; Phase 1 — только после выбора семейства и явного разрешения.

## 2026-12-06 — Python и зависимости

**Сделано:** сверены setup.py, requirements.txt, pre-commit config, CI matrix, example requirements, Dockerfile и installed package metadata. Создана `docs/ENVIRONMENT_REVIEW.md`; обновлены FRACTAL_REVIEW, PLAN, PROGRESS, DECISIONS и VALIDATION. Добавлены `scripts/phase0/audit_dependencies.py` и `docs/evidence/dependency_audit.json` с hashes источников.

**Выполненная команда:** `python -X utf8 scripts/phase0/audit_dependencies.py`, exit 0. Проверены isolated CPython 3.12.14/win-amd64, 6 runtime constraints и их соответствие metadata, равенство requirements.txt спискам runtime+dev, все 109 текущих pins и pip check. Новые пакеты не устанавливались, Python не обновлялся; финансовые тесты не повторялись, так как runtime не менялся.

**Выводы/ограничения:** fractal декларирует Python 3.10–3.13, но текущие NumPy 2.5.5/SciPy 1.18.1/contourpy 1.4.0/networkx 3.7 требуют >=3.12. Для hypothetical Python 3.10 Requires-Python отвергает 25 текущих pins, для 3.11 — 4; это metadata audit, не попытки установки. На 3.13 metadata-only конфликтов не найдено, но эта среда не тестировалась. Native wheels относятся к cp312/win-amd64; freeze содержит Windows-only и PDF/test пакеты. Pip 25.0.1 установлен; временные build dependencies не попадают в freeze.

**Дополнительные зависимости:** web3, Sphinx, ipykernel, CatBoost/HDBSCAN/statsmodels отсутствуют и не нужны для уже выполненных subset checks. Stock DEX replication/notebook/ML examples потребуют своих пакетов. Docker server использует MLflow 2.14.1, текущий client — 3.18.0; end-to-end совместимость не проверялась и несовместимость не утверждается.

**Решения пользователя/далее:** для этой технической проверки решений не требуется. Семинар всё ещё нужен для сверки требований. Phase 1 и финальная research environment — только после явного разрешения. Snapshot доступного диалога дополнен, финальный ответ потребует обновления экспорта.

## 2026-12-06 — Phase 0 завершена

**Сделано:** после добавления пользователем `materials/webinar.docx` прочитан весь фрагмент после 30:00: 00:30:16.729–01:01:13.230. Сохранены дословное извлечение и SHA256; официальный PDF использован по уже проверенному тексту, повторный рендер не требовался. В REQUIREMENTS_ANALYSIS.md добавлена таблица сопоставления с таймкодами: отрицательный результат допустим; формализация, калибровка при необходимости, baseline/costs и полный LLM transcript обязательны; обсуждавшиеся hedged AMM и опционы не расширяют автоматически список PDF. Защита и оставшиеся правила LMS отделены от научных требований.

**Документы:** обновлены PLAN.md (Phase 0 complete, Phase 1 not started), REQUIREMENTS_ANALYSIS.md, STRATEGY_COMPARISON.md, DECISIONS.md, VALIDATION.md и этот журнал. Созданы `docs/PHASE0_SUMMARY.md` (все шесть запрошенных пунктов, 549 слов / 4510 символов) и `docs/REPOSITORY_PRIVACY.md`. Временный A4 preview итогового Markdown занимает две страницы при 11pt; обе просмотрены, конечный артефакт — Markdown.

**Privacy:** offline scan текущих tracked/untracked nonignored файлов и всех достижимых refs (1 commit, 57 blobs), включая PDF/DOCX text/metadata и UTF-16 log. Подтверждённых credentials не найдено. Из technical evidence удалены три вхождения клиентского IP в Cloudflare HTML и локальные пути; нормализованы encoding/line endings технических копий. Сохранены хеши преобразований, HTTP statuses, requests, timestamps и рыночные ответы. Browser version в metadata PDF — ложное IPv4-совпадение; author metadata DOCX пусты. Полные диалоги не изменялись. Старый commit всё ещё содержит IP/пути: готовность к открытой публикации не заявляется, Git history не переписывалась.

**Скрипты/артефакты:** добавлены extract_webinar.py, audit_repository_privacy.py, privacy_utils.py, sanitize_phase0_evidence.py, check_finalization.py и evidence JSON/TXT. В двух probe-скриптах и двух diagnostic runners добавлена очистка будущих сохраняемых копий; export_session.py уточняет snapshot metadata. Сами probes/runners не запускались. Экспортированы целые доступные сообщения обеих локальных сессий; README транскриптов обновлён.

**Команды из корня проекта (все через `./.venv-phase0/Scripts/python.exe`):**

```powershell
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/extract_webinar.py
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/sanitize_phase0_evidence.py
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/audit_repository_privacy.py
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/check_finalization.py
```

Также выполнены read-only `git status`, `git ls-files`, `git rev-list --all`, `git ls-tree`, `git cat-file`, `git show`, `git diff --check`, локальные чтения и два `export_session.py --source ...` по инструкции `llm_transcripts/README.md`. Сеть, новые установки, API-пробы, финансовые/архитектурные тесты, grid и исторические backtests не выполнялись. Vendor не редактировался. Commit/push/публикация не выполнялись.

**Фактически проверено:** извлечение таймкодов и source/extract hashes; целостность snapshot exports; syntax Python; локальные ссылки новых документов; сохранность market content обоих API evidence JSON относительно HEAD после удаления IP; двухстраничный объём summary; отсутствие новых whitespace errors по `git diff --check`. Доказательства — finalization_checks.json и repository_privacy_audit.json. Ранее выполненные 170/52 теста использованы как сохранённые результаты, а не объявлены новыми прогонами.

**Нерешённое:** исторические lending/pool данные и совместимый общий период, funding/price availability, LP interpolation/fees и execution допущения остаются техническими задачами будущей разрешённой фазы. До публикации — очистка старой истории/публикационная копия и способ передачи полного transcript. Финальный ответ этой сессии ещё нужно добавить экспортом после завершения; отдельные использованные диалоги ChatGPT при наличии сохранить вручную. Точные правила LMS/время сдачи требуют внешнего уточнения.

**Решения пользователя и далее:** выбрать одно из трёх направлений и явно разрешить Phase 1; сейчас решения не приняты. Предлагаемый следующий этап по PLAN — Environment and baseline с проверкой реальных данных и воспроизведением baseline. Гипотезы не формулировались, стратегия/модель не выбирались. **Работа остановлена после завершения Phase 0.**

## 2026-12-06 — отдельное уточнение lending access по материалам HW5

**Поручение и границы:** пользователь разрешил read-only изучить HW5, его загрузчики, analysis.ipynb, API-конфигурацию и локальные credentials; проверить альтернативу Aave 403. Phase 1, выбор стратегии и исследовательские гипотезы явно исключены. Это отдельное техническое уточнение, а не переход фазы.

**Сделано:** прочитаны старый fetch_data.py, документация/конфигурация, notebook sources/пояснения и сохранённые API evidence. Встроенный notebook snapshot распакован без исполнения кода. Выявлено расхождение: README/скрипт описывают 49 Graph observations и старую ошибку Etherscan, а notebook содержит 683 Graph events и 2 632 346 Etherscan Transfer events с более поздним V2 downloader. Старые загрузчики/ноутбук не запускались. Существующий Etherscan key считан в память из HW5 .env без копирования и вывода. Graph Network key не найден в .env и при ограниченном поиске известных форматов в 66 текстовых файлах; THEGRAPH_URL — публичный Metis 0xGraph. Проверены реальные исторические supply rate observations, сеть Ethereum и reserve USDC служат диагностическими targets, не выбором активов исследования.

**Результаты:** 22 ограниченные read-only API-пробы, 502 644 байта ответов. Etherscan key работает: getLogs вернул 3 события за январь 2024 и 10 за ноябрь 2026; отдельные 2 лога одного блока полностью совпали с Blast RPC по ID/rate/index. Blast архивные eth_call вернули supply rate, liquidityIndex и normalized income на блоках 19 000 000 и 24 000 000; точный integer ray расчёт совпал на обоих. Metis вернул по 3 события в двух малых исторических окнах. Aave GraphQL остаётся 403; unauthenticated Graph gateway — HTTP 200 с errors и без данных. DeFiLlama Yield chart отвечает, но официально deprecated; сохранены лишь метаданные/2 sample rows, полный ряд на диск не переносился. Альтернатива 403 подтверждена технически, полный lending benchmark ещё не получен.

**Файлы:** созданы docs/LENDING_DATA_ACCESS.md, scripts/phase0/probe_lending_access.py, scripts/phase0/check_lending_access.py, docs/evidence/lending_access_probe.json и lending_access_checks.json. Обновлены PLAN.md, DECISIONS.md (D013), этот журнал, docs/DATA_AVAILABILITY.md и ENVIRONMENT_REVIEW.md. Для Keccak добавлены только eth-hash 0.7.1 и pycryptodome 3.24.1 в существующий .venv-phase0 и requirements-phase0.lock.txt (111 pins); upstream commit и прочие версии не менялись. Сохранён snapshot доступного полного диалога в llm_transcripts; финальный ответ потребуется добавить после завершения сессии.

**Основные выполненные команды:**

```powershell
& ./.venv-phase0/Scripts/python.exe -m pip install --cache-dir .cache/pip 'eth-hash[pycryptodome]==0.7.1'
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/probe_lending_access.py --online
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/probe_lending_access.py --followup
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/probe_lending_access.py --refresh-local
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/check_lending_access.py
& ./.venv-phase0/Scripts/python.exe -m pip check
git diff --check
```

Также выполнены read-only rg/Get-Content/git status/diff, ограниченные официальные web-проверки документации, in-memory чтение/redaction HW5 и export_session.py --source для текущего диалога. Начальная попытка Python stdin с кириллическим literal path остановилась из-за shell encoding; исправлено вычислением пути относительно cwd. Первый запуск probe остановился на отсутствии eth_utils до сетевых вызовов; заменено на минимальный eth-hash dependency. Попытка чтения через старый HW5 Python с -B не дошла до кода из-за pyvenv.cfg; прежняя среда не восстанавливалась. Эти ошибки не выдаются за успешные API-пробы.

**Фактически проверено:** 19/19 offline evidence checks, включая точную финансовую арифметику ray на реальных архивных значениях; pip check exit 0; все 111 pins соответствуют installed versions; ключ отсутствует в записанных результатах и экспортах. До/после проб совпали хеши 92 файлов HW5, включая .env, без публикации его хеша; excluded runtime/.venv/.git и cache directories раскрыты. Source hashes HW5 дополнительно сверены после подготовки отчёта. Vendor не менялся; commit/push/публикация не выполнялись. Новых исторических backtests, ноутбуков EDA или стратегических тестов не запускали.

**Ограничения:** Blast getLogs за 101 блок получил 400/-32600, один блок доступен; два дополнительных eth_call получили 429 и не повторялись. State-versus-event comparison именно в этих блоках не выполнен, сверка независимых журналов выполнена. Длинные периоды, pagination полноты, upgrades ABI, rate-to-step adapter и время доступности данных требуют дальнейшей отдельной работы. Free DeFiLlama yield endpoints не гарантированы долгосрочно. Полный transcript нужно обновить после финального ответа; при недоступности локального лога — сохранить эту сессию вручную. Исследовательские решения остаются пользователю.

**Следующий этап:** обсуждение направления и отдельное явное разрешение Phase 1; до этого никакой полноценной реализации dataset/baseline. Для завершения текущей проверки решений не требуется. Стратегия, гипотезы и модель не выбраны.

## 08.12.2026: финальный цикл, checkpoint 1

Изучены результаты Phase 0, официальные требования и вебинар. Обновлён AGENTS.md.
Созданы configs/protocol.json, fetch_data.py, src/basis_project и финансовые тесты.
Команды: python -m pip install reportlab nbformat nbclient ipykernel;
python scripts/fetch_data.py aave; python scripts/fetch_data.py binance-rest;
python -m pytest tests -q. Последняя проверка: 9 passed. Синтетика только в tests.
Загрузка Aave продолжается с checkpoint на каждый день; ZIP Binance зависает,
REST доступен. Исторический бэктест ещё не выполнен. Следующее: data quality / EDA.

## 2026-12-08T19:13:10.007033+00:00 — EDA 2023 и финансовая реализация

Binance REST: все три ряда по25560 timestamps, один spot gap отмечен stale/no-fill. EDA2023 выполнен: funding APR7.71%, lending3.81%, отрицательные funding дни8.08%. Сформированы H1/H2; MODEL.md и docs/HYPOTHESES.md сохранены. 15 финансовых тестов passed, pip check чист. Aave archive load продолжается; калибровка и test ещё не запущены.

## 2026-12-08T19:24:42.038641+00:00 — Калибровка завершена, параметры зафиксированы до test

Фактически выполнены39 конфигураций на2024: results/calibration.csv, configs/frozen.json. Среди улучшений выбран carry: L0=3, D=7дней, hurdle=0. Original также выбрал L0=3. Целевой критерий original0.083802, carry0.074813, vol0.072863: на калибровке улучшения уступили baseline. Test2025 ещё не рассчитан; Aave загружает оставшиеся дни2025.

## 2026-12-08T19:38:45.514929+00:00 — Полные данные и независимые исторические эксперименты

Aave1066 native daily snapshots завершены; три Binance feeds25560часов,3195 funding events,816 отсутствующих marks только2023. Max block age13секунд. Test2025 и21 sensitivity runs выполнены: original3.4926%, static4.0221%, lending/carry/vol4.1275%; ликвидаций0. Carry/vol ни разу не открывали basis. Bootstrap95% CI разницы средних годовых доходов [-0.1864;1.3586]п.п., включает0. PDF5страниц и notebook созданы/выполнены, идёт итоговый аудит и чистая установка.

## 2026-12-08T19:50:18.354502+00:00: завершение и критический аудит

Полный цикл выполнен. 25560 timestamps каждого Binance feed,3195 funding events,
1066 native Aave snapshots. Исправлен неопределённый доход раннего нулевого индекса:
13 нулевых snapshots; первый positive14.02.2023, первый return15.02.2023. NaN
сохранены, EDA APR исправлен на3.9645%, calibration/test не изменились.
Финансовые тесты:19 passed. Аудит:34 checks passed. Чистое окружение
.venv установлено bootstrap.ps1; полный reproduce.ps1 выполнен. Максимальная
численная разница метрик:0.0. Повторный аудит данных не изменил параметры.
Whitepaper5страниц, все страницы отрендерены Poppler и просмотрены. Notebook
фактически выполнен, ошибок ячеек нет. Release-only сборка работает без raw/API.
Результат2025: original3.4926%, static4.0221%, lending/carry/vol4.1275%, liquidation0.
Carry/vol не открывают basis при базовых costs; CI включает0, превосходство
не доказано. Static max hedge leverage40.98 против5.70 original, несмотря на0liquidation.
Нулевые tradingcosts активируют carry в43.84%часов; это отдельный сценарий.
Команды: bootstrap.ps1; reproduce.ps1; make_deliverables.py --release-only;
run_notebook.py; audit_submission.py; check_secret_values.py; export_transcripts.py.
Нерешённое: внешние LLM-чаты недоступны; добавить вручную, если использовались.
Текущий transcript дополняется после final. Push/публикация/LMS не выполнялись.

## 08.12.2026 — начало V2
Прочитаны требования, исходная модель и upstream. Протокол расширения сохранён до расчётов. Запущены fetch_extension.py binance и aave в отдельный raw-каталог. V1 доступна на локальном Git 4e7907c, базовые артефакты сохранены.


## 08.12.2026 — Аудит 2025 и калибровка V2
Ряды H1/H2/Lending почасово совпадают. Предельный запас до порога −2,7047 п.п., минимальный break-even 21,22 суток. Проверены контрфакты изменения trading costs и горизонта отдельно от минимального удержания. Калибровка 2024: восемь конфигураций риска и четыре прогнозных модели на четырёх горизонтах. Lock зафиксирован в 20:20:42 UTC. 27 финансовых и протокольных тестов прошли.

## 08.12.2026 — Holdout и сдача V2
Собраны и проверены 8 016 часов на поток, 1 002 funding events и 335 архивных Aave снимков. Тест 02.01–01.12.2026 UTC: исходная 1,8167%, Aave 2,8433%, Risk-Aware 1,8965%, H7+H8 2,6728%. Плечо исходной 5,90×, Risk-Aware 4,50×. H6 не меняет ни одну сделку holdout. Два первичных 97,5%-интервала включают ноль.
Проверены 8 вариантов H4–H6, 12 stress-прогонов, 3 режима и 9 парных интервалов. Исправлен учёт forced liquidation для H1/H2: остаток хранится в cash, дневной Aave income не начисляется внутридневному входу. V1 исходные результаты неизменны. 28 тестов, 18 проверок аудита, pip check, совпадение CSV метрик при офлайн-пересчёте. Whitepaper V2 пять страниц, отрендерен и просмотрен целиком, notebook выполнен. Команды: fetch_extension.py binance/aave, prepare_extension_data.py, reproduce_extension.ps1, audit_extension.py, check_secret_values.py, export_transcripts.py, package_submission.py.
Сохранены ограничения модели: один актив, часовой close и условное исполнение, без реконструкции Binance tiers/depeg. Внешние LLM-чаты при наличии нужно добавить вручную. Архив V2 локальный, отправка преподавателю остаётся пользователю.

## 10.12.2026 — редактура репозитория перед сдачей

Обновлён корневой README с постановкой задачи, данными, моделью, протоколом, результатами и запуском V2. Добавлены указатель документации и архивная страница V1 и Phase 0. Команды повторной загрузки данных V2 вынесены в `data/README.md`. Код, конфигурации и опубликованные научные артефакты сохранены.

В отдельной копии при помощи `scripts/reproduce_extension.ps1` выполнены 28 тестов и 18 проверок аудита. Замороженные параметры, метрики, парные интервалы и таблица чувствительности совпали побайтно. Проверены локальные ссылки и форматирование Markdown. Локальный архив сдачи обновлён через `scripts/package_submission.py`. Внешние использованные LLM-диалоги при необходимости остаются для ручного приложения. Передача преподавателю выполняется отдельно.
