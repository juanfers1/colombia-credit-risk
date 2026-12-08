"""Two macroeconomic features dated by their release: the policy-rate change and ISE growth.

The values come from the pinned extract that macro_fetch.py writes. Each feature is
evaluated at a feature date D, the month-end at which the origin report becomes public,
and uses only what was public by D. See docs/learning/12-macro-predictors.md.
"""

import gzip
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = ROOT / "data/reference/macro-2026-12-07.json.gz"
FEATURES = ("policy_rate_change_3m_pp", "ise_growth_yoy_pct")
EXPECTED_SIGN = {"policy_rate_change_3m_pp": 1, "ise_growth_yoy_pct": -1}
RATE_LOOKBACK_MONTHS = 3


def load(path=EXTRACT):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def month_end_before(day, months):
    """The month-end `months` calendar months before the month of `day`."""
    index = day.year * 12 + day.month - 1 - months + 1           # first day of the following month
    first = date(index // 12, index % 12 + 1, 1)
    return date.fromordinal(first.toordinal() - 1)


def policy_rate(changes, day):
    """Rate in force on `day`, percent per year, from the list of [first day, rate] changes."""
    rate = None
    for start, value in changes:
        if date.fromisoformat(start) > day:
            break
        rate = value
    if rate is None:
        raise ValueError(f"No policy rate in force on {day}")
    return rate


def rate_change(changes, day, months=RATE_LOOKBACK_MONTHS):
    """Rate in force on `day` minus the rate in force `months` month-ends earlier, in points."""
    return policy_rate(changes, day) - policy_rate(changes, month_end_before(day, months))


def dated_releases(extract):
    """ISE releases with a readable publication date, oldest first."""
    out = [r for r in extract["ise"] if r.get("release_date") and r.get("annual_growth_pct") is not None]
    return sorted(out, key=lambda r: (r["release_date"], r["reference_month"]))


def ise_growth(release, day):
    """The release's year-over-year growth, refused if the release was not yet public on `day`."""
    if date.fromisoformat(release["release_date"]) > day:
        raise ValueError(f"ISE for {release['reference_month']} was released on "
                         f"{release['release_date']}, after {day}")
    return release["annual_growth_pct"]


def newest_release(releases, day):
    """The release of the latest reference month among those public by `day`."""
    public = [r for r in releases if date.fromisoformat(r["release_date"]) <= day]
    if not public:
        raise ValueError(f"No ISE release public on {day}")
    return max(public, key=lambda r: r["reference_month"])


def feature_function(extract):
    """Return f(D) -> [policy_rate_change_3m_pp, ise_growth_yoy_pct] using only values public by D."""
    changes = extract["policy_rate"]["changes"]
    releases = dated_releases(extract)
    cache = {}

    def features(day):
        if day not in cache:
            cache[day] = [rate_change(changes, day), ise_growth(newest_release(releases, day), day)]
        return cache[day]
    return features
