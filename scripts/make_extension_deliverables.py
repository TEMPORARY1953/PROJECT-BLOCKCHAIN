"""Generate the Russian V2 whitepaper, results summary, and review notebook."""

import json
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib
import nbformat as nb
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results/extension"
F = R / "figures"
OUT = ROOT / "output/pdf/whitepaper-v2.pdf"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def pc(value):
    return f"{100 * value:.2f}"


def policy_table(metrics):
    labels = {
        "original": "Исходная",
        "static": "Static",
        "lending": "Aave",
        "carry": "H1",
        "vol": "H2",
        "risk_111": "H4+H5+H6",
        "forecast_sma_fixed": "SMA, 14д",
        "forecast_fixed": "H7, 14д",
        "forecast_adaptive": "H7+H8",
    }
    rows = [
        [
            "Правило",
            "PnL, USDT",
            "CAGR, %",
            "MDD, %",
            "Sharpe",
            "Оборот/W0",
            "Расходы¹",
            "L max",
        ]
    ]
    for name, label in labels.items():
        m = metrics.loc[name]
        rows.append(
            [
                label,
                f"{m.net_pnl:,.0f}",
                pc(m.cagr),
                pc(m.max_drawdown),
                f"{m.sharpe_zero_rf:.2f}",
                f"{m.turnover / 100000:.2f}",
                f"{m.execution_costs + m.gas_costs:,.0f}",
                f"{m.max_leverage:.2f}",
            ]
        )
    return rows


