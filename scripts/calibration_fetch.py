"""Fetch and pin the public inputs for the allocation model: lending rates, CUIF accounts and CDT rates.

Each source is queried on datos.gov.co with a fixed SoQL aggregate, so the
snapshot holds the exact rows the query returned. `fetch` writes one gzipped
JSON file named by the SHA-256 of its uncompressed bytes and prints a manifest
entry; `load` verifies that digest. Everything downstream (scripts/calibration.py)
runs offline from the committed snapshot. See docs/learning/07-calibration.md.
"""

import argparse
import gzip
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
API = "https://www.datos.gov.co/resource/{}.json"
VIEWS = "https://www.datos.gov.co/api/views/{}.json"

# Lending rates: weekly disbursements, amount-weighted, by bank, credit type and company size.
RATES = "w9zh-vetq"
RATE_TYPES = ("Comercial ordinario", "Comercial preferencial o corporativo")
RATE_FIRST, RATE_LAST = (2022, 7), (2026, 8)      # the historical dataset's span on 2026-12-04

# CUIF: month-end balances (and year-to-date flows for classes 4 and 5) by bank, all currencies.
CUIF = "mxk5-ce6w"
ACCOUNTS = {
    "141000": "commercial_gross",             # cartera y operaciones de leasing comerciales
    "149500": "commercial_allowance",         # deterioro (provision) comercial: procyclical component
    "141005": "commercial_gross_a",           # commercial loans in risk category A (normal)
    "149505": "commercial_allowance_a",       # allowance on category A commercial loans
    "148710": "commercial_countercyclical",   # deterioro componente contraciclico individual, comercial
    "812010": "commercial_written_off",       # activos castigados: cartera comercial (memorandum stock)
    "510200": "interest_deposits_ytd",        # intereses depositos y exigibilidades
    "510300": "interest_bank_credit_ytd",     # intereses creditos de bancos y otras obligaciones
    "510400": "interest_money_market_ytd",    # financieros por operaciones del mercado monetario
    "210000": "liabilities_amortized_cost",   # instrumentos financieros a costo amortizado
    "240000": "liabilities_bank_credit",      # creditos de bancos y otras obligaciones financieras
}
CUIF_FIRST = "2016-01-01"

# CDT issuance: daily amount and rate, through branches (900) and the treasury (910).
CDT = "axk9-g2nh"
CDT_FIRST_YEAR = 2018


def read_json(url, timeout=600):
    request = Request(url, headers={"User-Agent": "research-replay"})
    with urlopen(request, timeout=timeout) as response:
        return json.load(response, parse_float=str)


CACHE = ROOT / "data/raw/calibration-cache"


def query(dataset, soql, revision, cache=CACHE, attempts=6):
    """Rows for one SoQL query at the source revision `revision` (the dataset's rowsUpdatedAt,
    from `stamp`). Answers are cached with that revision so an interrupted fetch resumes. A cached
    answer from another revision, or one saved without a revision, is fetched again: otherwise
    old rows could be filed under a new revision stamp."""
    key = hashlib.sha256(f"{dataset}\n{soql}".encode()).hexdigest()[:20]
    path = cache / f"{dataset}-{key}.json"
    if path.exists():
        saved = json.loads(path.read_text())
        if isinstance(saved, dict) and saved.get("rows_updated_at") == revision:
            return saved["rows"]
    url = API.format(dataset) + "?" + urlencode({"$query": soql})
    for attempt in range(attempts):
        try:
            rows = read_json(url, timeout=240)
            break
        except OSError as error:                       # timeouts, resets and HTTP errors
            print(f"retry {attempt + 1} for {dataset}: {error}", flush=True)
            time.sleep(30 * 2 ** attempt)              # the portal resets connections under load
    else:
        raise RuntimeError(f"{dataset} did not answer after {attempts} attempts")
    if not isinstance(rows, list):
        raise ValueError(f"Unexpected response from {dataset}: {str(rows)[:200]}")
    cache.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"rows_updated_at": revision, "rows": rows}))
    print(f"{dataset}: {len(rows)} rows", flush=True)
    return rows


def months(first, last):
    (y, m), out = first, []
    while (y, m) <= last:
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def rate_query(year, month):
    start = f"{year}-{month:02d}-01T00:00:00"
    end = f"{year + month // 12}-{month % 12 + 1:02d}-01T00:00:00"
    types = ",".join(f"'{t}'" for t in RATE_TYPES)
    return ("select fecha_corte, codigo_entidad, tipo_de_cr_dito, tama_o_de_empresa, "
            "sum(montos_desembolsados) as amount, sum(tasa_efectiva_promedio * montos_desembolsados) "
            "as rate_x_amount, sum(numero_de_creditos) as loans, count(*) as rows "
            f"where tipo_entidad=1 and fecha_corte >= '{start}' and fecha_corte < '{end}' "
            f"and tipo_de_cr_dito in ({types}) "
            "group by fecha_corte, codigo_entidad, tipo_de_cr_dito, tama_o_de_empresa "
            "order by fecha_corte, codigo_entidad, tipo_de_cr_dito, tama_o_de_empresa limit 50000")


