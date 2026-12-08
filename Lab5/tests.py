"""Проверки нечёткой системы Lab5 (python -m unittest tests -v)."""

from __future__ import annotations

import copy
import unittest
from pathlib import Path

from fuzzy import (
    EPS,
    FuzzyModel,
    ModelError,
    _defuzzify,
    control_test,
    load_json,
    output_membership,
)

BASE = Path(__file__).parent


class TestFuzzySystem(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = load_json(BASE / "fuzzy_model.json")
        self.model = FuzzyModel(copy.deepcopy(self.raw))
        self.survey = load_json(BASE / "survey.json")
        self.scenarios = load_json(BASE / "scenarios.json")["scenarios"]

    def test_control_example_from_assignment(self) -> None:
        control_test()

    def test_model_structure(self) -> None:
        self.assertEqual(len(self.model.input_order), 2)
        self.assertEqual(self.model.output_name, "p_adjust")
        self.assertEqual(len(self.model.output_terms), 3)
        self.assertEqual(len(self.model.rules), 9)
        self.assertEqual(self.survey["experts"], 5)
        self.assertEqual(self.survey["grid"], list(range(0, 101, 10)))
        self.assertEqual(len(self.model.z_grid), 1001)

    def test_averaged_survey_matches_model_knots(self) -> None:
        for var_name, var in self.survey["variables"].items():
            for term, answers in var.items():
                averaged = [
                    sum(row[j] for row in answers) / len(answers)
                    for j in range(len(self.survey["grid"]))
                ]
                from_model = [mu for _, mu in self.raw["inputs"][var_name]["terms"][term]["knots"]]
                self.assertEqual(len(averaged), len(from_model))
                for a, b in zip(averaged, from_model):
                    self.assertAlmostEqual(a, b, delta=EPS)

    def test_scenarios_match_prerecorded_expectations(self) -> None:
        for scenario in self.scenarios:
            with self.subTest(scenario=scenario["id"]):
                result = self.model.infer(scenario["inputs"])
                expected = scenario["expected"]
                self.assertEqual(result["winners"], [expected["term"]])
                self.assertAlmostEqual(result["z"], float(expected["z"]), delta=0.002)
                self.assertFalse(result["ambiguous"])

    def test_boundary_values_are_accepted(self) -> None:
        for x, y in ((0, 0), (0, 100), (100, 0), (100, 100)):
            with self.subTest(x=x, y=y):
                result = self.model.infer({
                    "slow_response": x,
                    "hf_oscillation": y,
                })
                self.assertTrue(0.0 <= result["z"] <= 1.0)
                for mfs in result["memberships"].values():
                    for mu in mfs.values():
                        self.assertTrue(0.0 <= mu <= 1.0)

    def test_invalid_numeric_ranges(self) -> None:
        for bad in (-0.1, 100.1, float("nan"), float("inf"), "85", None, True):
            with self.subTest(bad=bad):
                with self.assertRaises(ModelError):
                    self.model.fuzzify("slow_response", bad)

    def test_missing_and_unknown_inputs(self) -> None:
        with self.assertRaisesRegex(ModelError, "Не заданы входные переменные"):
            self.model.infer({"slow_response": 50})
        with self.assertRaisesRegex(ModelError, "Неизвестные входные переменные"):
            self.model.infer({
                "slow_response": 50,
                "hf_oscillation": 50,
                "extra": 1,
            })

    def test_zero_area_is_reported_instead_of_division(self) -> None:
        grid = [0.0, 0.25, 0.5, 0.75, 1.0]
        with self.assertRaisesRegex(ModelError, "нет активных правил"):
            _defuzzify([0.0] * len(grid), grid)

    def test_output_mf_key_points(self) -> None:
        l = self.model.output_terms["L"]
        m = self.model.output_terms["M"]
        h = self.model.output_terms["H"]
        self.assertAlmostEqual(output_membership(l, 0.0), 1.0)
        self.assertAlmostEqual(output_membership(l, 0.25), 0.5)
        self.assertAlmostEqual(output_membership(l, 0.5), 0.0)
        self.assertAlmostEqual(output_membership(m, 0.25), 0.0)
        self.assertAlmostEqual(output_membership(m, 0.5), 1.0)
        self.assertAlmostEqual(output_membership(m, 0.75), 0.0)
        self.assertAlmostEqual(output_membership(h, 0.5), 0.0)
        self.assertAlmostEqual(output_membership(h, 0.75), 0.5)
        self.assertAlmostEqual(output_membership(h, 1.0), 1.0)

    def test_rule_matrix_semantics(self) -> None:
        by_pair = {
            tuple(term for _, term in rule["conditions"]): rule["then"]
            for rule in self.model.rules
        }
        self.assertEqual(by_pair[("L", "L")], "M")
        self.assertEqual(by_pair[("L", "H")], "L")
        self.assertEqual(by_pair[("H", "L")], "H")
        self.assertEqual(by_pair[("H", "H")], "M")

    def test_alpha_and_mu_at_zstar_are_different(self) -> None:
        result = self.model.infer({"slow_response": 85, "hf_oscillation": 10})
        alpha = max(item["alpha"] for item in result["activations"])
        mu_at_zstar = result["output_memberships"][result["winners"][0]]
        self.assertAlmostEqual(alpha, 1.0)
        self.assertAlmostEqual(mu_at_zstar, 0.6667, delta=0.001)
        self.assertGreater(alpha - mu_at_zstar, 0.3)

    def test_gap_in_input_coverage_is_rejected(self) -> None:
        raw = copy.deepcopy(self.raw)
        for var in raw["inputs"].values():
            for term in var["terms"].values():
                knots = term["knots"]
                knots[4][1] = 0.0  # x = 40
                knots[5][1] = 0.0  # x = 50
        with self.assertRaisesRegex(ModelError, "нет активных термов"):
            FuzzyModel(raw)

    def test_survey_uses_five_experts_and_binary_answers(self) -> None:
        for var in self.survey["variables"].values():
            for term, answers in var.items():
                self.assertEqual(len(answers), 5)
                for row in answers:
                    self.assertEqual(len(row), 11)
                    self.assertTrue(all(value in (0, 1) for value in row))


if __name__ == "__main__":
    unittest.main(verbosity=2)
