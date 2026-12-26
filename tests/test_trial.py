import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import mock_open, patch

from synthetic import (EHR, T1D, blank_database, day, generate, prescreen,
                       read_csv, validate_rules)
from trial import (DEFAULT, build, enumerate_plans, frontier, greedy, recommend,
                   save, summarize)


class InputTests(unittest.TestCase):
    def test_invalid_csv_shape_and_headers(self):
        for text in ["", "item,item,normalized\nx,y,z\n",
                     "item,raw,wrong\nx,y,z\n", "item,raw,normalized\nx,y,z,w\n",
                     "item,raw,normalized\nx,y\n", "item,raw,normalized\nx,,z\n"]:
            with self.subTest(text=text), patch.object(Path, "open", mock_open(read_data=text)):
                with self.assertRaises(ValueError):
                    read_csv("survey_rules.csv")

    def test_bad_site_inputs_fail_before_generation(self):
        valid = read_csv("sites.csv")[0]
        for field, value in [("activation_eur", "0"), ("capacity_90d", "-1"),
                             ("people", "-1"), ("people", "1.5"), ("form", "v3"),
                             ("answer_probability", "1.1"), ("yes_probability", "-.1"),
                             ("answer_probability", "NaN"), ("yes_probability", "Inf"),
                             ("site", ""), ("site", "A+B"), ("site", "=A1"),
                             ("site", "<x>"), ("site", "B ")]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                generate([{**valid, field: value}])
        for sites in [[], [valid, valid], [dict(valid, site=str(i)) for i in range(17)]]:
            with self.assertRaises(ValueError):
                generate(sites)

    def test_partial_mapping_is_valid_but_ambiguous_or_reversed_rules_fail(self):
        rule = dict(item="v1.cgm", raw="Yes", normalized="yes")
        validate_rules([])
        validate_rules([rule])
        for rules in [[rule, rule], [dict(rule, normalized="no")],
                      [dict(rule, item="v1.pen")], [dict(rule, raw="Y")]]:
            with self.subTest(rules=rules), self.assertRaises(ValueError):
                validate_rules(rules)


class PrescreenTests(unittest.TestCase):
    def setUp(self):
        self.db = blank_database()
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO care_site VALUES (1,'A')")
        self.db.execute("INSERT INTO person VALUES (1,0,1990,0,0,1)")
        self.db.execute("INSERT INTO observation_period VALUES (1,1,?,?,?)",
                        (day(364), day(0), EHR))
        self.condition(364)
        self.condition(0)

    def condition(self, lag):
        self.db.execute("INSERT INTO condition_occurrence VALUES (NULL,1,?,?,?)",
                        (T1D, day(lag), EHR))

    def answer(self, item, raw, lag=0):
        self.db.execute("INSERT INTO observation VALUES (NULL,1,0,?,?,?,?)",
                        (day(lag), EHR, item, raw))

    def state(self, both=True):
        rows = prescreen(self.db, both)
        self.assertEqual(len(rows), 1)
        return rows[0][2]

    def test_pen_does_not_imply_cgm(self):
        self.answer("v1.pen", "Yes")
        self.assertEqual(self.state(), "missing")
        self.answer("v1.cgm", "No")
        self.assertEqual(self.state(), "no")

    def test_mapping_changes_neither_source_nor_question(self):
        self.answer("v2.sensor", "Y")
        self.answer("v2.pen", "N")
        self.assertEqual(self.state(False), "unmapped")
        self.assertEqual(self.state(True), "yes")
        self.assertEqual(self.state(False), "unmapped")

    def test_missing_unknown_unmapped_and_conflict(self):
        self.assertEqual(self.state(), "missing")
        self.answer("v1.cgm", "Unknown", 50)
        self.assertEqual(self.state(), "unknown")
        self.answer("v1.cgm", "other", 20)
        self.assertEqual(self.state(), "unmapped")
        self.answer("v1.cgm", "No")
        self.answer("v1.cgm", "Yes")
        self.assertEqual(self.state(), "conflict")

    def test_response_boundaries_and_latest(self):
        self.answer("v1.cgm", "Yes", 90)
        self.answer("v1.cgm", "Yes", -1)
        self.assertEqual(self.state(), "missing")
        self.answer("v1.cgm", "Yes", 89)
        self.assertEqual(self.state(), "yes")
        self.answer("v1.cgm", "No", 0)
        self.assertEqual(self.state(), "no")

    def test_missing_mapping_beats_conflict_on_latest_day(self):
        self.answer("v1.cgm", "Yes", 1)
        self.answer("v1.cgm", "Yes")
        self.answer("v1.cgm", "Yes")
        self.assertEqual(self.state(), "yes")
        self.answer("v2.sensor", "N")
        self.assertEqual(self.state(True), "conflict")
        self.assertEqual(self.state(False), "unmapped")
        self.answer("v1.cgm", None)
        self.assertEqual(self.state(True), "unmapped")

    def test_removed_rule_cannot_recover_an_earlier_yes(self):
        self.answer("v1.cgm", "Yes", 2)
        self.answer("v2.sensor", "N", 1)
        self.assertEqual(self.state(), "no")
        self.db.execute("DELETE FROM survey_rule WHERE item = 'v2.sensor' AND raw = 'N'")
        self.assertEqual(self.state(), "unmapped")

    def test_future_duplicate_and_outside_lookback(self):
        self.db.execute("DELETE FROM condition_occurrence WHERE condition_start_date=?", (day(0),))
        for lag in (364, 365, -1):
            self.condition(lag)
        self.assertEqual(prescreen(self.db, True), [])

    def test_age_and_observation_boundaries(self):
        for age, count in [(17, 0), (18, 1), (75, 1), (76, 0)]:
            self.db.execute("UPDATE person SET year_of_birth=?", (2025 - age,))
            self.assertEqual(len(prescreen(self.db, True)), count)
        self.db.execute("UPDATE person SET year_of_birth=1990")
        self.db.execute("UPDATE observation_period SET observation_period_start_date=?", (day(363),))
        self.assertEqual(prescreen(self.db, True), [])
        self.db.execute("UPDATE observation_period SET observation_period_start_date=?, "
                        "observation_period_end_date=?", (day(364), day(1)))
        self.assertEqual(prescreen(self.db, True), [])


class OptimizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build()

    def test_unique_people_and_valid_states(self):
        sites = read_csv("sites.csv")
        for records in [[("A", 1, "yes"), ("B", 1, "yes")],
                        [("A", 1, "yes"), ("A", 1, "no")], [("X", 1, "no")],
                        [("A", 1, "unexpected")], [("A", None, "yes")]]:
            with self.subTest(records=records), self.assertRaises(ValueError):
                summarize(sites, records)

    def test_capacity_and_accounting(self):
        for site in self.data["harmonized"]["sites"]:
            self.assertEqual(site["base"], site["yes"] + site["no"] + site["unresolved"])
            self.assertEqual(site["reach"], min(site["yes"], site["cap"]))
        for a, b in zip(self.data["partial"]["sites"], self.data["harmonized"]["sites"]):
            self.assertEqual(a["base"], b["base"])
            if a["form"] == "v1":
                self.assertEqual(a, b)

    def test_ties_and_infeasibility(self):
        sites = [dict(site=name, cost=cost, reach=n)
                 for name, cost, n in [('A', 3, 5), ('B', 3, 5), ('C', 4, 5), ('D', 2, 0)]]
        plans = enumerate_plans(sites)
        self.assertEqual(frontier(plans, 2, 3), [])
        self.assertIsNone(recommend(frontier(plans, 2, 3)))
        self.assertEqual([p['sites'] for p in frontier(plans, 5, 1)], [['A'], ['B']])

    def test_tied_alternatives_survive_order_and_presentation_rules(self):
        sites = [dict(site=name, cost=cost, reach=cost)
                 for name, cost in [('Z', 4), ('B', 2), ('A', 2), ('Y', 4)]]
        plans = enumerate_plans(sites)
        self.assertEqual(plans, enumerate_plans(sites[::-1]))
        efficient = frontier(plans[::-1], 4, 2)
        self.assertEqual([p['sites'] for p in efficient],
                         [['A'], ['B'], ['Y'], ['Z'], ['A', 'B']])
        self.assertEqual(recommend(efficient[::-1])["sites"], ["Y"])

    def test_volume_first_skips_unaffordable_sites_and_empty_capacity(self):
        sites = [
            dict(site="A", cost=9, yes=14, reach=12),
            dict(site="B", cost=1, yes=13, reach=0),
            dict(site="C", cost=4, yes=9, reach=3),
            dict(site="D", cost=3, yes=9, reach=3),
            dict(site="E", cost=3, yes=9, reach=7),
        ]
        self.assertEqual(greedy(sites[::-1], 6, 2), dict(sites=["D", "E"], cost=6, reach=10))
        self.assertEqual(greedy(sites, 3, 1), dict(sites=["D"], cost=3, reach=3))
        self.assertEqual(greedy(sites, 1, 2), dict(sites=[], cost=0, reach=0))

    def test_reordering_site_inputs_does_not_change_the_result(self):
        sites = read_csv("sites.csv")[::-1]
        with patch("trial.read_csv", return_value=sites):
            self.assertEqual(build(), self.data)

    def test_invalid_constraints_and_unsafe_totals(self):
        for budget, limit in [(-1, 1), (1, 0), (10.1, 3), (2**53, 1)]:
            with self.assertRaises(ValueError):
                frontier([], budget, limit)
        for cost, reach in [(0, 1), (1, -1), (2**53, 1)]:
            with self.assertRaises(ValueError):
                enumerate_plans([dict(site="A", cost=cost, reach=reach)])
        with self.assertRaises(ValueError):
            build(2**53)
        with self.assertRaises(ValueError):
            enumerate_plans([dict(site=name, cost=2**52, reach=1) for name in ("A", "B")])

    def test_independent_pareto_oracle(self):
        for key in ("partial", "harmonized"):
            plans = self.data[key]["plans"]
            sites = self.data[key]["sites"]
            # Construct the full search space independently from raw counts and caps.
            oracle = set()
            for mask in range(1, 1 << len(sites)):
                subset = [s for i, s in enumerate(sites) if mask & (1 << i)]
                oracle.add((tuple(s["site"] for s in subset),
                            sum(s["cost"] for s in subset),
                            sum(min(s["yes"], s["cap"]) for s in subset)))
            self.assertEqual(len(plans), 255)
            self.assertEqual({(tuple(p["sites"]), p["cost"], p["reach"]) for p in plans},
                             oracle)
            for budget, cap in [(0, 1), (18000, 1), (81000, 2), DEFAULT, (300000, 8)]:
                feasible = [p for p in plans if p["cost"] <= budget and
                            0 < p["reach"] and len(p["sites"]) <= cap]

                def dominated(p):
                    return any(q["cost"] <= p["cost"] and q["reach"] >= p["reach"]
                               and (q["cost"] < p["cost"] or q["reach"] > p["reach"])
                               for q in feasible)

                self.assertEqual(frontier(plans, budget, cap),
                                 [p for p in feasible if not dominated(p)])

    def test_reference_run(self):
        self.assertEqual(self.data["people"], 2980)
        for key, sites, cost, reach, baseline in [
            ("partial", ["B", "C", "H"], 109000, 305, 282),
            ("harmonized", ["D", "E", "G"], 110000, 343, 271),
        ]:
            scenario = self.data[key]
            self.assertEqual(sum(s["base"] for s in scenario["sites"]), 1812)
            winner = recommend(frontier(scenario["plans"], *DEFAULT))
            self.assertEqual(winner, dict(sites=sites, cost=cost, reach=reach))
            self.assertEqual(greedy(scenario["sites"], *DEFAULT)["reach"], baseline)

        for field, delta in [("yes", 441), ("no", 197), ("unknown", 30),
                             ("missing", 0), ("unmapped", -668)]:
            counts = [sum(s[field] for s in self.data[key]["sites"])
                      for key in ("partial", "harmonized")]
            self.assertEqual(counts[1] - counts[0], delta)
        tighter = recommend(frontier(self.data["harmonized"]["plans"], 109000, 3))
        self.assertEqual(tighter, dict(sites=["C", "E", "G"], cost=105000, reach=315))

    def test_reproducible_exports_and_infeasible_csv(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            out = Path(directory)
            data = dict(self.data)
            save(data, out, *DEFAULT)
            files = {f.name: f.read_bytes() for f in out.iterdir()}
            self.assertEqual(len(files), 5)
            self.assertTrue(all(b"\r" not in content for content in files.values()))
            payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode()
            self.assertIn(payload, files["TrialFrontier.html"])
            for marker in (b"__TRIAL_DATA__", b"__TRIAL_CSS__", b"__TRIAL_JS__"):
                self.assertNotIn(marker, files["TrialFrontier.html"])
            save(build(), out, *DEFAULT)
            self.assertEqual(files, {f.name: f.read_bytes() for f in out.iterdir()})
            save(data, out, 0, 3)
            for key in ("partial", "harmonized"):
                with (out / f"{key}_frontier.csv").open(encoding="utf-8") as f:
                    self.assertEqual(list(csv.reader(f)), [["sites", "cost", "reach"]])


if __name__ == "__main__":
    unittest.main()
