# Архив исследования

## V1 · Исходное исследование с тестом 2025 года

V1 — предыдущая версия. Она проверяла переход между хеджированной позицией и депозитом Aave по отстающему сигналу funding (H1) и дополнение этого правила управлением плечом по волатильности (H2). В тесте 2025 года обе модификации весь период держали средства в Aave. В V2 первоначальные траектории используются для ретроспективной диагностики. [Итоги V1](../../results/SUMMARY.md) · [Аудит порога входа](../../results/extension/SUMMARY.md#аудит-2025-post-hoc)

- [Whitepaper V1](../../output/pdf/whitepaper.pdf), [выполненный ноутбук](../../notebooks/research.ipynb), [гипотезы V1](../HYPOTHESES.md), [модель V1](../../MODEL.md#постановка).
- [Метрики теста](../../results/test_metrics.csv), [калибровка](../../results/calibration.csv), [параметры](../../configs/frozen.json), [манифест данных](../../results/data/manifest.json), [проверка воспроизводимости](../../results/reproducibility.json).
- Исходное состояние файлов V1 сохранено в коммите `4e7907c`.

Для воспроизведения V1 используйте отдельную копию репозитория. Из корня в Windows PowerShell с Python 3.12 и Git:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
powershell -ExecutionPolicy Bypass -File scripts/reproduce.ps1
```

Bootstrap устанавливает зависимости. Пересчёт использует снимок из `results/data/` офлайн и обновляет производные артефакты и чеклист V1. Инструкции повторной загрузки исходных данных приведены в [описании данных](../../data/README.md).

## Предварительная разведка · Phase 0

- [Итог этапа](../PHASE0_SUMMARY.md), [историческая постановка](../PROJECT_PHASE0_ARCHIVE.md), [исторический план](../PLAN_PHASE0_ARCHIVE.md), [сравнение направлений](../STRATEGY_COMPARISON.md).
- [Обзор fractal-defi](../FRACTAL_REVIEW.md), [архитектурная карта](../ARCHITECTURE_MAP.md), [среда](../ENVIRONMENT_REVIEW.md), [доступность данных](../DATA_AVAILABILITY.md), [доступ к lending](../LENDING_DATA_ACCESS.md).
- [Логи и технические проверки](../evidence/VALIDATION.md), [диагностические скрипты](../../scripts/phase0/).

[К указателю документации](../README.md)
