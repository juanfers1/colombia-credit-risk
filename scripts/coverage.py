"""Reproduce SFC commercial lending coverage using exact calendar-month joins."""

import json
from collections import defaultdict
from datetime import date
from urllib.parse import urlencode
from urllib.request import urlopen

ENDPOINT = "https://www.datos.gov.co/resource/rvii-eis8.json"
SEGMENTS = {"19": "corporativo", "20": "empresarial", "21": "pymes"}
WHERE = (
    "fecha_corte >= '2015-01-01T00:00:00' and fecha_corte < '2026-10-01T00:00:00' "
    "and tipo_entidad=1 and renglon=5 and unicap in(19,20,21) "
    "and _1_saldo_de_la_cartera_a > 0 and _2_vigente between 0 and _1_saldo_de_la_cartera_a"
)


def fetch_rows():
    offset = 0
    while True:
        query = urlencode({
            "$select": "fecha_corte,codigo_entidad,unicap",
            "$where": WHERE,
            "$order": "fecha_corte,codigo_entidad,unicap",
            "$limit": 1000,
            "$offset": offset,
        })
        with urlopen(f"{ENDPOINT}?{query}", timeout=60) as response:
            page = json.load(response)
        if not isinstance(page, list):
            raise ValueError("Unexpected SFC response. Expected a list of reporting rows.")
        if not page:
            return
        yield from page
        offset += len(page)


def summarize(rows):
    histories = defaultdict(set)
    for row in rows:
        period = date.fromisoformat(row["fecha_corte"][:10])
        month = period.year * 12 + period.month - 1
        series = histories[row["codigo_entidad"], row["unicap"]]
        if month in series:
            raise ValueError(f"Duplicate bank–segment–month: {row}")
        series.add(month)

    expected_months = set(range(2015 * 12, 2026 * 12 + 9))
    segments = {}
    complete_codes = []
    for code, name in SEGMENTS.items():
        selected = {bank: months for (bank, segment), months in histories.items() if segment == code}
        complete = {bank for bank, months in selected.items() if expected_months <= months}
        complete_codes.append(complete)
        segments[name] = {
            "bank_months": sum(map(len, selected.values())),
            "bank_codes": len(selected),
            "complete_codes": len(complete),
        }

    pairs = 0
    lagged = 0
    for months in histories.values():
        for month in months:
            if month + 3 in months:
                pairs += 1
                if all(month - lag in months for lag in range(1, 13)):
                    lagged += 1
    return {
        "segments": segments,
        "unique_keys": sum(map(len, histories.values())),
        "bank_codes": len({bank for bank, segment in histories}),
        "complete_codes_all_segments": len(set.intersection(*complete_codes)),
        "three_month_pairs": pairs,
        "pairs_with_twelve_prior_months": lagged,
    }


if __name__ == "__main__":
    print(json.dumps(summarize(fetch_rows()), indent=2))
