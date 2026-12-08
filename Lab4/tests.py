"""Проверки модели И/ИЛИ-графа (python -m unittest tests -v)."""

from __future__ import annotations

import copy
import unittest
from pathlib import Path

from andor import EPS, Graph, ModelError, control_test, evaluate, leaders, load_json, rank_outputs

BASE = Path(__file__).parent


class TestAndOrGraph(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = load_json(BASE / "graph.json")
        self.graph = Graph(self.raw)
        self.scenarios = load_json(BASE / "scenarios.json")["scenarios"]

    def test_control_formulas_from_assignment(self) -> None:
        control_test()

    def test_graph_size(self) -> None:
        self.assertGreaterEqual(len(self.graph.inputs), 10)
        self.assertGreaterEqual(len(self.graph.outputs), 10)
        self.assertEqual(len(self.graph.inputs), 19)
        self.assertEqual(len(self.graph.outputs), 13)
        self.assertEqual(len(self.graph.groups), 17)

    def test_manual_node(self) -> None:
        # u08 = k_AND * min(e05, e15) = 0.8 * min(0.8, 0.9) = 0.64
        inputs = {nid: 0.0 for nid in self.graph.inputs}
        inputs.update({"e05": 0.8, "e15": 0.9, "e11": 1.0, "e12": 1.0})
        values, _ = evaluate(self.graph, inputs)
        self.assertAlmostEqual(values["u08"], 0.64, delta=EPS)
        self.assertAlmostEqual(values["r06"], 0.85 * 0.64, delta=EPS)

    def test_scenarios_expected_leaders(self) -> None:
        for scenario in self.scenarios:
            with self.subTest(scenario=scenario["id"]):
                values, _ = evaluate(self.graph, scenario["inputs"])
                self.assertEqual(sorted(leaders(self.graph, values)),
                                 sorted(scenario["expected"]))

    def test_equal_maxima_are_all_shown(self) -> None:
        scenario = next(s for s in self.scenarios if s["id"] == "S4_equal_maxima")
        values, _ = evaluate(self.graph, scenario["inputs"])
        ranked = rank_outputs(self.graph, values)
        self.assertEqual([nid for rank, nid, _ in ranked if rank == 1], ["r06", "r08"])

    def test_missing_input_is_not_zero(self) -> None:
        scenario = copy.deepcopy(self.scenarios[0])
        del scenario["inputs"]["e01"]
        with self.assertRaisesRegex(ModelError, "Не заданы входные оценки"):
            evaluate(self.graph, scenario["inputs"])

    def test_unknown_input(self) -> None:
        scenario = copy.deepcopy(self.scenarios[0])
        scenario["inputs"]["e99"] = 0.5
        with self.assertRaisesRegex(ModelError, "Неизвестные входные узлы"):
            evaluate(self.graph, scenario["inputs"])

    def test_value_out_of_range(self) -> None:
        scenario = copy.deepcopy(self.scenarios[0])
        scenario["inputs"]["e01"] = 1.2
        with self.assertRaisesRegex(ModelError, "вне диапазона"):
            evaluate(self.graph, scenario["inputs"])

    def test_cycle_is_reported(self) -> None:
        raw = {
            "nodes": [
                {"id": "a", "kind": "intermediate", "op": "one"},
                {"id": "b", "kind": "intermediate", "op": "one"},
            ],
            "links": [
                {"from": "a", "to": "b", "op": "one", "k": 1.0},
                {"from": "b", "to": "a", "op": "one", "k": 1.0},
            ],
            "and_groups": [],
        }
        with self.assertRaisesRegex(ModelError, "цикл"):
            Graph(raw)

    def test_unknown_operation(self) -> None:
        raw = copy.deepcopy(self.raw)
        raw["links"].append({"from": "e01", "to": "r01", "op": "xor", "k": 0.5})
        with self.assertRaisesRegex(ModelError, "неизвестная операция"):
            Graph(raw)

    def test_missing_k_and(self) -> None:
        raw = copy.deepcopy(self.raw)
        del raw["and_groups"][0]["k_and"]
        with self.assertRaisesRegex(ModelError, "k_AND"):
            Graph(raw)

    def test_k_out_of_range(self) -> None:
        raw = copy.deepcopy(self.raw)
        raw["links"][0]["k"] = -0.1
        with self.assertRaisesRegex(ModelError, "вне диапазона"):
            Graph(raw)


if __name__ == "__main__":
    unittest.main(verbosity=2)
