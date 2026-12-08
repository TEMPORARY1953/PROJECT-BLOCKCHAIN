# Литература и связь с исследованием

Источники проверены онлайн 08.12.2026. Числа из чужих статей отделены от наших запусков.

1. Krestenko A., Butov M., Berezovskiy R., Bolotin D. (2026).
   [Dynamic Collateral Control for Permissionless Spot Perpetual Basis Trading](https://arxiv.org/abs/2605.05089), v1.
   Ключевой источник из задания. Положение капитала между spot и margin управляет
   solvency; верхняя граница зависит от carry и стоимости сделки. Раздел IX и
   приложение E: BTC Binance funding accumulated return 9.73%, APY 9.70%, MDD -0.06%,
   среднее плечо 4.41. Это опубликованный reference, не наш результат. Авторы
   используют Hyperliquid margin architecture и target около4.78, поэтому прямое
   ранжирование с нашим Binance execution и Aave было бы некорректным. Наш обязательный
   operational baseline - исходное правило BasisTradingStrategy на общих данных и
   издержках. Source reference дополнительно публикуется в whitepaper/итогах.
   Периоды статьи частично пересекаются; наш 2025 - независим от нашей калибровки,
   но не «неизвестен литературе». Мы не воспроизводим MC solvency problem статьи.
2. He S., Manela A., Ross O., von Wachter V.
   [Fundamentals of Perpetual Futures](https://arxiv.org/abs/2212.06888).
   Perpetual без даты погашения не обязан сходиться со spot; funding и frictions
   важны для оценки арбитража. Это обоснование separate mark/trade и издержек.
3. Ackerer D., Hugonnier J., Jermann U. (2024), v2.
   [Perpetual Futures Pricing](https://arxiv.org/abs/2310.11771).
   Funding связывает цены, но его будущая величина неопределённа; высокий текущий
   basis нельзя интерпретировать как гарантированную выплату.
4. [BIS Working Paper 1087: Crypto carry](https://www.bis.org/publ/work1087.htm).
   Carry связан со спросом на плечо и ограничениями арбитражного капитала;
   маржинальные требования и liquidation делают cash-and-carry рискованным.
   Данные и определения этого исследования не заменяют наши метрики.
5. [Binance USD-M market data API](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History).
   FundingHistory возвращает event time, fundingRate и связанный markPrice.
   Spot /api/v3/klines; futures /fapi/v1/klines и /fapi/v1/markPriceKlines.
6. [Aave V3 Pool](https://aave.com/docs/aave-v3/smart-contracts/pool).
   Используем getReserveNormalizedIncome и getReserveData исторического Ethereum state.
   Index ratio измеряет начисленный доход, APR не подменяется APY.
7. [fractal-defi, закреплённый commit](https://github.com/Logarithm-Labs/fractal-defi/tree/5a2812054f9fba669c6c829f9d8b4b9ed7cc0586).
   Version1.4.0, BaseStrategy, исходная basis strategy и simple entities.
   См. docs/FRACTAL_REVIEW.md и src/basis_project/engine.py.

Направление Tau-Reset и статьи AMM из задания не используются: это другое семейство.
Ни одна чужая доходность не принимается за независимо воспроизведённую.

## Связь с V2

8. Krestenko и соавторы, §V и §VIII-B. Барьер ликвидации в статье формулируется как first passage. Для операционного горизонта авторы рассматривают эмпирическую оценку по ресэмплированным путям, что обосновывает определение H6 через максимум mark. Наша оценка основана на 180 сутках наблюдённых перекрывающихся окон и дополнительно проверяется на непересекающихся окнах. [Текст статьи](https://arxiv.org/html/2605.05089v1)
9. Holden и Holden. Пропорциональные издержки создают область без торговли. При выходе из неё теоретическая модель допускает сделку до границы, фиксированные costs меняют положение точки возврата. H5 проверяет промежуточную точку в дискретном времени, с отдельным short и maintenance. [Optimal rebalancing of portfolios with transaction costs](https://doi.org/10.1080/17442508.2011.651219)
10. Hyndman и Athanasopoulos. Ошибки многошагового прогноза зависят от горизонта. Хронологические origins и запрет пересекающих границу обучения целей определяют наш протокол. Коэффициенты замораживаются после обучения на 2023, ежечасно обновляются только исторические признаки. [Forecasting: Principles and Practice](https://otexts.com/fpp3/tscv.html)
11. Ackerer, Hugonnier и Jermann. Связь цены perpetual с ценой spot обеспечивается формулой funding, но spread изменяется во времени. Это мотивирует проверку прогнозируемой части изменения базиса отдельно от выплаты. [Perpetual Futures Pricing](https://arxiv.org/abs/2310.11771)
