import gzip
import hashlib
import json
import os
import struct
import tempfile
import unittest
from datetime import date
from pathlib import Path

from scripts import macro, macro_fetch, xls
from scripts.modeling_table import build, month_index
from scripts.ridge import features
from tests.test_modeling_table import row

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/raw/ise-archive"
MANIFEST = ROOT / "docs/macro-manifest-2026-12-07.json"

# A hand-made extract: the rate is cut from 5 to 4.5 on 1 March 2020, and three ISE releases.
EXTRACT = {
    "policy_rate": {"changes": [["2015-01-01", 5.0], ["2020-03-01", 4.5]]},
    "ise": [
        {"reference_month": "2020-01", "release_date": "2020-03-16", "annual_growth_pct": 3.0},
        {"reference_month": "2020-02", "release_date": "2020-04-15", "annual_growth_pct": 2.0},
        {"reference_month": "2020-03", "annual_growth_pct": -4.0},              # date unreadable
    ],
}


class DatingTests(unittest.TestCase):
    def test_month_end_before(self):
        self.assertEqual(macro.month_end_before(date(2023, 10, 31), 3), date(2023, 7, 31))
        self.assertEqual(macro.month_end_before(date(2024, 5, 31), 3), date(2024, 2, 29))
        self.assertEqual(macro.month_end_before(date(2021, 1, 31), 1), date(2020, 12, 31))

    def test_rate_in_force_and_its_change(self):
        changes = EXTRACT["policy_rate"]["changes"]
        self.assertEqual(macro.policy_rate(changes, date(2020, 2, 29)), 5.0)
        self.assertEqual(macro.policy_rate(changes, date(2020, 3, 1)), 4.5)
        self.assertEqual(macro.rate_change(changes, date(2020, 4, 30)), -0.5)     # 4.5 - 5.0
        with self.assertRaisesRegex(ValueError, "No policy rate"):
            macro.policy_rate(changes, date(2014, 12, 31))

    def test_ise_value_is_refused_before_its_release(self):
        release = EXTRACT["ise"][1]
        self.assertEqual(macro.ise_growth(release, date(2020, 4, 15)), 2.0)
        with self.assertRaisesRegex(ValueError, "released on 2020-04-15"):
            macro.ise_growth(release, date(2020, 4, 14))

    def test_newest_release_public_by_the_date(self):
        f = macro.feature_function(EXTRACT)
        self.assertEqual(f(date(2020, 3, 31)), [-0.5, 3.0])        # February not out until 15 April
        self.assertEqual(f(date(2020, 4, 30)), [-0.5, 2.0])
        # The March release has no readable date, so it is never used.
        self.assertEqual(f(date(2020, 12, 31)), [0.0, 2.0])
        with self.assertRaisesRegex(ValueError, "No ISE release"):
            f(date(2020, 2, 29))

    def test_ridge_features_date_macro_values_at_the_origin_release(self):
        seen = []

        def spy(day):
            seen.append(day)
            return [0.25, 1.5]
        records = [row(m, current=str(100 - m)) for m in range(20)]
        table, _ = build(records, 3, 6)
        index = {(r["bank_code"], r["segment_code"], month_index(r["month_end"])): r for r in table}
        m = 2015 * 12 + 15
        x = features(index, "1", "19", m, date(2016, 7, 31), macro=spy)
        self.assertEqual(x[-2:], [0.25, 1.5])
        self.assertEqual(seen, [date(2016, 7, 31)])                 # April 2016 report, public 31 July

    def test_ridge_features_propagate_a_refusal(self):
        records = [row(m, current=str(100 - m)) for m in range(20)]
        table, _ = build(records, 3, 6)
        index = {(r["bank_code"], r["segment_code"], month_index(r["month_end"])): r for r in table}
        f = macro.feature_function(EXTRACT)
        with self.assertRaisesRegex(ValueError, "No ISE release"):
            features(index, "1", "19", 2015 * 12 + 15, date(2016, 7, 31), macro=f)