def cuif_query(offset):
    accounts = ",".join(f"'{a}'" for a in ACCOUNTS)
    return ("select fecha_corte, codigo_entidad, nombre_entidad, cuenta, valor "
            f"where tipo_entidad=1 and moneda=0 and cuenta in ({accounts}) and fecha_corte >= '{CUIF_FIRST}' "
            f"order by fecha_corte, codigo_entidad, cuenta, valor limit 50000 offset {offset}")


def cdt_query(year):
    return ("select codigoentidad, date_trunc_ym(fechacorte) as month, subcuenta, sum(monto) as amount, "
            "sum(tasa * monto) as rate_x_amount, count(*) as days "
            f"where tipoentidad=1 and uca=1 and subcuenta in (900,910) "
            f"and fechacorte >= '{year}-01-01T00:00:00' and fechacorte < '{year + 1}-01-01T00:00:00' "
            "group by codigoentidad, month, subcuenta order by codigoentidad, month, subcuenta limit 50000")


def stamp(dataset):
    for attempt in range(4):
        try:
            meta = read_json(VIEWS.format(dataset), timeout=60)
            break
        except OSError as error:
            print(f"retry {attempt + 1} for {dataset} metadata: {error}", flush=True)
    else:
        raise RuntimeError(f"{dataset} metadata did not answer")
    return datetime.fromtimestamp(meta["rowsUpdatedAt"], timezone.utc).isoformat()


def fetch_all(workers=1):
    now = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    out = {}
    updated = stamp(RATES)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pages = list(pool.map(lambda ym: query(RATES, rate_query(*ym), updated), months(RATE_FIRST, RATE_LAST)))
    if stamp(RATES) != updated:
        raise ValueError("Lending-rate dataset changed while fetching; retry")
    out["lending_rates"] = {"dataset": RATES, "rows_updated_at": updated, "retrieved_utc": now(),
                            "query_template": rate_query(2026, 8), "rows": [r for p in pages for r in p]}
    updated, rows, offset = stamp(CUIF), [], 0
    while True:
        page = query(CUIF, cuif_query(offset), updated)
        rows += page
        offset += len(page)
        if len(page) < 50000:
            break
    if stamp(CUIF) != updated:
        raise ValueError("CUIF dataset changed while fetching; retry")
    out["cuif"] = {"dataset": CUIF, "rows_updated_at": updated, "retrieved_utc": now(),
                   "query_template": cuif_query(0), "rows": rows}
    updated = stamp(CDT)
    last_year = datetime.now(timezone.utc).year
    rows = [r for y in range(CDT_FIRST_YEAR, last_year + 1) for r in query(CDT, cdt_query(y), updated)]
    if stamp(CDT) != updated:
        raise ValueError("CDT dataset changed while fetching; retry")
    out["cdt_rates"] = {"dataset": CDT, "rows_updated_at": updated, "retrieved_utc": now(),
                        "query_template": cdt_query(2026), "rows": rows}
    return out


def snapshot_bytes(sources):
    return (json.dumps(sources, sort_keys=True, ensure_ascii=False, indent=0) + "\n").encode()


def save(sources, directory):
    data = snapshot_bytes(sources)
    digest = hashlib.sha256(data).hexdigest()
    path = directory / f"calibration-{digest[:12]}.json.gz"
    path.write_bytes(gzip.compress(data, mtime=0))
    return path, digest


def load(path):
    """Load a pinned snapshot; the file name carries the first 12 hex digits of its SHA-256."""
    data = gzip.decompress(Path(path).read_bytes())
    digest = hashlib.sha256(data).hexdigest()
    if not Path(path).name.startswith(f"calibration-{digest[:12]}"):
        raise ValueError("Calibration snapshot digest does not match its file name")
    return json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "data/reference")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    sources = fetch_all(args.workers)
    path, digest = save(sources, args.out)
    print(json.dumps({"file": str(path), "sha256": digest,
                      **{k: {"rows": len(v["rows"]), "rows_updated_at": v["rows_updated_at"],
                             "retrieved_utc": v["retrieved_utc"]} for k, v in sources.items()}}, indent=1))


if __name__ == "__main__":
    main()