def main():
    m = pd.read_csv(R / "holdout_metrics.csv").set_index("policy")
    stress = pd.read_csv(R / "stress.csv")
    ci = pd.read_csv(R / "paired_bootstrap.csv").query("block == 14")
    cal = load_json(ROOT / "configs/extension_frozen.json")
    g = load_json(R / "gate_2025_replay.json")
    receipt = load_json(R / "holdout_receipt.json")
    quality = load_json(ROOT / "results/data/extension_manifest.json")
    grid = pd.read_csv(R / "gate_2025_grid.csv").query(
        "amortization_days == 14 and trading_cost_multiplier == 1"
    )
    cov = pd.read_csv(R / "tail_coverage.csv")
    forecast = pd.read_csv(R / "forecast_holdout.csv")
    episodes = pd.read_csv(R / "forecast_episodes.csv")
    start, end = receipt["start"][:10], receipt["end"][:10]
    forecasts = forecast.pivot(index="horizon", columns="model", values="rmse_bps")
    ablation = m.loc[m.index.str.startswith("risk_")]
    risk, original, lending = (
        m.loc[name] for name in ("risk_111", "original", "lending")
    )
    adaptive, fixed = (m.loc[name] for name in ("forecast_adaptive", "forecast_fixed"))
    cutoff = cal["risk_rules"]
    coverage = cov.loc[
        (cov.nominal_probability == cutoff["probability"]) & (cov.spacing_hours > 1)
    ].iloc[0]
    h1_gap, h2_gap = grid.maximum_gap_pp.tolist()
    ci_risk, ci_forecast = [
        ci.loc[ci.policy == s].iloc[0] for s in ("risk_111", "forecast_adaptive")
    ]

    def ci_text(value):
        return f"{value.annualized_diff_pp:+.2f} п.п., ДИ [{value.ci_low_pp:+.2f}; {value.ci_high_pp:+.2f}]"

    outcome_risk = (
        "подтверждено"
        if ci_risk.ci_low_pp > 0 and risk.liquidations == 0
        else "не подтверждено"
    )
    outcome_forecast = (
        "подтверждено"
        if ci_forecast.ci_low_pp > 0 and adaptive.liquidations == 0
        else "не подтверждено"
    )
    audit_text = (
        f"При L=3 доля spot 0,75. Порог H1 равен a + 7,43 п.п. торговых затрат + 0,52 п.п. gas в годовом выражении. "
        f"На {int(grid.decision_days.iloc[0])} проверках в полночь лучшая разность «сигнал минус порог» достигла "
        f"{h1_gap:+.2f} п.п. для H1 и {h2_gap:+.2f} для H2. Максимум прогноза funding до масштабирования "
        f"{pc(g['max_expected_funding_apr'])}%. Самый короткий расчётный break-even {g['min_profitable_horizon_in_days']:.2f} суток."
    )
    replay_text = (
        f"Почасовые equity, начисления, позиции и расходы совпали. При нулевых торговых издержках и неизменном gas "
        f"H1 держит basis {pc(g['carry_14d_0x']['active_fraction'])}% часов. Если амортизировать расходы на 30 дней при "
        f"прежнем минимуме удержания 14 дней, H1 даёт {pc(g['carry_30d_amortization_14d_minimum']['total_return'])}% "
        f"против {pc(g['carry_14d_1x']['total_return'])}% Aave. Порог объясняет отсутствие сделок, "
        "а положительный сигнал в контрфакте не гарантирует избытка фактических выплат."
    )
    risk_text = (
        f"Полная risk-policy даёт {pc(risk.total_return)}% net против {pc(original.total_return)}% исходной "
        f"и {pc(lending.total_return)}% Aave. Максимальное плечо {risk.max_leverage:.2f}× против {original.max_leverage:.2f}×, "
        f"ликвидаций {int(risk.liquidations)}. Парная разница {ci_text(ci_risk)}. Превосходство по доходности {outcome_risk}."
    )
    forecast_text = (
        f"H7+H8 даёт {pc(adaptive.total_return)}% net против {pc(fixed.total_return)}% фиксированного H7. "
        f"Basis активен {pc(adaptive.active_fraction)}% часов, входы по горизонтам {adaptive.horizon_entries}. "
        f"Парная разница {ci_text(ci_forecast)}. Превосходство {outcome_forecast}."
    )
    tail_text = (
        f"При номинальном хвосте {pc(coverage.nominal_probability)}% исторический квантиль превышен в "
        f"{int(coverage.exceedances)} из {int(coverage.windows)} неперекрывающихся 7-дневных окон. "
        "Это проверка распределения ценового максимума. Ликвидации зависят и от действий стратегии."
    )
    a0, h4, h5 = (m.loc[f"risk_{bits}"] for bits in ("000", "100", "010"))
    component_text = (
        f"H4 снизила максимальное плечо с {a0.max_leverage:.2f}× до {h4.max_leverage:.2f}×. "
        f"H5 отдельно увеличила число ребалансировок с {int(a0.rebalances)} до {int(h5.rebalances)}, "
        f"снизив оборот с {a0.turnover / 1000:.0f} до {h5.turnover / 1000:.0f} тыс. USDT. "
        f"H5 отдельно дала {pc(h5.total_return)}% net. У H6 было {int(risk.cap_actions)} "
        "принудительных вмешательств в полной стратегии на holdout. Добавление H6 не изменило ни одной из четырёх траекторий."
    )
    if len(episodes) == 1:
        e = episodes.iloc[0]
        episode_text = (
            f"Единственная позиция H7+H8 длилась {e.days:.0f} суток, "
            f"{e.opened_utc[:10]}–{e.closed_utc[:10]}. Funding +{e.funding_usdt:.0f} USDT, "
            f"торговые издержки и gas {e.execution_cost_usdt + e.gas_usdt:.0f} USDT, "
            f"результат относительно Aave на этом интервале {e.delta_vs_lending_usdt:+.0f} USDT. "
        )
    else:
        episode_text = "Входы и выходы приведены в forecast_episodes.csv. "
    forecast_errors = (
        f"Ridge выиграла отбор 2024 на четырёх горизонтах. В 2026 на 30 сутках у неё "
        f"RMSE {forecasts.loc[30, 'ridge']:.2f} б.п. против {forecasts.loc[30, 'ema']:.2f} у EMA. "
        "Смена ранжирования и положительный 30-дневный bias Ridge ограничивают переносимость модели."
    )
    summary = (
        f"# Результаты V2\n\nНезависимый интервал {start}–{end} UTC. Обучение 2023, калибровка 2024.\n\n"
        f"## Аудит 2025 post-hoc\n\n{audit_text}\n\n{replay_text}\n\n"
        "![Входной порог](figures/gate_2025.png)\n\n"
        f"## Holdout\n\n{risk_text}\n\n{forecast_text}\n\n{episode_text}{forecast_errors}\n\n{tail_text}\n\n"
        + m[
            [
                "net_pnl",
                "total_return",
                "cagr",
                "max_drawdown",
                "sharpe_zero_rf",
                "turnover",
                "execution_costs",
                "gas_costs",
                "max_leverage",
                "liquidations",
                "active_fraction",
            ]
        ]
        .round(5)
        .to_markdown()
        + "\n\n![Доходность и плечо](figures/holdout.png)\n\n"
        f"## Разложение H4–H6\n\n{component_text}\n\n"
        + ablation[
            [
                "total_return",
                "max_leverage",
                "rebalances",
                "execution_costs",
                "funding",
                "liquidations",
            ]
        ]
        .round(5)
        .to_markdown()
        + "\n\nПолная таблица использует общий механизм fee-adjusted исполнения для восьми вариантов. "
        "Сравнение с исходной стратегией включает и изменение точности достижения плеча.\n\n"
        "![Факториальное сравнение](figures/ablation.png)\n\n"
        "## Ошибки прогноза и чувствительность\n\nRMSE накопленного funding в б.п.\n\n"
        + forecasts.round(2).to_markdown()
        + "\n\n"
        + stress[["scenario", "policy", "total_return", "max_leverage", "liquidations"]]
        .round(5)
        .to_markdown()
        + "\n\nРежимы — regimes.csv. Парные интервалы для 7/14/30 суток — paired_bootstrap.csv. "
        "Sharpe с нулевой безрисковой ставкой для плавной маркировки Aave отражает модель индекса. Она исключает риск depeg и сбой протокола.\n"
    )
    (R / "SUMMARY.md").write_text(summary, encoding="utf-8")
    notebook()

    fonts = Path("C:/Windows/Fonts")
    regular, bold = (fonts / "arial.ttf", fonts / "arialbd.ttf")
    if not regular.exists():
        regular = Path(matplotlib.get_data_path()) / "fonts/ttf/DejaVuSans.ttf"
        bold = regular.with_name("DejaVuSans-Bold.ttf")
    pdfmetrics.registerFont(TTFont("Body", str(regular)))
    pdfmetrics.registerFont(TTFont("Bold", str(bold)))
    navy, teal, ink = [colors.HexColor(c) for c in ("#13273A", "#10655D", "#223342")]
    base = ParagraphStyle(
        "base",
        fontName="Body",
        fontSize=10.4,
        leading=14.5,
        textColor=ink,
        spaceAfter=8,
    )
    small = ParagraphStyle(
        "small", parent=base, fontSize=8.5, leading=11.4, spaceAfter=5
    )
    title = ParagraphStyle(
        "title",
        parent=base,
        fontName="Bold",
        fontSize=25,
        leading=29,
        textColor=navy,
        spaceAfter=12,
    )
    heading = ParagraphStyle(
        "heading",
        parent=base,
        fontName="Bold",
        fontSize=13.0,
        leading=17.0,
        textColor=teal,
        spaceBefore=8,
        spaceAfter=5,
    )
    story = []

    def paragraph(value, style=base):
        story.append(Paragraph(escape(value), style))

    def chart(name, height):
        story.append(
            Image(str(F / name), width=507, height=height, kind="proportional")
        )

    def table(rows, widths=None):
        block = Table(rows, colWidths=widths, hAlign="LEFT", repeatRows=1)
        block.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), "Bold"),
                    ("FONTNAME", (0, 1), (-1, -1), "Body"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("BACKGROUND", (0, 0), (-1, 0), navy),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.HexColor("#EDF5F4"), colors.white],
                    ),
                    ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(block)

    paragraph("Spot–perpetual basis trading", title)
    paragraph("Порог входа, залог и адаптивная ребалансировка", heading)
    paragraph(
        "Учебное исследование DeFi • BTCUSDT Binance и Aave V3 Ethereum USDT • декабрь 2026",
        small,
    )
    paragraph(
        "Исследуем, может ли управление залогом и прогнозирование funding улучшить результат полностью оплаченной spot-позиции с равным short perpetual. Цель — net PnL и контроль маржинального риска при ограниченном капитале. Источники результата — funding и изменение спреда двух ног, а для свободного капитала — начисления Aave."
    )
    paragraph("Почему три стратегии совпали в 2025", heading)
    paragraph(audit_text)
    paragraph(replay_text)
    chart("gate_2025.png", 318)
    paragraph(
        "Рис. 1. Вверху порог входа и ожидаемый carry. Внизу число полуночных сигналов при изменении торговых издержек и горизонта амортизации. 2025 год используется только post-hoc.",
        small,
    )
    story.append(PageBreak())

    paragraph("Математическая модель", title)
    paragraph("Две ноги и учёт капитала", heading)
    paragraph(
        "В начале 100 000 USDT. Spot S и short perpetual размера q BTC. Маржинальная equity E включает collateral и нереализованный PnL по mark M. Цена исполнения perpetual F. Изменение equity без сделок q(ΔS−ΔM)+q M(k) f(k). L=qM/E и целевая доля spot около L/(1+L). Aave начисляется по дневному отношению normalized income. Gas 10 USDT за вход или выход из Aave. Комиссии 10 б.п. spot и 5 б.п. perp, slippage 2 б.п. на каждую ногу и сторону."
    )
    paragraph("H4–H6. Risk-Aware Adaptive Rebalancing", heading)
    paragraph(
        "При росте mark на j и funding-дебете bN equity короткой позиции после движения равна N(1/L−j−b). Maintenance равен θN(1+j), где θ=1%. Из квантиля Q максимумов роста mark за 7 суток следует Lcap=1/[θ(1+Q)+Q+b]. Используем историю 180 суток с лагом 1 час, b=0,002. Цель L*=min(3, 0,8 Lcap). Коридор [0,5 L*, min(u L*, Lcap)], частичный reset B+ρ(L*−B) от нарушенной границы B. Открытие и resize учитывают комиссии и F−M, количество spot равно модулю short."
    )
    paragraph("H7–H8. Прогноз накопленной выгоды", heading)
    paragraph(
        "Y(h)=Σ f(k) на (t,t+h]. Оцениваем Y(h) с помощью SMA, EMA, прямой AR(3) и Ridge на горизонтах 1/7/14/30 суток. Выгода G(h)=w Ŷ(h)−a h/365−2[w(c_spot+c_perp)+gas/A], где A — текущий Aave-депозит. H7 использует h=14. H7+H8 максимизирует G(h)/h по 14 и 30 суткам и входит при положительной выгоде. Выход после 7 суток при 7-дневном прогнозе ниже Aave opportunity cost."
    )
    paragraph("Порядок событий", heading)
    paragraph(
        "Сначала проверка adverse hourly mark против maintenance и выплата funding, затем решение. При ликвидации списывается изолированная маржа, остаток spot продаётся на ближайшем доступном close. Риск-модель V2 исполняет сигнал на часовом close. Реализация использует BaseStrategy.step, SimpleSpotExchange, SimplePerpEntity и SimpleLendingEntity в fractal-defi [7]. В конце рассчитана стоимость закрытия по F и вывода Aave."
    )
    story.append(PageBreak())

    paragraph("Данные и калибровка", title)
    paragraph(
        f"Binance Spot и USD-M BTCUSDT [5]. Спот, perp и mark OHLC 1h, ставки и settlement mark из funding history. Aave V3 Ethereum USDT [6], getReserveNormalizedIncome и supply APR в последнем блоке перед 00:00 UTC. В расширении {quality['hours_per_feed']} часовых строк на поток, {quality['funding_events']} funding events и {quality['aave_snapshots']} Aave снимков. Максимальное отставание Ethereum-блока {quality['aave_max_block_age_seconds']} с. Данные и хеши помещены в репозиторий."
    )
    paragraph("Хронологическая проверка", heading)
    paragraph(
        f"Коэффициенты обучены на 2023, выбор по 2024, 2025 служит для post-hoc. Независимый интервал {start} — {end} UTC. Критерий риск-сетки: максимальный CAGR − 2|MDD| при нуле ликвидаций. Выбран u={cutoff['high_multiple']}, ρ={cutoff['fraction']}, квантиль с хвостом {pc(cutoff['probability'])}%. Выбор funding по RMSE 2024: Ridge на всех горизонтах. Издержки и критерии зафиксированы до holdout."
    )
    chart("eda.png", 256)
    paragraph(
        "Рис. 2. Данные разработки. Дневной lag-1 funding 0,83 в 2023. Высокая автокорреляция помогает кратким горизонтам, но меняется во времени.",
        small,
    )
    paragraph("Отбор кандидатов", heading)
    paragraph(
        "H9 отложена до моделирования стоимости перераспределения и риска портфеля. Для H10 OLS улучшает прогноз сужения базиса, но в 2024 ни одна ожидаемая выгода только от базиса не перекрывает 38 б.п. торгового round trip. H11 проверена как разрез результатов по заранее заданным состояниям рынка. Градиентный бустинг не выбран из-за размера выборки и пересечения целей."
    )
    story.append(PageBreak())

    paragraph("Независимый тест 2026", title)
    paragraph(risk_text)
    paragraph(forecast_text)
    paragraph(episode_text + forecast_errors, small)
    table(policy_table(m), [100, 64, 57, 55, 53, 65, 65, 48])
    paragraph(
        "¹ Trading fees, slippage и gas в USDT. Остальные метрики и события ликвидации в holdout_metrics.csv. Оборот включает обе ноги и терминальное закрытие. Sharpe рассчитан с нулевой безрисковой ставкой на дневных изменениях NAV.",
        small,
    )
    chart("holdout.png", 288)
    paragraph(
        "Рис. 3. Net NAV и плечо на закрытии часа. Плечо short зависит от изолированной маржи, даже если итоговый PnL портфеля мало меняется.",
        small,
    )
    story.append(PageBreak())

    paragraph("Что меняет результат", title)
    chart("ablation.png", 174)
    paragraph(
        "Рис. 4. Включение H4/H5/H6 закодировано тремя битами. Все восемь комбинаций используют единое исполнение. Основная конфигурация 111. Ряд 000 контролирует влияние самого перехода на resize с точным учётом издержек.",
        small,
    )
    paragraph(component_text)
    paragraph(tail_text)
    paragraph("Проверки устойчивости", heading)
    paragraph(
        "Два первичных сравнения имеют парные круговые 97,5%-интервалы Bonferroni, 4000 повторов, блок 14 дней. Длины 7/30 дней, комиссии ×0,5/×2, maintenance 0,5%/2% и рыночные режимы представлены в результатах. Один актив и один исторический test ограничивают обобщение. Исполнение по close предполагает нулевую задержку и пропорциональные издержки. Для Aave используется индекс начислений. Риски depeg, дефолта и сбоев перевода остаются за пределами модели."
    )
    paragraph("Опубликованный ориентир и источники", heading)
    paragraph(
        "[1] Krestenko et al., Dynamic Collateral Control, arXiv:2605.05089, табл. X. Для BTC и Binance funding опубликованы net return 9,73%, APY 9,70%, MDD −0,06% при Hyperliquid margin architecture и другом интервале. Это внешний ориентир, общий operational baseline реализован на том же BTC и тех же расходах, что кандидаты.",
        small,
    )
    paragraph(
        "[2] Ackerer et al., Perpetual Futures Pricing, arXiv:2310.11771. [3] BIS WP 1087, Crypto carry. [4] Holden & Holden, Optimal rebalancing of portfolios with transaction costs, doi:10.1080/17442508.2011.651219.",
        small,
    )
    paragraph(
        "[5] Binance Spot and USD-M Futures market data. [6] Aave V3 Pool documentation. [7] Logarithm-Labs/fractal-defi, commit 5a2812054f9fba669c6c829f9d8b4b9ed7cc0586. [8] Hyndman & Athanasopoulos, Forecasting: Principles and Practice, §5.10. Полные ссылки в docs/LITERATURE.md.",
        small,
    )

    def footer(canvas, doc):
        canvas.setStrokeColor(colors.HexColor("#BBD1D4"))
        canvas.line(44, 37, 551, 37)
        canvas.setFont("Body", 8)
        canvas.setFillColor(teal)
        canvas.drawString(44, 23, "BTCUSDT • исследовательский отчёт V2")
        canvas.drawRightString(551, 23, str(doc.page))

    SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=38,
        rightMargin=38,
        topMargin=38,
        bottomMargin=48,
        title="Spot–perpetual basis trading | V2",
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    print(OUT.relative_to(ROOT))