class ParsingTests(unittest.TestCase):
    def test_reference_month_from_file_names(self):
        cases = {"Anex_ISE_total_ene_15.xls": "2015-01", "Anex_ISE_total_abril_19.xlsx": "2019-04",
                 "Anex_ISE_9actividades_mar_2022.xlsx": "2022-03", "anex-ISE-09actividades-abr2023.xlsx": "2023-04",
                 "bol_ISE_jun14.pdf": "2014-06", "CP_ISE_abr2015_.pdf": "2015-04",
                 "anex-ISE-12actividades-sep2026.xlsx": "2026-09", "Anex_ISE_total_junio_19.xlsx": "2019-06"}
        for name, month in cases.items():
            self.assertEqual(macro_fetch.reference_month(name), month, name)

    def test_spelled_dates_and_covers(self):
        self.assertEqual(macro_fetch.spelled_dates("Bogotá D.C. 17 de noviembre de 2026")[0][1], date(2026, 11, 17))
        self.assertEqual(macro_fetch.spelled_dates("Bogotá, octubre 2 de 2014")[0][1], date(2014, 10, 2))
        self.assertEqual(macro_fetch.spelled_dates("Mayo de 2014 (Cifras)"), [])

    def test_plausible_release_dates(self):
        self.assertTrue(macro_fetch.plausible(date(2015, 3, 17), "2014-12"))
        self.assertFalse(macro_fetch.plausible(date(2014, 3, 17), "2014-12"))   # a cover's year typo
        self.assertFalse(macro_fetch.plausible(date(2014, 12, 31), "2014-12"))  # before the month ends

    def test_provisional_years(self):
        self.assertEqual(macro_fetch._year_of("2013Pr"), 2013)
        self.assertEqual(macro_fetch._year_of("2012p"), 2012)
        self.assertEqual(macro_fetch._year_of(2014.0), 2014)
        self.assertIsNone(macro_fetch._year_of("Año"))

    def test_vertical_and_horizontal_layouts(self):
        vertical = {(8, 0): "Año", (8, 3): "Desestacionalizada",
                    (9, 0): 2019.0, (9, 1): "Enero", (9, 3): 100.0,
                    (10, 0): "2020Pr", (10, 1): "Enero", (10, 3): 103.0}
        self.assertEqual(macro_fetch.vertical_series(vertical), ({"2019-01": 100.0, "2020-01": 103.0}, []))
        horizontal = {(7, 0): "Datos ajustados por efecto estacional y calendario", (10, 0): "Concepto",
                      (10, 1): 2019.0, (10, 2): 2020.0, (10, 3): 2020.0, (10, 4): 2021.0,
                      (11, 1): "Enero", (11, 2): "Enero", (11, 3): "Febrero", (11, 4): "Enero",
                      (13, 0): "Actividades primarias", (13, 1): 1.0,
                      (20, 0): "Indicador de Seguimiento a la Economía", (20, 1): 100.0, (20, 2): 98.0,
                      (20, 3): 99.0, (20, 4): 101.0}
        series, sheet, _ = macro_fetch.adjusted_total({"Cuadro 2": horizontal})
        self.assertEqual(series, {"2019-01": 100.0, "2020-01": 98.0, "2020-02": 99.0, "2021-01": 101.0})
        self.assertAlmostEqual(macro_fetch.annual_growth(series, "2020-01"), -2.0)
        self.assertIsNone(macro_fetch.annual_growth(series, "2020-02"))

    def test_rate_changes(self):
        daily = {"2020-01-01": 5.0, "2020-01-02": 5.0, "2020-01-03": 4.5, "2020-01-04": 4.5}
        self.assertEqual(macro_fetch.rate_changes(daily), [["2020-01-01", 5.0], ["2020-01-03", 4.5]])


