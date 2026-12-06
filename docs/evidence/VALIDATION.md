# Phase 0: фактически выполненные проверки и воспроизведение

Дата: 06.12.2026, Windows, PowerShell, CPython 3.12.14. Все приведённые ниже результаты — **проверенные факты**, не ожидаемые метрики исследования.

## Результаты

| Проверка | Результат | Доказательство |
|---|---|---|
| Официальный PDF | 2 страницы, текст извлечён; обе страницы отрендерены Poppler и просмотрены | `assignment_extracted.txt`; исходный PDF и его SHA256 в `upstream.json`; изображения в игнорируемом `tmp/pdfs/` |
| Upstream | Commit `5a2812054f9fba669c6c829f9d8b4b9ed7cc0586`, пакет 1.4.0; tracked файлы не изменены | `upstream.json`, git status, per-file SHA256 |
| Установка | Exit 0; 112 установленных Python source files совпадают с checkout | `install.log`, `upstream.json` |
| Зависимости | `pip check` exit 0; 109 строк зафиксировано в freeze | `pip_check.log`, `../../requirements-phase0.lock.txt` |
| Public API | Первый набор: 20 запросов, 29 154 байта ответов; Binance/HL history доступна в маленьких окнах | `public_api_probe.json` |
| Диагностика доступа | Старые Binance spot/perp цены получены; Aave Cloudflare 403; archive eth_call требует personal token; recent feeHistory и old block metadata доступны | `api_followup.json` |
| Fractal loaders | **5/5 passed**, UTC, ascending unique index, NaN=0, cache replay equality | `loader_smoke.json`, `loader_smoke.log` |
| Offline quick start | Exit 0; 8761 synthetic hourly observations; разница с closed-form ~7.64e-11 | `quick_start_synthetic.log` |
| Financial tests | **170 passed, 2 warnings in 1.20s**, exit 0 | `upstream_offline_tests.log` |
| `.gitignore` | **20/20** ожидаемых правил проверены через git check-ignore в tmp repo (после дополнения runs/profiles/quick-start CSV) | `gitignore_check.json` |

`validation_runs.json` хранит точные argv, время и exit code каждого запуска pip check / quick start / loader smoke / pytest. Pytest использовал source checkout через upstream pytest.ini; quick start и loader smoke импортировали установленный пакет из venv. Побайтная сверка подтверждает соответствие их 112 source files. Всю test suite не запускали: выбраны 9 offline файлов с проверками относящейся к задаче финансовой механики.

Два RuntimeWarning `invalid value encountered in subtract` возникают в `test_zero_balance_transition_keeps_ratio_metrics_finite` и `test_turnover_ignores_non_positive_nav_bars` на вырожденных рядах. Тесты проходят; warnings не исправлялись изменением vendor и не скрывались. Вывод quick start о «5% APY» использует его линейную per-hour конвенцию, поэтому не является проверкой effective APY=5% и тем более реального исторического lending дохода.

API-пробы проверяют доступность конкретных точек, а не полноту периода. HTTP 200 не трактуется как успех без проверки JSON: Publicnode в других вызовах возвращает HTTP 403 + JSON error. Aave GET и `{ __typename }` с другим User-Agent также дают Cloudflare 403 — это блокировка доступа, не доказанная ошибка GraphQL схемы. Обход защит не предпринимался.

## Команды выполненной установки и разведки

Исходный Python не был в PATH. Доступный runtime выбран по локальному пути; в другом окружении заменить только путь на свой CPython 3.12.

```powershell
$phase0Python = 'C:/Users/vcoj0/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
git -c http.sslBackend=openssl clone --depth 1 https://github.com/Logarithm-Labs/fractal-defi.git vendor/fractal-defi
git -C vendor/fractal-defi rev-parse HEAD
& $phase0Python -m venv .venv-phase0
& ./.venv-phase0/Scripts/python.exe -m pip install --cache-dir .cache/pip ./vendor/fractal-defi pypdf pymupdf pytest pytest-timeout
& ./.venv-phase0/Scripts/python.exe scripts/phase0/probe_public_data.py
& ./.venv-phase0/Scripts/python.exe scripts/phase0/probe_followup.py
& ./.venv-phase0/Scripts/python.exe scripts/phase0/run_validation.py
& ./.venv-phase0/Scripts/python.exe scripts/phase0/capture_evidence.py
```

