"""Проверки диалоговой системы Lab6 (python -m unittest tests -v)."""

from __future__ import annotations

import copy
import re
import unittest
from pathlib import Path

from dialogue import (
    DialogueEngine,
    DialogueError,
    KnowledgeBase,
    check_scenario,
    load_json,
    normalize,
    run_scenario,
)

BASE = Path(__file__).parent


class TestKnowledgeBase(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = load_json(BASE / "knowledge.json")
        self.kb = KnowledgeBase(copy.deepcopy(self.raw))

    def test_structure(self) -> None:
        self.assertEqual(self.kb.slot_order, [
            "axis", "symptom", "flight_mode", "vibration",
            "airmode_disabled", "thrust_curve", "rate_tuned", "confidence",
        ])
        self.assertGreaterEqual(len(self.kb.safety_rules), 4)
        self.assertGreaterEqual(len(self.kb.diagnosis_rules), 15)
        self.assertGreaterEqual(len(self.kb.faq), 10)
        for name in KnowledgeBase.REQUIRED_TEMPLATES:
            self.assertIn(name, self.kb.templates)

    def test_normalization_and_lexicon(self) -> None:
        text = normalize("Ёлка, КРЕН! Высокочастотная дрожь.")
        self.assertEqual(text, "елка крен высокочастотная дрожь.")
        self.assertEqual(self.kb.find_group(text, "axes"), ["roll"])
        self.assertEqual(self.kb.find_symptoms(text), ["hf_oscillation"])
        self.assertEqual(self.kb.polarity(normalize("Да, всё верно.")), "yes")
        self.assertEqual(self.kb.polarity(normalize("Нет, не отключён.")), "no")
        self.assertEqual(self.kb.polarity(normalize("Не знаю.")), "unknown")

    def test_validation_rejects_missing_template(self) -> None:
        raw = copy.deepcopy(self.raw)
        del raw["templates"]["ack"]
        with self.assertRaisesRegex(DialogueError, "Не хватает шаблонов"):
            KnowledgeBase(raw)

    def test_validation_rejects_bad_slot_type(self) -> None:
        raw = copy.deepcopy(self.raw)
        raw["slots"]["axis"]["type"] = "number"
        with self.assertRaisesRegex(DialogueError, "неизвестный тип"):
            KnowledgeBase(raw)


class TestDialogueEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kb = KnowledgeBase(load_json(BASE / "knowledge.json"))
        cls.scenarios = {
            item["id"]: item for item in load_json(BASE / "scenarios.json")["scenarios"]
        }

    def engine(self) -> DialogueEngine:
        return DialogueEngine(self.kb)

    def test_greeting_asks_axis(self) -> None:
        answer = self.engine().respond("Привет")
        self.assertIn("Здравствуйте", answer)
        self.assertIn("На какой оси", answer)

    def test_free_text_extracts_several_slots(self) -> None:
        engine = self.engine()
        answer = engine.respond("Крен дрожит в Acro, на высоких оборотах.")
        self.assertEqual(engine.slots["axis"], "roll")
        self.assertEqual(engine.slots["symptom"], "hf_oscillation")
        self.assertEqual(engine.slots["flight_mode"], "Acro")
        self.assertIn("уровень вибраций", answer)
        self.assertNotIn("высокие", str(engine.slots))

    def test_ambiguous_answer_triggers_clarification(self) -> None:
        engine = self.engine()
        answer = engine.respond("Что-то аппарат ведёт себя странно, не пойму.")
        self.assertIn("Не совсем понял ось", answer)
        self.assertIn("clarify:axis", engine.route)

    def test_unknown_symptom_is_clarified_then_accepted(self) -> None:
        engine = self.engine()
        engine.respond("Проблема по крену.")
        first = engine.respond("Не знаю.")
        self.assertIn("Опишите поведение", first)
        second = engine.respond("Не уверен.")
        self.assertEqual(engine.slots["symptom"], "unknown")
        self.assertIn("unknown:symptom", engine.route)
        self.assertIn("В каком режиме", second)

    def test_offtopic_and_return_to_pending_question(self) -> None:
        engine = self.engine()
        engine.respond("Проблема по крену.")
        answer = engine.respond("Кстати, какая сегодня погода в Саратове?")
        self.assertIn("выходит за рамки", answer)
        self.assertEqual(engine.pending_slot, "symptom")
        self.assertIn("offtopic", engine.route)
        returned = engine.respond("Давай вернёмся к делу.")
        self.assertIn("Возвращаемся", returned)
        self.assertIn("return:symptom", engine.route)
        self.assertEqual(engine.awaiting, "symptom")

    def test_correction_replaces_axis(self) -> None:
        engine = self.engine()
        engine.respond("Проблема по крену, дрожит.")
        engine.respond("В Acro.")
        answer = engine.respond("Нет, я перепутал: проблема по тангажу.")
        self.assertEqual(engine.slots["axis"], "pitch")
        self.assertIn("исправляю ось", answer)
        self.assertIn("correction:axis", engine.route)

    def test_faq_answers_and_continues_dialogue(self) -> None:
        engine = self.engine()
        answer = engine.respond("Что такое MC_ROLLRATE_P?")
        self.assertIn("пропорциональный коэффициент", answer)
        self.assertIn("faq:faq_rollrate_p", engine.route)
        engine.respond("Понял. Проблема по крену, дрожит.")
        self.assertEqual(engine.slots["axis"], "roll")
        self.assertEqual(engine.slots["symptom"], "hf_oscillation")

    def test_reset_clears_context(self) -> None:
        engine = self.engine()
        engine.respond("Крен дрожит.")
        engine.respond("сброс")
        self.assertEqual(engine.slots, {})
        self.assertEqual(engine.awaiting, "axis")
        self.assertIn("reset", engine.route)

    def test_why_explains_last_recommendation(self) -> None:
        result = run_scenario(self.kb, self.scenarios["N1_normal_roll_hf"])
        answer = result["engine"].respond("Почему?")
        self.assertIn("Рекомендация опирается", answer)
        self.assertIn("D-05", answer)

    def test_help_mentions_domain_and_commands(self) -> None:
        answer = self.engine().respond("Что ты умеешь?")
        self.assertIn("MC_AIRMODE", answer)
        self.assertIn("сброс", answer)


class TestScenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kb = KnowledgeBase(load_json(BASE / "knowledge.json"))
        cls.scenarios_list = load_json(BASE / "scenarios.json")["scenarios"]
        cls.scenarios = {item["id"]: item for item in cls.scenarios_list}

    def test_all_scenarios_match_expectations(self) -> None:
        for scenario in self.scenarios_list:
            with self.subTest(scenario=scenario["id"]):
                self.assertEqual(check_scenario(self.kb, scenario), [])

    def test_normal_dialogue_has_more_than_ten_sentences(self) -> None:
        scenario = self.scenarios["N1_normal_roll_hf"]
        result = run_scenario(self.kb, scenario)
        bot_text = " ".join(
            turn["text"] for turn in result["transcript"] if turn["role"] == "bot"
        )
        sentences = [part for part in re.split(r"[.!?]+", bot_text) if part.strip()]
        self.assertGreater(len(sentences), 10)
        self.assertGreaterEqual(
            sum(1 for turn in result["transcript"] if turn["role"] == "user"), 8
        )

    def test_normal_recommendation_uses_roll_parameter(self) -> None:
        result = run_scenario(self.kb, self.scenarios["N1_normal_roll_hf"])
        self.assertEqual(result["final"]["type"], "recommendation")
        self.assertIn("MC_ROLLRATE_P", result["last_bot"])
        self.assertIn("20–30%", result["last_bot"])

    def test_safety_refusal_blocks_pid_change(self) -> None:
        result = run_scenario(self.kb, self.scenarios["N5_safety_refusal"])
        self.assertEqual(result["final"]["type"], "refusal")
        self.assertIn("MC_AIRMODE", result["last_bot"])
        self.assertNotIn("Рекомендация: уменьшите", result["last_bot"])

    def test_conflict_uses_lab5_note(self) -> None:
        result = run_scenario(self.kb, self.scenarios["N7_conflict_high_vibration"])
        self.assertEqual(result["final"]["type"], "recommendation")
        self.assertIn("не меняйте MC_ROLLRATE_P", result["last_bot"])
        self.assertIn("Lab5", result["last_bot"])

    def test_offtopic_scenario_returns_to_task(self) -> None:
        result = run_scenario(self.kb, self.scenarios["N3_offtopic_and_return"])
        self.assertIn("offtopic", result["route"])
        self.assertIn("return:symptom", result["route"])
        self.assertEqual(result["final"]["type"], "recommendation")


if __name__ == "__main__":
    unittest.main(verbosity=2)
