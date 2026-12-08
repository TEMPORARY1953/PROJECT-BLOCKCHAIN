"""Finalize continuation documents only after successful observed verification."""

import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
audit = json.loads((R / "final_audit.json").read_text())
assert audit["passed"]
assert json.loads((R / "pdf_review.json").read_text())["visually_reviewed_pages"] == [
    1,
    2,
    3,
    4,
    5,
]
current = pd.read_csv(R / "test_metrics.csv").set_index("strategy")
reference = pd.read_csv(ROOT / "tmp/reference_test_metrics.csv").set_index("strategy")
difference = float(np.max(np.abs(current.to_numpy() - reference.to_numpy())))
assert difference < 1e-10
initial = json.loads((ROOT / "configs/frozen_initial.json").read_text())
frozen = json.loads((ROOT / "configs/frozen.json").read_text())
assert initial["best"] == frozen["best"] and initial["selected"] == frozen["selected"]
receipt = {
    "fresh_venv": ".venv",
    "bootstrap_completed": True,
    "full_pipeline_replayed": True,
    "max_numeric_metric_difference": difference,
    "same_selected_parameters_after_data_quality_audit": True,
    "checks_passed": len(audit["checks"]),
    "known_limits": "Windows CPython3.12.14; external LLM transcripts remain manual if used.",
}
(R / "reproducibility.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
stamp = datetime.now(timezone.utc).isoformat()
with (ROOT / "PROGRESS.md").open("a", encoding="utf-8") as f:
    f.write(f"""\n## {stamp}: завершение и критический аудит

Полный цикл выполнен. 25560 timestamps каждого Binance feed,3195 funding events,
1066 native Aave snapshots. Исправлен неопределённый доход раннего нулевого индекса:
13 нулевых snapshots; первый positive14.02.2023, первый return15.02.2023. NaN
сохранены, EDA APR исправлен на3.9645%, calibration/test не изменились.
Финансовые тесты:19 passed. Аудит:{len(audit["checks"])} checks passed. Чистое окружение
.venv установлено bootstrap.ps1; полный reproduce.ps1 выполнен. Максимальная
численная разница метрик:{difference}. Повторный аудит данных не изменил параметры.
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
""")
with (ROOT / "DECISIONS.md").open("a", encoding="utf-8") as f:
    f.write(f"""\n## {stamp}: финальные выводы и границы

Сохранить отрицательный/нейтральный вывод: H1 на2025 равен lending, H2 не добавляет
идентифицируемого эффекта. Разность к original+0.63п.п. не доказывает basis alpha;
bootstrapCI включает0. Параметры, цель и сетка после теста не менялись.
При нулевом native income index считать доход неопределённым, а не бесконечным/нулевым;
запретить симуляцию lending на недоступном участке. На2024/2025 поправка не влияет.
Для сдачи распространять небольшой release snapshot с SHA256 и native provenance,
а не требовать чужой APIключ. ИсторияGitне переписывается, публикация отдельно.
""")
(ROOT / "PLAN.md").write_text(
    f"""# План проекта: итоговое состояние

Обновлено: {stamp}. Дедлайн11.12.2026.
Научная и техническая часть завершена. Пользователь разрешил все переходы
08.12.2026; промежуточные gates отменены. Исторический план: docs/PLAN_PHASE0_ARCHIVE.md.

- [x] Phase0: разведка, требования PDF и вебинара, upstream и окружение.
- [x] Phase1: BTCUSDT Spot-Perpetual + Aave V3 Ethereum USDT, протокол до расчётов.
- [x] Phase2: реальные данные, native Aave, quality gates и EDA только2023.
- [x] Phase3: литература, H1/H2/H3, MODEL.md, формальная цель/ограничения/алгоритм.
- [x] Phase4: fractal-defi, original/static/lending/matched и модификации,19тестов.
- [x] Phase5:39калибровок2024, frozen, независимый2025,21stress, regimes,bootstrap.
- [x] Phase6: анализ отрицательных результатов, неопределённость и ограничения.
- [x] Phase7: PDF5страниц, README, notebook, DEFENSE, зависимости, офлайнданные, аудит.
- [x] Чистая установка и полное воспроизведение с нулевой разницей метрик.
- [x] Доступные полные LLM-диалоги и перечень внешних недоступных чатов.
- [ ] Внешние LLM-диалоги добавить вручную, если использовались.
- [ ] После окончания текущего turn проверить final_export_receipt.json / повторить экспорт.
- [ ] Пользователь: изучить DEFENSE.md и отправить проект преподавателю до дедлайна.

Проверки: results/final_audit.json, results/pdf_review.json, results/reproducibility.json.
Результаты: results/SUMMARY.md. Готовность ограничена полнотой внешних LLM-диалогов;
научных/технических блокеров нет. Новый исследовательский этап для сдачи не нужен.
Push, переписывание истории, публикация, реальные сделки и платные API не выполнялись.
""",
    encoding="utf-8",
)
readme = ROOT / "README.md"
text = readme.read_text(encoding="utf-8")
text = text.split("\n## Итог независимого теста\n")[0]
text += """\n## Итог независимого теста

2025, после издержек: original3.49%, static4.02%, lending/carry/vol4.13%.
Carry/vol весь год выбирают Aave: улучшения доходности самого basis не выявлено;
95% bootstrap-интервал разницы с original включает0. На2024 original также
лучше модификаций по заранее заданному критерию. Все результаты сохранены.
Чистое воспроизведение:19тестов, все машинные проверки пройдены, метрики совпадают.
Нулевой Aave индекс до14.02.2023 явно отмечен как недоступность; доход определён
с15.02.2023, эти дни не используются в lending EDA/calibration/test.
"""
readme.write_text(text, encoding="utf-8")
print("Continuation docs finalized; numerical replay difference", difference)
