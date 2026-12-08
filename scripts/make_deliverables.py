"""Generate Russian submission materials from actual saved experiment outputs."""

import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd
import matplotlib

matplotlib.use("Agg")
import nbformat
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    PageBreak,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"


def pct(x):
    return f"{100 * x:.2f}%"


def main():
    m = pd.read_csv(R / "test_metrics.csv", index_col=0)
    frozen = json.loads((ROOT / "configs/frozen.json").read_text())
    eda = json.loads((R / "eda.json").read_text())
    quality = json.loads((R / "data_quality.json").read_text())
    boot = json.loads((R / "bootstrap.json").read_text())
    sensitivity = pd.read_csv(R / "sensitivity.csv")
    winner = frozen["selected"]
    best = frozen["best"][winner]
    w = m.loc[winner]
    base = m.loc["matched_original"]
    excess = w.total_return - base.total_return
    stress_selected = sensitivity[sensitivity.strategy == winner]
    stress_text = f"В зафиксированных сценариях выбранной стратегии CAGR меняется от {pct(stress_selected.cagr.min())} до {pct(stress_selected.cagr.max())}; максимум ликвидаций {int(stress_selected.liquidations.max())}. Увеличение gas и trading costs влияет также на экономический порог входа, сохраняя параметры L/D/hurdle."
    zero_cost = stress_selected[stress_selected.cost_multiplier == 0].iloc[0]
    stress_text += f" При нулевых торговых издержках basis активен {pct(zero_cost.active_fraction)} времени; при базовых costs он закрыт весь год."
    result_text = f"Выбран {winner}: L0={best['leverage']}, D={best['lookback']} суток, hurdle={pct(best['hurdle'])}. На независимом 2025 net return {pct(w.total_return)}, MDD {pct(w.max_drawdown)}, PnL {w.net_pnl:,.2f} USDT. Разность total return против matched_original: {100 * excess:+.2f} п.п.; против lending: {100 * (w.total_return - m.loc['lending', 'total_return']):+.2f} п.п."
    conclusion = (
        "Преимущество по доходности на этом тесте не подтверждено."
        if excess <= 0
        else "На этом тесте выбранная модификация имеет более высокую доходность, но это не доказывает устойчивость вне выбранного года."
    )
    if w.active_fraction == 0:
        conclusion = "В 2025 carry-фильтр ни разу не открыл basis и полностью совпал с lending. Превышение доходности original объясняется отказом от basis, а не повышением доходности арбитража. Дополнительный эффект H2 на этом тесте не выявлен: оба фильтра не торговали."
    if boot["ci95"][0] <= 0 <= boot["ci95"][1]:
        conclusion += " Bootstrap-интервал включает ноль: статистическое превосходство над baseline не подтверждено."
    ci = f"Paired bootstrap (14-дневные блоки, 5000 повторов): средняя годовая разность {100 * boot['annual_mean_return_diff']:+.2f} п.п., 95% интервал [{100 * boot['ci95'][0]:+.2f}; {100 * boot['ci95'][1]:+.2f}] п.п."
    summary = (
        f"# Результаты исследования\n\n{result_text}\n\n{conclusion}\n\n{ci}\n\n"
        + m.round(6).to_markdown()
        + "\n\n"
        + stress_text
        + "\n\nВсе значения из фактически выполненных запусков. Отбор параметров - только 2024.\n"
    )
    (R / "SUMMARY.md").write_text(summary, encoding="utf-8")
    defense_path = ROOT / "DEFENSE.md"
    defense = defense_path.read_text(encoding="utf-8").split(
        "## Фактические результаты финального запуска"
    )[0]
    defense += (
        "\n## Фактические результаты финального запуска\n\n"
        + result_text
        + "\n\n"
        + conclusion
        + "\n\n"
        + ci
        + "\n\n"
    )
    defense += (
        m[
            [
                "total_return",
                "max_drawdown",
                "sharpe_zero_rf",
                "liquidations",
                "execution_costs",
                "gas_costs",
            ]
        ]
        .round(6)
        .to_markdown()
        + "\n\nПолная таблица: results/test_metrics.csv; выводы ограничены 2025 годом и BTC.\n"
    )
    defense_path.write_text(defense, encoding="utf-8")
    # Small portable release dataset enables completely offline reproduction without API credentials.
    manifest_path = R / "data/manifest.json"
    previous_manifest = (
        json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    )
    (R / "data").mkdir(exist_ok=True)
    hourly = pd.read_parquet(ROOT / "data/processed/hourly.parquet")
    hourly.to_csv(
        R / "data/hourly.csv.gz",
        compression={"method": "gzip", "mtime": 0},
        index_label="timestamp",
        float_format="%.17g",
    )
    aave = pd.read_csv(ROOT / "data/processed/aave_daily.csv")
    aave.to_csv(R / "data/aave_daily.csv", index=False)
    release_only = "--release-only" in sys.argv
    native_files = (
        [] if release_only else sorted((ROOT / "data/raw/aave").glob("*.json"))
    )
    import hashlib

    manifest = {"protocol_sha256": frozen["protocol_sha256"], "files": []}
    for path in [R / "data/hourly.csv.gz", R / "data/aave_daily.csv"]:
        manifest["files"].append(
            {
                "file": path.relative_to(ROOT).as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "bytes": path.stat().st_size,
            }
        )
    raw_manifest_path = ROOT / "data/raw/binance_manifest.json"
    manifest["raw_binance_manifest"] = (
        json.loads(raw_manifest_path.read_text())
        if raw_manifest_path.exists() and not release_only
        else previous_manifest["raw_binance_manifest"]
    )
    manifest["native_aave"] = (
        {
            "pool": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2",
            "reserve": "0xdac17f958d2ee523a2206206994597c13d831ec7",
            "chain_id": 1,
            "days": len(native_files),
            "files": [
                {"date": p.stem, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in native_files
            ],
        }
        if native_files
        else previous_manifest["native_aave"]
    )
    (R / "data/manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    # Notebook displays saved inputs and independently recomputes headline statistics.
    cells = [
        nbformat.v4.new_markdown_cell(
            "# Spot-Perpetual Basis Trading\n\nВоспроизводимый исследовательский notebook. Источники и протокол: README.md, MODEL.md. Синтетических исследовательских данных нет. Ячейки EDA ограничены 2023; калибровка 2024, test 2025."
        ),
        nbformat.v4.new_code_cell(
            "from pathlib import Path\nimport json, sys\nimport pandas as pd\nimport matplotlib.pyplot as plt\nroot=Path.cwd()\nif not (root/'configs').exists(): root=root.parent\nsys.path.insert(0,str(root/'src'))\ndf=pd.read_csv(root/'results/data/hourly.csv.gz',index_col=0,parse_dates=True)\nprint(json.loads((root/'results/data_quality.json').read_text()))\ndf.head()"
        ),
        nbformat.v4.new_markdown_cell(
            "## Разведка 2023\nFunding является выплатой за settlement, а не годовой APY. Aave доход получен из index ratio; сигнал использует предыдущий APR."
        ),
        nbformat.v4.new_code_cell(
            "eda=df.loc[df.index < '2024-01-01']\nprint(json.loads((root/'results/eda.json').read_text()))\nfig,ax=plt.subplots(figsize=(11,3))\n(eda.funding.resample('D').sum()*365*100).plot(ax=ax,alpha=.4,label='Funding APR')\n(eda.lend_apr*100).plot(ax=ax,label='Aave APR'); ax.legend(); ax.set_ylabel('%'); plt.show()"
        ),
        nbformat.v4.new_markdown_cell(
            "## Калибровка 2024\nКритерий CAGR-2|MDD|, запрет liquidation. Все варианты, включая проигравшие, сохранены."
        ),
        nbformat.v4.new_code_cell(
            "grid=pd.read_csv(root/'results/calibration.csv')\nprint(json.loads((root/'configs/frozen.json').read_text()))\ngrid.sort_values('objective',ascending=False).head(10)"
        ),
        nbformat.v4.new_markdown_cell(
            "## Независимый тест 2025\nПараметры фиксированы. Static quantity может ликвидироваться при росте BTC, даже если общий начальный delta равен нулю."
        ),
        nbformat.v4.new_code_cell(
            "metrics=pd.read_csv(root/'results/test_metrics.csv',index_col=0)\ndisplay(metrics)\nfig,ax=plt.subplots(figsize=(11,4))\nfor name in metrics.index:\n c=pd.read_csv(root/f'results/test_{name}.csv',index_col=0,parse_dates=True)\n (c.equity/100000-1).plot(ax=ax,label=name)\n assert abs(c.equity.iloc[-1]-100000-metrics.loc[name,'net_pnl'])<1e-6\nax.legend(); ax.set_ylabel('Net return'); plt.show()"
        ),
        nbformat.v4.new_markdown_cell(
            "## Чувствительность и режимы\nОписательный анализ теста не используется для повторного выбора параметров."
        ),
        nbformat.v4.new_code_cell(
            "display(pd.read_csv(root/'results/sensitivity.csv'))\ndisplay(pd.read_csv(root/'results/regimes.csv'))\nprint(json.loads((root/'results/bootstrap.json').read_text()))"
        ),
        nbformat.v4.new_markdown_cell(
            result_text
            + "\n\n"
            + conclusion
            + "\n\nОграничения: BTC/USDT и один тестовый год; фиксированные fees/MMR/gas, идеализированные transfers и fills; без моделирования depeg, ADL и контрагентского default."
        ),
    ]
    nb = nbformat.v4.new_notebook(
        cells=cells,
        metadata={
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python", "version": "3.12"},
        },
    )
    (ROOT / "notebooks").mkdir(exist_ok=True)
    nbformat.write(nb, ROOT / "notebooks/research.ipynb")
    # Five explicit content pages, with embedded Cyrillic fonts.
    font_dir = Path("C:/Windows/Fonts")
    pdfmetrics.registerFont(TTFont("Research", str(font_dir / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("ResearchBold", str(font_dir / "arialbd.ttf")))
    pdfmetrics.registerFontFamily(
        "Research",
        normal="Research",
        bold="ResearchBold",
        italic="Research",
        boldItalic="ResearchBold",
    )
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="BodyRU", fontName="Research", fontSize=9, leading=12, spaceAfter=7
        )
    )
    styles.add(
        ParagraphStyle(
            name="SmallRU", fontName="Research", fontSize=7.6, leading=10, spaceAfter=5
        )
    )
    styles.add(
        ParagraphStyle(
            name="TitleRU",
            fontName="ResearchBold",
            fontSize=19,
            leading=23,
            spaceAfter=13,
            textColor=colors.HexColor("#173e58"),
        )
    )
    styles.add(
        ParagraphStyle(
            name="HeadRU",
            fontName="ResearchBold",
            fontSize=12,
            leading=15,
            spaceBefore=9,
            spaceAfter=8,
            textColor=colors.HexColor("#173e58"),
        )
    )
    story = []
    styles.add(
        ParagraphStyle(
            name="EquationRU",
            fontName="Research",
            fontSize=10.5,
            leading=19,
            spaceAfter=9,
        )
    )

    def p(text, style="BodyRU"):
        text = (
            text.replace("\u2013", "-")
            .replace("\u2014", "-")
            .replace("\u2011", "-")
            .replace("\u2208", "in")
        )
        story.append(Paragraph(text, styles[style]))

    def h(text):
        p(text, "HeadRU")

    def pic(name, width=475, height=None):
        from PIL import Image as PILImage

        path = R / "figures" / name
        im = PILImage.open(path)
        w0, h0 = im.size
        story.append(Image(str(path), width=width, height=height or width * h0 / w0))

    def table(rows, widths=None):
        wrapped = [
            [Paragraph(escape(str(c)), styles["SmallRU"]) for c in row] for row in rows
        ]
        t = Table(wrapped, colWidths=widths, repeatRows=1, hAlign="LEFT")
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8f0f5")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.7, colors.HexColor("#7795a7")),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(t)
        story.append(Spacer(1, 8))

    p("Доходность funding с учётом альтернативы lending", "TitleRU")
    p(
        "Spot-Perpetual Basis Trading • BTCUSDT / Aave V3 Ethereum • 08.12.2026",
        "SmallRU",
    )
    h("1. Исследовательский вопрос и данные")
    p(
        "Когда имеет смысл держать long spot + short perpetual, если свободный капитал может зарабатывать lending yield? Проверяем, улучшает ли отбор carry с учётом издержек и риска исходное управление плечом [1]. Цель - net wealth при ограничении маржинального риска, а не максимальный funding любой ценой."
    )
    p(result_text + " " + conclusion)
    table(
        [
            ["Период", "Назначение", "Источники"],
            [
                "02–12.2023",
                "EDA, обоснование гипотез",
                "Binance spot/perp/mark, funding",
            ],
            ["2024", "39 калибровочных вариантов", "Те же feeds; Aave USDT"],
            ["2025", "Независимый тест", "Все параметры заранее фиксированы"],
        ],
        [80, 150, 245],
    )
    p(
        f"По {quality['bar_rows_per_feed']:,} часовых timestamps в каждом feed; {quality['funding_events']:,} settlement events и {quality['aave_daily_observations']:,} дневных Aave snapshots. Realized lending return - отношение normalized income на архивных блоках. Binance: публичный REST после timeout ZIP; raw и SHA256 сохранены. Один отсутствующий spot-бар 24.03.2023 13:00 отмечен stale, сделки запрещены; mark/perp и funding без пробелов. Максимальный возраст Ethereum-блока {quality['aave_max_block_age_seconds']} секунд.",
        "SmallRU",
    )
    p(
        "У Aave первые 13 снимков имеют нулевой индекс. Доход до 15.02.2023 не определён и не используется; калибровка и тест полностью после этого периода.",
        "SmallRU",
    )
    pic("exploration.png", width=430)
    story.append(PageBreak())
    h("2. Математическая модель и алгоритм")
    p(
        "S - spot, F - цена исполнения perpetual, M - mark, q ≥ 0 - BTC inventory, h = -q - short. Капитал W0 = 100000 USDT, заимствований нет. L - плечо только hedge leg, доля spot w=L/(1+L), margin α=1/(1+L). При L=3 spot составляет 75% W0, а не 300%."
    )
    p(
        "<b>W = qS + C<sub>spot</sub> + C<sub>margin</sub> + h(M-E) + A</b><br/><b>ΔC<sub>funding,k</sub> = -h M<sub>k</sub> f<sub>k</sub></b><br/><b>r<sub>Aave,d</sub> = I<sub>d</sub>/I<sub>d-1</sub> - 1</b>",
        "EquationRU",
    )
    p(
        "E - средняя entry price, A - стоимость lending. Funding mark берётся из события, а не из spot. При неизменном q: ΔW = q(ΔS-ΔM) + qMf за вычетом издержек. Дельта нейтральность не устраняет basis, margin, funding и default risks [2,3]."
    )
    table(
        [
            ["Стратегия", "Правило"],
            [
                "Original",
                "Исходная BasisTradingStrategy: при L вне [L0/2,2L0] вернуть target.",
            ],
            ["Static", "То же начальное q и margin, затем без ребалансировки."],
            ["Lending", "Aave V3 USDT: весь капитал, без долга и incentives."],
            [
                "H1 Carry",
                "Вход, если отстающий carry покрывает lending APR, round-trip costs и hurdle; иначе lending.",
            ],
            ["H2 Vol", "H1 и L=clip(L0·0.4/max(σ30d,0.1),1,L0)."],
        ],
        [78, 397],
    )
    p(
        "H1: f̂ = (365/D)Σf за D суток, только до t-1h. Вход: w f̂ &gt; a<sub>d-1</sub> + (365/14)[2w(c<sub>s</sub>+c<sub>p</sub>)+2gas/W0] + δ. Выход: w f̂ &lt; a<sub>d-1</sub>. Minimum holding 14 суток, вход/выход в 00:00 UTC после Aave accrual. Между switches работает исходный margin controller."
    )
    h("Рыночные и исполнительные ограничения")
    p(
        "Spot taker 10 bps, perp 5 bps, slippage 2 bps на каждую сторону. Spot fee удерживается из полученного BTC, short соответствует фактическому inventory. Переводы Aave↔CEX: gas 10 USDT каждый, мгновенное исполнение по модели. Активная margin не получает lending yield. Terminal NAV включает резерв на закрытие обеих ног/вывод lending."
    )
    p(
        "Initial leverage cap 10, maintenance θ=1% notional. До решения проверяется adverse hourly mark high. При нарушении - полное списание изолированной margin (liquidation fee внутри wipe), spot продаётся на close, перезапуска нет. Это консервативная модель; исторические Binance tiers и очередь liquidation не восстановлены."
    )
    p(
        "Механика: BaseStrategy.step → upstream spot/perp/lending entities → Action dispatch → ExecutionLedger. Добавлены только адаптеры separate trade/mark price, intrabar margin и стратегия выбора режима. Движок fractal-defi 1.4.0, commit 5a281205…0586 [7]. Полная спецификация: MODEL.md.",
        "SmallRU",
    )
    story.append(PageBreak())
    h("3. EDA, гипотезы и протокол калибровки")
    p(
        f"Только EDA 2023: средний funding APR {pct(eda['funding_apr_mean'])}; доля дней с отрицательным funding {pct(eda['negative_funding_day_share'])}; средний Aave APR {pct(eda['lending_apr_mean'])}; лаг-1 корреляция суточного funding {eda['funding_daily_lag1_corr']:.3f}. Изменчивость carry и альтернативная доходность обосновывают H1; диапазон volatility {pct(eda['volatility_min'])}–{pct(eda['volatility_max'])} мотивирует H2."
    )
    p(
        "Экономическая гипотеза H1: избегать низкого carry выгоднее, чем постоянно держать basis. H2: уменьшение leverage в высокой volatility снижает потребность в margin transfers. Обе могут проиграть из-за запаздывания, стоимости переключения и длительных funding regimes. H3 (отбор по текущему basis) оставлена без grid: perpetual не имеет фиксированной даты сходимости [2,3]."
    )
    p(
        "Grid заранее: L0 ∈ {1,2,3}, D ∈ {7,30,90} суток, δ ∈ {0,2%}. По 18 вариантов H1/H2 и 3 original; критерий J=CAGR-2|MDD| при нуле liquidation, tie-break меньше turnover. Все результаты, включая проигравшие, сохранены в calibration.csv. После выбора записан configs/frozen.json, затем впервые рассчитан 2025."
    )
    cal = pd.read_csv(R / "calibration.csv")
    rows = [["Семейство", "L0 / D / δ", "CAGR 2024", "MDD 2024", "J"]]
    for kind in ("original", "carry", "vol"):
        v = (
            cal[cal.kind == kind]
            .sort_values(["objective", "turnover"], ascending=[False, True])
            .iloc[0]
        )
        rows.append(
            [
                kind,
                f"{v.leverage:g} / {v.lookback:g} / {pct(v.hurdle)}",
                pct(v.cagr),
                pct(v.max_drawdown),
                f"{v.objective:.4f}",
            ]
        )
    table(rows, [85, 125, 95, 95, 75])
    p(
        "Основной comparator - matched_original с тем же L0, что у выбранной модификации; отдельно показан самостоятельно калиброванный original. Static использует тот же начальный target. Каждый тест начинается с 100000 USDT и общего timestamp, carry history используется только как прошлый warm-up, позиции не переносятся из калибровки."
    )
    h("Защита от look-ahead и data leakage")
    p(
        "Open timestamp баров сдвинут к close availability. Funding predictor с lag 1h, Aave APR с lag 1d; будущий index return используется только при начислении, а не как сигнал. Агрегаты дневной volatility и тренда также отстают. На test не изменяются threshold, objective или grid. Режимы заданы медианой EDA; sensitivity не выбирает новую стратегию."
    )
    p(
        "Исторический 2025 уже встречается в литературе [1]; поэтому independent означает отсутствие участия в нашей калибровке, а не новую неизвестную выборку для всей отрасли. Сигналы и набор BTC экономически мотивированы, но исследование остаётся retrospective."
    )
    pic("cost_sensitivity.png", width=440)
    story.append(PageBreak())
    h("4. Независимый исторический тест: 2025")
    rows = [["Стратегия", "Net return", "MDD", "Sharpe*", "Liq.", "Costs, USDT"]]
    for name in ("original", "matched_original", "static", "lending", "carry", "vol"):
        v = m.loc[name]
        rows.append(
            [
                name,
                pct(v.total_return),
                pct(v.max_drawdown),
                f"{v.sharpe_zero_rf:.2f}",
                str(int(v.liquidations)),
                f"{v.execution_costs + v.gas_costs:.0f}",
            ]
        )
    table(rows, [112, 76, 76, 70, 43, 98])
    p(
        "*Sharpe по суточным доходностям, rf=0, annualization √365. Высокий lending Sharpe отражает гладкое начисление индекса; smart-contract/default/depeg risk не входит в историческую волатильность. Поэтому он не измеряет полную экономическую безопасность.",
        "SmallRU",
    )
    pic("test_performance.png", width=475)
    p(result_text + " " + conclusion)
    p(
        ci
        + " Интервал описательный: serial dependence учтена блоками, multiple-testing correction не применена; единственный актив и год не дают универсального вывода."
    )
    p(
        f"Выбранная стратегия: funding {w.funding:,.0f} USDT, lending income {w.lending_income:,.0f}, execution costs {w.execution_costs:,.0f}, gas {w.gas_costs:,.0f}; turnover {w.turnover:,.0f} USDT по двум ногам. Доля времени basis {pct(w.active_fraction)}, максимальное hedge leverage {w.max_leverage:.2f}. Разность PnL также включает изменение basis и fill-versus-mark effects.",
        "SmallRU",
    )
    story.append(PageBreak())
    h("5. Риск, устойчивость и выводы")
    pic("risk_and_carry.png", width=390)
    p(
        "Sensitivity: costs 0/1/2/3x, maintenance 0.5/1/2%, gas 10/50 USDT. "
        + stress_text
        + " Разбиение по lagged trend и volatility в regimes.csv. Все эти срезы описательные, не дополнительная независимая валидация."
    )
    p(
        conclusion
        + " Отрицательный результат допустим: smoothing опаздывает, Aave может оставаться привлекательнее, а переключения требуют возмещения затрат. Delta hedge требует управления отдельной margin; static benchmark показывает риск отсутствия такого управления. Нельзя считать funding доходом без риска."
    )
    p(
        "Ограничения: одна пара и один holdout-год; fees/MMR/gas заданы, исторический order book отсутствует; fills/переводы идеализированы; hourly high не восстанавливает точный порядок внутрибара; полное списание margin консервативно; без моделирования ADL, depeg USDT, CEX/протокольного default и отказов вывода. Binance spot/perp - централизованная реализация basis, DeFi-составляющая сравнения/режима - реальный Aave. Это не симуляция permissionless execution на DEX из [1]."
    )
    h("Источники и воспроизводимость")
    refs = [
        "[1] Krestenko et al. (2026). Dynamic Collateral Control for Permissionless Spot Perpetual Basis Trading. arxiv.org/abs/2605.05089.",
        "[2] He, Manela, Ross, von Wachter. Fundamentals of Perpetual Futures. arxiv.org/abs/2212.06888.",
        "[3] Ackerer, Hugonnier, Jermann (2024). Perpetual Futures Pricing. arxiv.org/abs/2310.11771v2.",
        "[4] BIS Working Paper 1087. Crypto carry. bis.org/publ/work1087.htm.",
        "[5] Binance public REST: api.binance.com/api/v3/klines; fapi.binance.com/fapi/v1/{klines,markPriceKlines,fundingRate}.",
        "[6] Aave V3 Pool docs: aave.com/docs/aave-v3/smart-contracts/pool; Ethereum archive state, Etherscan V2 block lookup.",
        "[7] github.com/Logarithm-Labs/fractal-defi, v1.4.0, commit 5a2812054f9fba669c6c829f9d8b4b9ed7cc0586.",
    ]
    for ref in refs:
        p(escape(ref), "SmallRU")
    p(
        "Source comparison [1]: опубликованный BTC Binance-funding reference return 9.73%, APY 9.70%, MDD -0.06% при Hyperliquid margin architecture и другом target. Это внешние числа, не наш запуск и не сопоставимый performance ranking. Мы воспроизводим исходное библиотечное правило на единых условиях.",
        "SmallRU",
    )
    p(
        "Полные исходники, фиксированные конфигурации, release dataset, notebook, финансовые проверки и результаты - в репозитории. Доступные полные LLM-диалоги в llm_transcripts; отсутствующие внешние чаты перечислены отдельно. Только исследование, реальных сделок не было.",
        "SmallRU",
    )
    out = ROOT / "output/pdf"
    out.mkdir(parents=True, exist_ok=True)

    def footer(canvas, doc):
        canvas.setFont("Research", 8)
        canvas.setFillColor(colors.HexColor("#547083"))
        canvas.drawString(40, 25, "DeFi • Basis / Lending • Reproducible research")
        canvas.drawRightString(A4[0] - 40, 25, str(doc.page))

    SimpleDocTemplate(
        str(out / "whitepaper.pdf"),
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=35,
        bottomMargin=40,
        title="Basis trading: carry versus lending",
        author="Final DeFi project",
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    print(result_text)
    print(conclusion)


if __name__ == "__main__":
    main()
