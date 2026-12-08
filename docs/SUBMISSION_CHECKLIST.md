# Аудит официальных требований

## V2

| Требование PDF задания | Артефакт V2 |
|---|---|
| Постановка, математическая модель и улучшение | MODEL.md, docs/EXTENSION_PROTOCOL.md, whitepaper-v2.pdf, стр. 1–2 |
| Реальные исторические данные и разделение периодов | data/README.md, results/data/extension_manifest.json, whitepaper-v2.pdf, стр. 3 |
| Калибровка и протокол бэктеста | configs/extension_protocol.json, configs/extension_frozen.json, results/extension/risk_calibration.csv |
| fractal-defi, исходная стратегия, Aave и статическое плечо | src/basis_project/, results/extension/holdout_metrics.csv |
| PnL, годовая доходность, Sharpe, просадка, оборот и расходы | results/extension/SUMMARY.md, whitepaper-v2.pdf, стр. 4–5 |
| Ссылки и сравнение с источником | docs/LITERATURE.md, whitepaper-v2.pdf, стр. 5 |
| Воспроизведение и полные доступные диалоги | README.md, notebooks/extension.ipynb, llm_transcripts/ |

Проверки V2 в `results/extension/audit.json`, визуальный просмотр в `results/extension/pdf_review.json`. Дополнительные баллы за PR, upstream-вклад или собственную стратегию не заявлены.

## V1

Основание: materials/project_blockchain.pdf, страницы1–2; сверка вебинара в docs/REQUIREMENTS_ANALYSIS.md.

| Пункт | Артефакт / статус |
|---|---|
| 1. Problem statement | MODEL.md; whitepaper p1–2 |
| 2. Formal description | MODEL.md; engine.py; protocol.json |
| 3. Data description | data/README.md; data_quality.json; results/data/manifest.json |
| 4. Improvement | HYPOTHESES.md; H1/H2 vs original |
| 5. Calibration | calibration.csv; frozen.json; 2024 only |
| 6. Backtest protocol | MODEL.md; costs, hourly adverse marks, gas, regimes |
| 7. fractal-defi | BaseStrategy.step, BasisTradingStrategy, three upstream entities |
| 8. Baselines | original/matched_original/static/lending; source literature reference |
| 9. Metrics and plots | test_metrics.csv; figures; bootstrap; sensitivity; regimes |
| 10. References | docs/LITERATURE.md; whitepaper |
| 11–13. Optional bonuses | Not claimed; no PR/publication |
| 14. LLM transparency | Available full transcripts saved; external chats and final-turn closure listed as remaining manual addendum |

Автоматические проверки: results/final_audit.json. Визуальный просмотр PDF: results/pdf_review.json.

Полнота всех внешних LLM-диалогов не подтверждена. Публикация/сдача в LMS пользователем отдельно, не выполнялась агентом.
