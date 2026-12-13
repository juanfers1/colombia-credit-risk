"""Fetch and pin the two lending-rate sources the bridge test joins.

1. Formato 88, dataset yvb2-ppaa on datos.gov.co ("Tasas de Interés Activas -
   Informe Semanal"): weekly cells from May 2002 to June 2022 with bank, credit
   modality (unidad de captura), type, term bucket, effective annual rate, amount
   and number of loans, and no company-size field. Kept: banks (tipoentidad 1), the
   commercial unit (11), and the overdraft and business-card lines of unit 12,
   each bank-week-type-line aggregated over term buckets with amount weights.
2. From the current lending rates, w9zh-vetq (July 2022 on), only the two products
   of "Comercial ordinario" that Formato 88 reported outside the commercial
   modality: overdrafts and business cards, by bank, week and company size. The
   calibration snapshot already holds the totals, so the totals minus these rows
   are the rates on Formato 88's commercial scope.

It writes one gzipped JSON named by the SHA-256 of its uncompressed bytes.
Everything downstream (scripts/bridge.py) runs offline. See docs/learning/10-bridging-sources.md.
"""

import argparse
import gzip
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .calibration_fetch import RATE_FIRST, RATE_LAST, RATE_TYPES, RATES, months, query, stamp
else:
    from calibration_fetch import RATE_FIRST, RATE_LAST, RATE_TYPES, RATES, months, query, stamp
assert RATE_TYPES[0] == "Comercial ordinario"

ROOT = Path(__file__).resolve().parents[1]
DATASET = "yvb2-ppaa"
FIRST_YEAR, LAST_YEAR = 2002, 2022          # the dataset's span on 2026-12-07
PREFIX = "bridge-"
# Unit 12 lines that the current format reports inside "Comercial ordinario", and their current names.
OTHER_LINES = ("DESCUBIERTOS EN CUENTA CORRIENTE BANCARIA", "TARJETAS DE CREDITO EMPRESARIALES")
OUTSIDE_F88 = ("Sobregiro en cuenta corriente persona jurídica o persona natural", "Tarjeta de crédito empresarial")


def year_query(year):
    lines = ",".join(f"'{t}'" for t in OTHER_LINES)
    return ("select fechacorte, codigoentidad, unidad_de_captura, tipo, sum(montos) as amount, "
            "sum(tasaefectivaanual * montos) as rate_x_amount, sum(num_creditos_desembolsados) as loans, "
            "count(*) as rows "
            f"where tipoentidad=1 and (unidad_de_captura=11 or (unidad_de_captura=12 and tipo in ({lines}))) "
            f"and fechacorte >= '{year}-01-01T00:00:00' and fechacorte < '{year + 1}-01-01T00:00:00' "
            "group by fechacorte, codigoentidad, unidad_de_captura, tipo "
            "order by fechacorte, codigoentidad, unidad_de_captura, tipo limit 50000")


def product_query(year, month):
    start = f"{year}-{month:02d}-01T00:00:00"
    end = f"{year + month // 12}-{month % 12 + 1:02d}-01T00:00:00"
    products = ",".join(f"'{t}'" for t in OUTSIDE_F88)
    return ("select fecha_corte, codigo_entidad, tipo_de_cr_dito, tama_o_de_empresa, producto_de_cr_dito, "
            "sum(montos_desembolsados) as amount, sum(tasa_efectiva_promedio * montos_desembolsados) "
            "as rate_x_amount, sum(numero_de_creditos) as loans, count(*) as rows "
            f"where tipo_entidad=1 and fecha_corte >= '{start}' and fecha_corte < '{end}' "
            f"and tipo_de_cr_dito = '{RATE_TYPES[0]}' and producto_de_cr_dito in ({products}) "
            "group by fecha_corte, codigo_entidad, tipo_de_cr_dito, tama_o_de_empresa, producto_de_cr_dito "
            "order by fecha_corte, codigo_entidad, tipo_de_cr_dito, tama_o_de_empresa, producto_de_cr_dito "
            "limit 50000")


def pages(dataset, queries):
    updated, rows = stamp(dataset), []
    for q in queries:
        page = query(dataset, q, updated)
        if len(page) >= 50000:
            raise ValueError(f"{dataset}: a 50,000-row page is full; split the query")
        rows += page
    if stamp(dataset) != updated:
        raise ValueError(f"{dataset} changed while fetching; retry")
    return updated, rows


def fetch():
    now = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    updated, rows = pages(DATASET, [year_query(y) for y in range(FIRST_YEAR, LAST_YEAR + 1)])
    out = {"formato88": {"dataset": DATASET, "rows_updated_at": updated, "retrieved_utc": now(),
                         "query_template": year_query(LAST_YEAR), "units": {"amount": "thousands of COP"},
                         "rows": rows}}
    updated, rows = pages(RATES, [product_query(*ym) for ym in months(RATE_FIRST, RATE_LAST)])
    out["outside_f88_products"] = {"dataset": RATES, "rows_updated_at": updated, "retrieved_utc": now(),
                               "query_template": product_query(*RATE_LAST), "units": {"amount": "COP"},
                               "rows": rows}
    return out


def save(source, directory):
    data = (json.dumps(source, sort_keys=True, ensure_ascii=False, indent=0) + "\n").encode()
    digest = hashlib.sha256(data).hexdigest()
    path = directory / f"{PREFIX}{digest[:12]}.json.gz"
    path.write_bytes(gzip.compress(data, mtime=0))
    return path, digest


def load(path):
    """Load a pinned snapshot; the file name carries the first 12 hex digits of its SHA-256."""
    data = gzip.decompress(Path(path).read_bytes())
    digest = hashlib.sha256(data).hexdigest()
    if not Path(path).name.startswith(f"{PREFIX}{digest[:12]}"):
        raise ValueError("Bridge snapshot digest does not match its file name")
    return json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "data/reference")
    args = parser.parse_args()
    sources = fetch()
    path, digest = save(sources, args.out)
    print(json.dumps({"file": str(path), "sha256": digest,
                      **{k: {"rows": len(v["rows"]), "rows_updated_at": v["rows_updated_at"],
                             "retrieved_utc": v["retrieved_utc"]} for k, v in sources.items()}}, indent=1))


if __name__ == "__main__":
    main()