Проверки root `python --version`/`py -0p` первоначально не сработали. Первое git clone через default Schannel завершилось TLS `SEC_E_NO_CREDENTIALS`; разовое использование OpenSSL решило проблему. SSL validation не отключалась. Промежуточный импорт pymupdf до завершения pip install не сработал; PDF прочитан через доступный pypdf, визуализация выполнена установленным Poppler. PowerShell NativeCommandError в конце install.log отражает pip notice на stderr; процесс установки завершился с exit 0, пакет и зависимости проверены отдельно.

Рендер PDF:

```powershell
& 'C:/Users/vcoj0/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin/pdftoppm.exe' -scale-to 1200 -png materials/project_blockchain.pdf tmp/pdfs/assignment
```

Извлечение текста:

```powershell
& ./.venv-phase0/Scripts/python.exe -c "from pypdf import PdfReader; from pathlib import Path; d=PdfReader('materials/project_blockchain.pdf'); Path('docs/evidence/assignment_extracted.txt').write_text('\n'.join('PAGE '+str(i+1)+'\n'+p.extract_text() for i,p in enumerate(d.pages)),encoding='utf-8')"
```

## Воспроизведение позже из зафиксированных версий

Следующие команды — **инструкция для новой среды**, а не заявление о повторном запуске установки. Выполнять из корня проекта при отсутствующем `vendor/fractal-defi`, чтобы не затронуть существующий checkout:

```powershell
git -c http.sslBackend=openssl clone --depth 1 --no-checkout https://github.com/Logarithm-Labs/fractal-defi.git vendor/fractal-defi
git -C vendor/fractal-defi -c http.sslBackend=openssl fetch --depth 1 origin 5a2812054f9fba669c6c829f9d8b4b9ed7cc0586
git -C vendor/fractal-defi checkout --detach 5a2812054f9fba669c6c829f9d8b4b9ed7cc0586
& $phase0Python -m venv .venv-phase0
& ./.venv-phase0/Scripts/python.exe -m pip install --cache-dir .cache/pip -r requirements-phase0.lock.txt
& ./.venv-phase0/Scripts/python.exe -m pip install --no-deps --force-reinstall ./vendor/fractal-defi
& ./.venv-phase0/Scripts/python.exe scripts/phase0/run_validation.py
& ./.venv-phase0/Scripts/python.exe scripts/phase0/capture_evidence.py
```

Lock фиксирует фактические версии, но не hashes wheel и не переносимость на другие ОС. В freeze локальный file URL fractal заменён на `fractal-defi==1.4.0`; последующая source установка и SHA256 сверка привязывают код к commit. Для строгого byte-identical environment потребовался бы отдельный wheelhouse с hashes; в Phase 0 он не создавался. Сеть и результаты API со временем меняются; сохранённые JSON — evidence исходной проверки.

Не запускать stock `examples/basis/backtest.py`/`examples/tau_reset/backtest.py` и grid-скрипты как часть этого smoke: они берут длинную историю/требуют ключей и имеют ограничения, описанные в `../FRACTAL_REVIEW.md`.

## Что не проверено

Семинар, полное data coverage/quality, исторический lending baseline, The Graph gateway с ключом, воспроизведение всех benchmark на реальных данных, новая стратегия/гипотеза, калибровка, итоговые performance metrics и whitepaper. Phase 1 не разрешена и не начата.

## Дополнительная проверка README и документации

Выполнено offline после первого отчёта, 06.12.2026:

```powershell
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/audit_documentation.py
& ./.venv-phase0/Scripts/python.exe scripts/phase0/capture_evidence.py
```