def notebook():
    v4 = nb.v4
    content = v4.new_notebook(
        cells=[
            v4.new_markdown_cell(
                "# BTCUSDT Spot–Perpetual | V2\n\n2023 обучение, 2024 калибровка, 2025 post-hoc, 2026 holdout. Ноутбук читает результаты независимого прогона и проверяет источники."
            ),
            v4.new_code_cell("""import hashlib, json
from pathlib import Path
import pandas as pd
from IPython.display import display, Image
r = Path('results/extension')
frozen = json.loads(Path('configs/extension_frozen.json').read_text())
receipt = json.loads((r / 'holdout_receipt.json').read_text())
assert hashlib.sha256(Path('configs/extension_frozen.json').read_bytes()).hexdigest() == receipt['lock_sha256']
display(frozen, receipt)"""),
            v4.new_markdown_cell(
                "## Инвариант 2025\n\nОбе стратегии начинают с Aave и ни разу не проходят базовый порог входа."
            ),
            v4.new_code_cell("""lending = pd.read_csv('results/test_lending.csv')
for name in ['carry', 'vol']:
    expected = pd.read_csv(f'results/test_{name}.csv')
    assert lending.equity.equals(expected.equity)
display(pd.read_csv(r/'gate_2025_grid.csv').query("amortization_days == 14"))
display(Image(filename=str(r/'figures/gate_2025.png'), width=780))"""),
            v4.new_markdown_cell("## Разработка сигнала и holdout"),
            v4.new_code_cell("""display(pd.read_csv(r/'forecast_calibration.csv').pivot(index='horizon', columns='model', values='rmse_bps').round(2))
display(pd.read_csv(r/'forecast_holdout.csv').pivot(index='horizon', columns='model', values='rmse_bps').round(2))
display(pd.read_csv(r/'tail_coverage.csv'))
display(Image(filename=str(r/'figures/holdout.png'), width=780))"""),
            v4.new_markdown_cell(
                "## Риски, чувствительность и абляция\n\nТри бита в имени risk_ обозначают H4, H5 и H6. Основные контрасты определены до обработки holdout."
            ),
            v4.new_code_cell("""m = pd.read_csv(r/'holdout_metrics.csv').set_index('policy')
display(m[['net_pnl','cagr','max_drawdown','max_leverage','rebalances','liquidations','execution_costs']].round(4))
display(pd.read_csv(r/'paired_bootstrap.csv').round(4))
display(pd.read_csv(r/'stress.csv')[['scenario','policy','total_return','max_leverage','liquidations']].round(4))
display(pd.read_csv(r/'regimes.csv').query("policy in ['original','risk_111']"))
display(Image(filename=str(r/'figures/ablation.png'), width=780))"""),
            v4.new_markdown_cell(
                "Ограничения интерпретации описаны в MODEL.md и docs/EXTENSION_PROTOCOL.md. Для полного пересчёта см. README.md."
            ),
        ],
        metadata={
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            }
        },
    )
    nb.write(content, ROOT / "notebooks/extension.ipynb")


if __name__ == "__main__":
    main()
