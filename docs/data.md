# Public data and feasibility checkpoint

Primary source: Superintendencia Financiera de Colombia, Distribución de cartera por producto, [catalog and dictionary](https://www.datos.gov.co/d/rvii-eis8) and [JSON endpoint](https://www.datos.gov.co/resource/rvii-eis8.json).

Checked on 2026-12-03. The unfiltered dataset then contained 113,418 records and 141 distinct month-ends from January 2015 through September 2026. Use the fixed end date to compare results. The source can revise history.

The modeling panel uses tipo_entidad = 1 (banks), renglon = 5, and unicap 19 (corporativo), 20 (empresarial), or 21 (pymes). Keep positive gross balances and nonmissing current balances in [0, gross]. Use the reporting code, segment and month as the key. Reporting codes describe the public panel and may require mapping around mergers. Validate the candidate target (gross minus current) / gross against the applicable SFC reporting instructions before fitting a model.

| Segment | Distinct bank-months | Bank codes | Codes with all 141 months |
| --- | ---: | ---: | ---: |
| Corporativo | 3,052 | 26 | 18 |
| Empresarial | 3,189 | 26 | 19 |
| Pymes | 3,414 | 29 | 20 |

Across the segments: 9,655 unique keys and 29 bank codes. Eighteen codes have all months for all three segments. There are 9,404 observations with the same bank and segment at month t+3; 8,426 also have all twelve preceding months t−12 through t−1. These are historical coverage counts, before feature availability and economic-definition checks.

For later work: [SFC monthly releases](https://www.superfinanciera.gov.co/publicaciones/60950/) and [Banco de la República stability reports](https://www.banrep.gov.co/es/estabilidad-financiera/informes-especiales). Record each document's publication date when using it in a backtest. Public product balances identify arrears on outstanding portfolios. Margins and risk limits must be supplied separately as research assumptions.