class DecryptionTests(unittest.TestCase):
    def test_rc4_known_answer(self):
        # The classic test vector: key "Key", plaintext "Plaintext".
        stream = xls._rc4(b"Key", 9)
        self.assertEqual(bytes(a ^ b for a, b in zip(b"Plaintext", stream)).hex().upper(), "BBF316E8D940AF0AD3")

    def encrypted(self, password):
        """A three-record workbook stream encrypted as Excel does, with the verifier for `password`."""
        salt, verifier = bytes(range(16)), b"0123456789abcdef"
        clear = verifier + hashlib.md5(verifier).digest()
        sealed = bytes(a ^ b for a, b in zip(clear, xls._rc4(xls._block_key(password, salt, 0), 32)))
        filepass = struct.pack("<HHH", 1, 1, 1) + salt + sealed
        label = struct.pack("<HHH", 0, 0, 0) + struct.pack("<HB", 3, 0) + b"ISE"
        stream = (struct.pack("<HH", 0x0809, 4) + b"\x00\x06\x05\x00"
                  + struct.pack("<HH", 0x002F, len(filepass)) + filepass
                  + struct.pack("<HH", 0x0204, len(label)) + label)
        out = bytearray(stream)
        start = 4 + 4 + 4 + len(filepass) + 4                       # the Label body
        for p in range(start, len(out)):
            out[p] ^= xls._rc4(xls._block_key(password, salt, p // 1024), 1024)[p % 1024]
        return bytes(out), stream

    def test_default_password_round_trip(self):
        sealed, clear = self.encrypted(xls.DEFAULT_PASSWORD)
        self.assertNotEqual(sealed, clear)
        self.assertEqual(xls.decrypt(sealed), clear)
        self.assertEqual(xls.decrypt(clear[:8]), clear[:8])          # no FilePass: unchanged

    def test_other_password_is_refused(self):
        sealed, _ = self.encrypted("secret")
        with self.assertRaisesRegex(ValueError, "other than Excel's default"):
            xls.decrypt(sealed)

    @unittest.skipUnless((CACHE / "Anex_ISE_total_ene_15.xls").exists(), "ISE archive not cached")
    def test_real_write_protected_release(self):
        workbook = xls.read_xls((CACHE / "Anex_ISE_total_ene_15.xls").read_bytes())
        self.assertEqual(list(workbook), ["ISE"])
        series, _, _ = macro_fetch.adjusted_total(workbook)
        self.assertEqual(max(series), "2015-01")


if __name__ == "__main__":
    unittest.main()


class PrintedGrowthTests(unittest.TestCase):
    def test_reads_the_seasonally_adjusted_growth_with_its_sign(self):
        text = ("Para la serie desestacionalizada, el indicador se ubic\u00f3 en 150,2 con un aumento "
                "de 4,3 % frente a septiembre de 2013. La serie original creci\u00f3 5,0 %.")
        self.assertEqual(macro_fetch.growth_in_text(text), 4.3)
        self.assertEqual(macro_fetch.growth_in_text("serie desestacionalizada, con una ca\u00edda de 15,7 %"), -15.7)
        self.assertEqual(macro_fetch.growth_in_text("serie desestacionalizada, un\ncrecimiento de\n3,1 %"), 3.1)

    def test_ignores_the_unadjusted_series(self):
        self.assertIsNone(macro_fetch.growth_in_text("La serie original present\u00f3 un crecimiento de 5,0 %."))


class PolicyRateFileTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(MANIFEST.read_text())

    def test_committed_file_matches_the_manifest_and_the_extract(self):
        data = macro_fetch.policy_file(self.manifest)
        self.assertEqual(hashlib.sha256(data).hexdigest(), self.manifest["policy_rate"]["sha256"])
        changes = macro_fetch.rate_changes(macro_fetch.policy_rates(data.decode("utf-8")))
        self.assertEqual(json.loads(json.dumps(changes)), macro.load()["policy_rate"]["changes"])

    def test_build_reads_the_policy_rate_with_an_empty_cache(self):
        # Replay must not need the ignored download cache for the BIS input. The first cache
        # access stops the build: reaching it means the policy rate was already read and checked.
        class Reached(Exception):
            pass

        def no_cache(url, cache=None):
            raise Reached(url)

        original = macro_fetch.cached
        macro_fetch.cached = no_cache
        try:
            with tempfile.TemporaryDirectory() as empty:
                with self.assertRaises(Reached):
                    macro_fetch.build(self.manifest, cache=Path(empty) / "ise-archive")
        finally:
            macro_fetch.cached = original

    def test_tampered_copy_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            data = macro_fetch.policy_file(self.manifest)
            data = data[:-2] + bytes([data[-2] ^ 1]) + data[-1:]        # one bit of the last value
            path = Path(root) / self.manifest["policy_rate"]["file"]
            path.parent.mkdir(parents=True)
            macro_fetch.write_policy_file(data, path)
            with self.assertRaisesRegex(ValueError, "differs from the manifest"):
                macro_fetch.policy_file(self.manifest, root=Path(root))

    def test_compression_is_reproducible(self):
        data = macro_fetch.policy_file(self.manifest)
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "bis.csv.gz"
            macro_fetch.write_policy_file(data, path)
            self.assertEqual(path.read_bytes(), (ROOT / self.manifest["policy_rate"]["file"]).read_bytes())


SNAPSHOT = ROOT / "data/reference/a167fe89745890093fe0ed6f3ea21a9f2c50c1e35991b1fa5cf7115aa4f1f06c.json.gz"
REPORT = ROOT / "docs/macro-predictors-2026-12-07.json"
ALLOCATION = ROOT / "docs/macro-allocation-2026-12-07.json"


class RecordedExtractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extract = macro.load()
        cls.by_month = {r["reference_month"]: r for r in cls.extract["ise"]}

    def test_lesson_worked_example_and_check(self):
        f = macro.feature_function(self.extract)
        rate, growth = f(date(2022, 10, 31))
        self.assertEqual(rate, 3.5)                                  # 11.0 - 7.5
        self.assertEqual(round(growth, 4), 8.7224)                   # August 2022, released 18 October
        rate, growth = f(date(2021, 12, 31))
        self.assertEqual(rate, 1.25)                                 # 3.0 - 1.75
        self.assertEqual(round(growth, 4), 9.0797)                   # October 2021, released 17 December
        self.assertEqual(round(self.extract["ise_latest_vintage"]["annual_growth_pct"]["2022-08"], 3), 8.529)

    def test_real_release_is_refused_before_its_date(self):
        september = self.by_month["2022-09"]
        self.assertEqual(september["release_date"], "2022-11-15")
        with self.assertRaisesRegex(ValueError, "released on 2022-11-15"):
            macro.ise_growth(september, date(2022, 10, 31))

    def test_every_release_is_dated_and_consistent(self):
        self.assertEqual(len(self.extract["ise"]), 150)
        printed = [r for r in self.extract["ise"] if "index_last_13_months" not in r]
        self.assertEqual([r["reference_month"] for r in printed], ["2014-09", "2015-06"])
        for r in self.extract["ise"]:
            self.assertTrue(macro_fetch.plausible(date.fromisoformat(r["release_date"]), r["reference_month"]))
            if r in printed:
                self.assertEqual(r["growth_precision"], "one decimal, as printed")
                self.assertEqual(r["annual_growth_pct"], round(r["annual_growth_pct"], 1))
                continue
            self.assertEqual(r["latest_month_in_workbook"], r["reference_month"])
            index = r["index_last_13_months"]
            self.assertAlmostEqual(macro_fetch.annual_growth(index, r["reference_month"]), r["annual_growth_pct"])
        problems = {p["problem"] for p in self.extract["problems"]}
        self.assertIn("Anex_ISE_total_ene_20.xlsx: year label 2019 read as 2020", problems)
        self.assertEqual(len(self.extract["policy_rate"]["changes"]), 64)

    def test_manifest_pins_every_file_the_extract_reads(self):
        manifest = json.loads(MANIFEST.read_text())
        names = {f["url"].rsplit("/", 1)[1] for e in manifest["releases"].values() for k in e.values() for f in k}
        self.assertEqual(len(names), 396)
        for r in self.extract["ise"]:
            self.assertIn(r.get("workbook") or r["growth_from"], names)
            self.assertIn(r["release_date_from"], names)

    def test_releases_without_a_workbook_keep_their_printed_values(self):
        september, june = self.by_month["2014-09"], self.by_month["2015-06"]
        self.assertEqual((september["annual_growth_pct"], september["release_date"]), (4.3, "2014-12-15"))
        self.assertEqual(september["growth_from"], "CP_ISE_sep2014.pdf")
        self.assertEqual((june["annual_growth_pct"], june["release_date"]), (3.1, "2015-09-10"))
        self.assertEqual(june["growth_from"], "bol_ISE_jun2015.pdf")
        f = macro.feature_function(self.extract)
        self.assertEqual(round(f(date(2014, 12, 14))[1], 4), 4.2167)    # August 2014 until the day before
        self.assertEqual(f(date(2014, 12, 15))[1], 4.3)
        self.assertEqual(round(f(date(2015, 9, 9))[1], 4), 3.3333)      # May 2015 until the day before
        self.assertEqual(f(date(2015, 9, 10))[1], 3.1)
        self.assertEqual(f(date(2015, 9, 30))[1], 3.1)                  # not May's 3.33

    @unittest.skipUnless(CACHE.exists(), "ISE archive not cached")
    def test_printed_growth_and_dates_read_from_the_cached_releases(self):
        for name, growth, day in (("CP_ISE_sep2014.pdf", 4.3, "2014-12-15"),
                                  ("CP_ISE_jun2015.pdf", 3.1, "2015-09-10"),
                                  ("bol_ISE_jun2015.pdf", 3.1, "2015-09-10")):
            data = (CACHE / name).read_bytes()
            self.assertEqual(macro_fetch.printed_growth(data), growth)
            self.assertEqual(macro_fetch.release_date(data).isoformat(), day)

    @unittest.skipUnless(CACHE.exists(), "ISE archive not cached")
    def test_cached_releases_reproduce_their_records(self):
        manifest = json.loads(MANIFEST.read_text())
        for month in ("2015-01", "2017-10", "2020-01", "2020-05", "2022-08", "2026-09"):
            record = self.by_month[month]
            url = next(f["url"] for f in manifest["releases"][month]["anexo"] if f["url"].endswith(record["workbook"]))
            data = (CACHE / record["workbook"]).read_bytes()
            expected = next(f["sha256"] for f in manifest["releases"][month]["anexo"] if f["url"] == url)
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected)
            series, sheet, _ = macro_fetch.adjusted_total(macro_fetch.read_workbook(data))
            self.assertEqual(sheet, record["sheet"])
            self.assertAlmostEqual(macro_fetch.annual_growth(series, month), record["annual_growth_pct"])
            source = CACHE / record["release_date_from"]
            if source.suffix == ".pdf":
                self.assertEqual(macro_fetch.release_date(source.read_bytes()).isoformat(), record["release_date"])

    @unittest.skipUnless(os.environ.get("FULL_REGENERATION") == "1" and CACHE.exists(),
                         "set FULL_REGENERATION=1 with the ISE archive cached (about three minutes)")
    def test_full_extract_regenerates(self):
        _, extract = macro_fetch.build(json.loads(MANIFEST.read_text()))
        with gzip.open(macro.EXTRACT, "rt", encoding="utf-8") as f:
            self.assertEqual(json.loads(json.dumps(extract)), json.load(f))


class RecordedReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts.coverage import load_snapshot
        cls.rows = load_snapshot(SNAPSHOT)

    def test_forecast_report_regenerates(self):
        from scripts import macro_eval
        report = macro_eval.evaluate(self.rows)
        report["snapshot_sha256"] = SNAPSHOT.name.removesuffix(".json.gz")
        self.assertEqual(json.loads(json.dumps(report)), json.loads(REPORT.read_text()))
        self.assertTrue(report["improves"])
        # Lesson 12, section 7: the penalty refit at lag 3, full panel.
        window = next(w for w in report["window_2021_2022"] if w["lag_months"] == 3 and w["panel"] == "full")
        diagnostic = window["penalty_diagnostic"]
        self.assertEqual([d["ridge_system_penalty"] for d in diagnostic["dates"]], [0.0001] * 6)
        self.assertEqual([d["ridge_macro_penalty"] for d in diagnostic["dates"]], [100.0] * 4 + [10.0] * 2)
        self.assertEqual((diagnostic["macro_gain_over_system_pp2"], diagnostic["recovered_by_penalty_alone_pp2"]),
                         (1.913617, 1.778513))
        self.assertEqual(round(diagnostic["share_recovered"], 3), 0.929)
        system = {d["decision_date"]: d["ridge_system"]["exposure_mse_pp2"] for d in window["dates"]}
        refit = {d["decision_date"]: d["ridge_system_at_macro_penalty_mse_pp2"] for d in diagnostic["dates"]}
        self.assertAlmostEqual(sum(system[k] - refit[k] for k in refit), 1.778513, places=5)
        self.assertEqual(round(system["2021-12-31"] - refit["2021-12-31"], 4), 0.3633)   # the check, part (e)

    def test_forcing_the_tuned_penalty_changes_nothing(self):
        # The diagnostic's refit is the ordinary fit with only the penalty replaced.
        from scripts import macro_eval, ridge
        dates = list(range(macro_eval.WINDOW[0], macro_eval.WINDOW[1] + 1))
        fits = []
        tuned, *_ = ridge.evaluate_config(self.rows, "forecast_3m", 3, "full", use_system=True,
                                          decisions=dates, fits=fits)
        forced, *_ = ridge.evaluate_config(self.rows, "forecast_3m", 3, "full", use_system=True, decisions=dates,
                                           forced_penalties={d: p for d, p, _ in fits})
        self.assertEqual(len(fits), 6)
        self.assertEqual(tuned, forced)

    def test_allocation_report_regenerates(self):
        from scripts import macro_eval
        report = macro_eval.allocation_check(self.rows)
        report["snapshot_sha256"] = SNAPSHOT.name.removesuffix(".json.gz")
        self.assertEqual(json.loads(json.dumps(report)), json.loads(ALLOCATION.read_text()))
        self.assertEqual(report["carry_forward_max_share_difference"], 0.0)
        breaches = {s["model"]: s["breaches"] for s in report["summary"]}
        self.assertEqual(breaches, {"carry_forward": 29, "ridge_system": 27, "ridge_macro": 31,
                                    "boosting": 25, "buffer_expanding_q0.5": 25})
