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

## December 2026 measurement audit

The extraction includes every reporting line within the date, bank-type and segment filters. All 9,655 input rows had line 5. The audit selects line 5 (the segment's own reporting line) and counts other lines separately to avoid adding future subtotals. Zero reported rows failed balance validation. A future reported row with an unusable balance is counted separately and excluded from valid calendar pairs.

For the four aging buckets use columns 5, 8, 12 and 14 (1–3, 3–6, 6–12 and over 12 months). Let B be their sum and A be gross minus current. A three-month-and-older bucket measure uses columns 8, 12 and 14 over gross. A strict day-count boundary requires the reporting instructions. Column 16 explicitly counts clients with more than 30 days in arrears. A borrower rate also needs a matching denominator of distinct clients. Combining client counts across banks or products can count the same person more than once. [SFC dictionary](https://www.datos.gov.co/api/views/rvii-eis8)

| Check on source decimal values | Rows |
| --- | ---: |
| A equals B exactly | 8,541 |
| Difference greater than zero and at most COP 1 | 1,013 |
| Absolute difference above COP 1 | 101 |
| Unusable or absent buckets | 0 |

Bank 7 has 251 nonzero differences and 55 above COP 1. Using binary floats and the test `abs((G-C)-sum(buckets)) > 1` reproduces the review's 122 flags. The decimal calculation gives 101. The largest absolute gap relative to gross is 3.99803 basis points (one basis point is 0.01 percentage points), corporativo, bank 7, March 2015. A exceeds B by COP 5,470,114,269.48. The source does not identify a cause. Retain both constructions and flag exceptions. The COP 1 threshold describes numerical size and carries no regulatory significance.

## Check against dated SFC releases

Use the archived July and August 2023 workbooks under [Saldos de cartera por producto](https://www.superfinanciera.gov.co/publicaciones/61036/). On the Total Sistema tab, column E is the aggregate for institution type 01. E302, E312 and E322 give Indicador por Mora for corporativo, empresarial and pymes. On Bancos, use columns whose institution prefix is 01 for comparisons by bank. The combined column on that tab also covers other institution types. Gross and current amounts are reported in pesos.

| Month | Segment | Published (%) | Snapshot sum(A) / sum(G) (%) | Snapshot minus published (bp) |
| --- | --- | ---: | ---: | ---: |
| Jul 2023 | Corporativo | 2.324597 | 2.336118 | +1.1522 |
| Jul 2023 | Empresarial | 4.759361 | 4.789792 | +3.0431 |
| Jul 2023 | Pymes | 8.612338 | 8.588416 | −2.3922 |
| Aug 2023 | Corporativo | 1.830492 | 1.841130 | +1.0638 |
| Aug 2023 | Empresarial | 4.945517 | 4.988762 | +4.3245 |
| Aug 2023 | Pymes | 8.588492 | 8.564456 | −2.4036 |

### Isolating the difference between releases

Within each archive, sum gross and current balances over individual bank columns with prefix 01 on the Bancos sheet. Blank balances contribute zero. The benchmark is the separately published *Indicador por Mora* cell on Total Sistema, column E. For these six cases, the largest absolute difference between $(\sum G-\sum C)/\sum G$ in the workbook and the published cell is $1.03\times10^{-9}$ basis points.

To isolate Banco de Occidente, start with the archived bank-level totals. Replace only bank 23's gross and current balances with their later values and recompute the ratio. This updates the numerator and denominator together. The six changes reproduce the signed differences in the preceding table to four decimals. The largest residual between this substituted ratio and the snapshot ratio is below $4.4\times10^{-13}$ basis points.

**Worked check.** In August 2023, the empresarial bank balances in the workbook yield 4.9455169013541%, and the published cell gives 4.9455169013520%. Substituting bank 23 moves the ratio up by 4.3244604843 basis points to 4.9887615062%. This accounts for the observed gap using a single bank's changed balances. The evidence identifies which inputs changed. It does not document the administrative reason or establish the target definition for every reporting date.

**Why the attribution works.** Let $P$ denote the published share, $W$ the reconstructed workbook share, $H$ the workbook share after substituting bank 23, and $S$ the later snapshot share. Adding and subtracting $W$ and $H$ gives $S-P=(W-P)+(H-W)+(S-H)$. The first term checks the formula within one publication. The second measures the effect of substituting the bank. The last captures remaining differences between vintages. Multiplying each term by 10,000 expresses the identity in basis points. The comparison command reports all three.

### Replay from a clean checkout

The canonical 2026 JSON snapshot is committed as gzip alongside the two original SFC workbooks. Both commands run offline from the repository root with standard Python:

```sh
snapshot=data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz
python3 scripts/coverage.py --replay "$snapshot"
python3 scripts/compare_archives.py "$snapshot"
```

The [manifest](coverage-2026-12-03.json) records the retrieval query, timestamp and SHA-256 of the uncompressed JSON bytes. The reader verifies that digest after decompression. The archive comparison checks each workbook against its pinned SHA-256. To compare with a future SFC vintage, run `python3 scripts/coverage.py --save data/raw` and pass the returned JSON path to the comparison command. Live extraction and separate caches remain available.
