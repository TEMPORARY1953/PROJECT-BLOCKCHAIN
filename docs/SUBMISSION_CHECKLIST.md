# Аудит официальных требований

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