Первый скрипт завершился с exit 0: 114 RST-страниц, 91 automodule reference с существующим source, проверенные toctree targets существуют. Также проверены реальные имена классов и поля config, FRED keyless signature, V2HoldStrategy в notebook и его futures price loader. Результаты и hashes — `documentation_audit.json`. Второй подтвердил неизменность vendor, совпадение 112 source files и **20** правил `.gitignore`; добавлены documented `runs/`, `profile-artifacts/` и генерируемый quick-start CSV. Полный Sphinx build и историческая часть notebook не запускались; новые API-запросы не выполнялись. Прежние 170 тестов относятся к первому запуску, повторно в этом дополнении не запускались.

## Углублённая проверка архитектуры

Использованы поставляемые с vendor инструкции `.agents/skills/gitnexus-exploring/SKILL.md` и `gitnexus-cli/SKILL.md`. Graph построен GitNexus **1.6.12**, Node **24.18.0**, без embeddings и LLM. Первая попытка вызова отсутствующего `.gitnexus/run.cjs` дала MODULE_NOT_FOUND; npm bootstrap затем не смог записать global registry и FTS extension вне workspace. Успешный повтор использовал поддерживаемую переменную GITNEXUS_HOME и отключённую установку FTS. HOME не изменялся, source vendor не правился.

Для новой среды из корня проекта (это воспроизведение успешно выполненного index-only режима):

```powershell
$phase0Root = (Get-Location).Path
$env:GITNEXUS_HOME = Join-Path $phase0Root 'tmp/gitnexus-home'
$env:GITNEXUS_STORAGE_PATH = Join-Path $phase0Root 'tmp/gitnexus-fractal'
$env:GITNEXUS_LBUG_EXTENSION_INSTALL = 'never'
Push-Location ./vendor/fractal-defi
npm.cmd --cache "$phase0Root/.cache/npm" exec --yes --package=gitnexus@1.6.12 -- gitnexus analyze --index-only --force
Pop-Location
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/probe_architecture.py
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/run_architecture_checks.py
& ./.venv-phase0/Scripts/python.exe scripts/phase0/capture_evidence.py
```

Фактический успешный повтор вызвал тот же pinned CLI из уже скачанного `.cache/npm/_npx/.../node_modules/gitnexus/dist/cli/index.js` с `analyze --index-only --force`; зависимости повторно не загружались. Во время bootstrap загружался только технический npm-инструмент, исторические market data и платные API не запрашивались. Логи первой неудачи и успешного повтора сохранены в `gitnexus_bootstrap.log` и `gitnexus_retry.log`.

`probe_architecture.py` — exit 0, **10 synthetic-only checks**. `run_architecture_checks.py` — все пять graph CLI-вызовов exit 0, pytest **52 passed, 1 skipped, 5 warnings**, exit 0. Skipped — ручной `test_read_all`; warnings — empty cvar05 tail в `test_scenario_uses_configured_step_size`. Источник, argv и raw results: `architecture_runs.json`, `architecture_probe.json`, `architecture_graph_*.log`, `architecture_tests.log`. Первые 170 финансовых тестов — отдельный предыдущий запуск, не суммировать эти числа как уникальный полный suite.

**Пределы графа:** FTS/vector search недоступны; query BaseStrategy вернул пустые processes с warning. Context step найден, context execute — lower-bound с пропущенным unresolved receiver. Бюджеты process walks ограничены. Полнота графа не заявляется; результаты сверены с source и runtime probes. `status --repo` проверяет registered index, дополнительная привязка обеспечена совпадением SHA commit и clean tracked files/112 source hashes. Vendor не изменён.

## Проверка Python и зависимостей

```powershell
& ./.venv-phase0/Scripts/python.exe -X utf8 scripts/phase0/audit_dependencies.py
```

Exit 0. Повторный pip check — exit 0; все 109 pins совпадают с текущим freeze, 6 runtime requirements — с source/installed metadata. Требования Python и wheel tags проверены offline; результаты: `dependency_audit.json`, описание: `../ENVIRONMENT_REVIEW.md`.

Новых installs/upgrades, полного resolver для другого Python/OS, Sphinx/Docker запусков и повторных финансовых тестов в этой проверке не было. Цифры metadata rejections относятся к зафиксированным pins, не к общему обещанию поддержки fractal-defi и не к выполненным cross-version установкам.
