"""Диалоговая система консультации по настройке PID в PX4.

Детерминированный движок: лексикон и слоты извлекаются из knowledge.json,
состояние диалога хранится в слотах, ответы строятся по шаблонам и правилам.
Поддерживаются уточняющие вопросы, исправления, вопросы по теме (FAQ),
уход от темы с возвратом и проверка предусловий безопасности.

Только стандартная библиотека Python.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable

BASE = Path(__file__).parent


class DialogueError(ValueError):
    """Понятная ошибка базы знаний, сценария или состояния диалога."""


# ---------------------------------------------------------------------------
# Загрузка и проверка базы знаний
# ---------------------------------------------------------------------------
def load_json(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise DialogueError(f"Файл не найден: {path}")
    with path.open("r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError as exc:
            raise DialogueError(f"Неверный JSON в {path}: {exc}") from exc


def normalize(text: str) -> str:
    """Нижний регистр, ё → е, удаление пунктуации, сжатие пробелов."""
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^a-zа-я0-9_.\-\s]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _phrase_present(text: str, phrase: str) -> bool:
    """Проверка фразы или регулярного фрагмента в нормализованном тексте."""
    phrase = normalize(phrase)
    if not phrase:
        return False
    if ".*" in phrase:
        try:
            return re.search(phrase, text) is not None
        except re.error:
            return False
    if " " not in phrase and len(phrase) <= 3:
        pattern = rf"(?<![a-zа-я0-9]){re.escape(phrase)}(?![a-zа-я0-9])"
        return re.search(pattern, text) is not None
    return phrase in text


def _has_any(text: str, phrases: Iterable[str]) -> bool:
    return any(_phrase_present(text, phrase) for phrase in phrases)


class KnowledgeBase:
    """Проверенная база знаний с удобными запросами к лексикону."""

    REQUIRED_TEMPLATES = [
        "greeting", "greeting_next", "ack", "ack_low", "clarify", "repeat",
        "clarify_unknown", "offtopic", "offtopic_persist", "return",
        "correction_axis", "correction_symptom", "correction_other",
        "summary", "summary_no", "summary_fix_axis", "summary_fix_symptom",
        "summary_fix_mode", "summary_fix_vibration", "summary_fix_preconditions",
        "refusal", "recommendation", "done", "thanks", "bye", "reset", "help",
        "why_no_rec", "no_data", "followup", "caveat_low_confidence",
        "caveat_unknown", "conflict_note",
    ]

    def __init__(self, raw: dict[str, Any]):
        if not isinstance(raw, dict):
            raise DialogueError("База знаний должна быть JSON-объектом")
        for key in ("meta", "lexicon", "slots", "templates", "safety_rules", "diagnosis_rules", "faq"):
            if key not in raw:
                raise DialogueError(f"В базе знаний отсутствует секция {key!r}")
        if not isinstance(raw["slots"], dict) or not raw["slots"]:
            raise DialogueError("Секция slots должна быть непустым объектом")
        if not isinstance(raw["templates"], dict):
            raise DialogueError("Секция templates должна быть объектом")
        missing = [name for name in self.REQUIRED_TEMPLATES if name not in raw["templates"]]
        if missing:
            raise DialogueError(f"Не хватает шаблонов: {', '.join(missing)}")

        self.raw = raw
        self.meta: dict[str, Any] = raw["meta"]
        self.lexicon: dict[str, dict[str, list[str]]] = raw["lexicon"]
        self.slots: dict[str, dict[str, Any]] = raw["slots"]
        self.templates: dict[str, str] = raw["templates"]
        self.safety_rules: list[dict[str, Any]] = raw["safety_rules"]
        self.diagnosis_rules: list[dict[str, Any]] = raw["diagnosis_rules"]
        self.faq: list[dict[str, Any]] = raw["faq"]

        order = self.meta.get("slot_order")
        if not isinstance(order, list) or not order:
            raise DialogueError("meta.slot_order должен быть непустым списком")
        for key in order:
            if key not in self.slots:
                raise DialogueError(f"meta.slot_order ссылается на неизвестный слот {key!r}")
        self.slot_order = list(order)

        for key, slot in self.slots.items():
            if slot.get("type") not in ("choice", "yesno"):
                raise DialogueError(f"Слот {key}: неизвестный тип {slot.get('type')!r}")
            if not slot.get("question"):
                raise DialogueError(f"Слот {key}: отсутствует question")
            if slot.get("type") == "choice" and not slot.get("options"):
                raise DialogueError(f"Слот {key}: для choice нужны options")

        for group, values in self.lexicon.items():
            if isinstance(values, list):
                if not values or not all(isinstance(t, str) and t for t in values):
                    raise DialogueError(f"Лексикон {group}: нужен непустой список строк")
                continue
            if not isinstance(values, dict):
                raise DialogueError(f"Лексикон {group}: ожидался объект или список")
            for name, terms in values.items():
                if not isinstance(terms, list) or not terms:
                    raise DialogueError(f"Лексикон {group}/{name}: нужен непустой список")
                if not all(isinstance(t, str) and t for t in terms):
                    raise DialogueError(f"Лексикон {group}/{name}: термины должны быть непустыми строками")

        for rule in self.safety_rules + self.diagnosis_rules:
            if not rule.get("id") or not rule.get("action") or not isinstance(rule.get("when"), dict):
                raise DialogueError(f"Правило без id/action/when: {rule!r}")
        for item in self.faq:
            if not item.get("id") or not item.get("answer") or not item.get("keywords"):
                raise DialogueError(f"FAQ без id/answer/keywords: {item!r}")

    # -- лексикон -----------------------------------------------------------
    def find_group(self, text: str, group: str) -> list[str]:
        values = self.lexicon.get(group, {})
        if not isinstance(values, dict):
            return []
        found: list[str] = []
        for key, terms in values.items():
            if _has_any(text, terms):
                found.append(key)
        return found

    def find_symptoms(self, text: str) -> list[str]:
        found = self.find_group(text, "symptoms")
        priority = self.meta.get("symptom_priority", list(found))
        ordered = [key for key in priority if key in found]
        # «медленные колебания» — это не просто медленная реакция.
        if "slow_oscillation" in ordered and "slow_response" in ordered:
            ordered.remove("slow_response")
        return ordered

    def find_level(self, text: str) -> str | None:
        for key in ("high", "medium", "low"):
            if _has_any(text, self.lexicon.get("vibration_levels", {}).get(key, [])):
                return key
        return None

    def find_confidence(self, text: str) -> str | None:
        if _has_any(text, self.lexicon.get("confidence", {}).get("low", [])):
            return "low"
        if _has_any(text, self.lexicon.get("confidence", {}).get("high", [])):
            return "high"
        return None

    def polarity(self, text: str) -> str | None:
        if _has_any(text, self.lexicon.get("unknown", [])):
            return "unknown"
        if _has_any(text, self.lexicon.get("no", [])):
            return "no"
        if _has_any(text, self.lexicon.get("yes", [])):
            return "yes"
        return None

    def is_vague(self, text: str) -> bool:
        return _has_any(text, self.lexicon.get("vague", []))

    def is_greeting(self, text: str) -> bool:
        return _has_any(text, self.lexicon.get("greeting", []))

    def is_thanks(self, text: str) -> bool:
        return _has_any(text, self.lexicon.get("thanks", []))

    def is_bye(self, text: str) -> bool:
        return _has_any(text, self.lexicon.get("bye", []))

    def is_reset(self, text: str) -> bool:
        return _has_any(text, self.lexicon.get("reset", []))

    def is_help(self, text: str) -> bool:
        return _has_any(text, self.lexicon.get("help", []))

    def is_why(self, text: str) -> bool:
        return _has_any(text, self.lexicon.get("why", []))

    def is_return(self, text: str) -> bool:
        explicit = [
            "вернемся", "вернёмся", "вернуться", "продолжим",
            "к делу", "по теме", "давай дальше", "возвращаемся",
        ]
        return _has_any(text, explicit)

    def is_correction(self, text: str) -> bool:
        explicit = [
            "перепутал", "перепутала", "ошибся", "ошиблась", "ошибка",
            "на самом деле", "точнее", "исправ", "я имел в виду",
            "поправк", "неправильно",
        ]
        if _has_any(text, explicit):
            return True
        if text.startswith("нет") and (self.find_group(text, "axes") or self.find_symptoms(text)):
            return True
        return False

    def is_offtopic(self, text: str) -> bool:
        if _has_any(text, self.lexicon.get("domain_markers", [])):
            return False
        return _has_any(text, self.lexicon.get("offtopic", []))

    def find_faq(self, text: str) -> dict[str, Any] | None:
        for item in self.faq:
            if _has_any(text, item["keywords"]):
                return item
        return None

    def condition(self, cond: dict[str, Any], slots: dict[str, str], symptoms: list[str]) -> bool:
        """Проверка условия правила: симптомы, ось, режим и обычные слоты."""
        for key, value in cond.items():
            if key == "symptoms_any":
                if not set(value) & set(symptoms):
                    return False
            elif key == "symptoms_all":
                if not set(value) <= set(symptoms):
                    return False
            elif key == "unless":
                # Вложенное исключение: правило не срабатывает, если условие истинно.
                if isinstance(value, dict) and self.condition(value, slots, symptoms):
                    return False
            elif key == "axis":
                if slots.get("axis") not in value:
                    return False
            elif key in ("mode", "flight_mode"):
                if slots.get("flight_mode") not in value:
                    return False
            elif key in ("vibration", "confidence", "airmode_disabled", "thrust_curve", "rate_tuned"):
                if slots.get(key) not in value:
                    return False
            else:
                if slots.get(key) not in value:
                    return False
        return True


# ---------------------------------------------------------------------------
# Диалоговый движок
# ---------------------------------------------------------------------------
class DialogueEngine:
    def __init__(self, kb: KnowledgeBase):
        self.kb = kb
        self.reset()

    # -- состояние ----------------------------------------------------------
    def reset(self) -> None:
        self.slots: dict[str, str] = {}
        self.symptoms: list[str] = []
        self.history: list[dict[str, str]] = []
        self.turn = 0
        self.stage = "collect"
        self.awaiting: str | None = None
        self.pending_slot: str | None = None
        self.offtopic_count = 0
        self.clarify_count: dict[str, int] = {}
        self.route: list[str] = []
        self.asked: set[str] = set()
        self.confirmed = False
        self.finished = False
        self.last_recommendation: dict[str, Any] | None = None
        self.last_reasons: list[str] = []

    # -- запуск / публичный ответ ------------------------------------------
    def start(self) -> str:
        self.route.append("start")
        self.awaiting = "axis"
        self.asked.add("axis")
        self.route.append("ask:axis")
        question = self.kb.slots["axis"]["question"]
        return self.kb.templates["greeting_next"].format(question=question)

    def respond(self, user_text: str) -> str:
        raw = (user_text or "").strip()
        text = normalize(raw)
        self.turn += 1
        self.history.append({"role": "user", "text": raw, "normalized": text})

        if not text:
            answer = self._say(self.kb.templates["no_data"])
            self.history.append({"role": "bot", "text": answer})
            return answer

        if self.kb.is_reset(text):
            self.reset()
            self.route.append("reset")
            answer = "Сбрасываю контекст. " + self.start()
            self.history.append({"role": "bot", "text": answer})
            return answer

        if self.kb.is_help(text):
            question = self._current_question()
            answer = self.kb.templates["help"].format(question=question)
            self.history.append({"role": "bot", "text": answer})
            return answer

        if self.kb.is_bye(text):
            self.finished = True
            self.route.append("bye")
            answer = self.kb.templates["bye"]
            self.history.append({"role": "bot", "text": answer})
            return answer

        if self.kb.is_thanks(text):
            suffix = ""
            if self.awaiting and self.awaiting in self.kb.slots:
                suffix = " " + self._question(self.awaiting)
            answer = self.kb.templates["thanks"] + suffix
            self.history.append({"role": "bot", "text": answer})
            return answer

        # Явный возврат к теме после отвлечения.
        if self.pending_slot and self.kb.is_return(text):
            slot = self.pending_slot
            value = self._extract_for_slot(slot, text)
            if value is not None:
                self.route.append("return:" + slot)
                self.awaiting = slot
                self.pending_slot = None
                prefix = self.kb.templates["return"].format(question="") + " "
                answer = self._commit({slot: value}, prefix=prefix, from_return=True)
                self.history.append({"role": "bot", "text": answer})
                return answer
            self.route.append("return:" + slot)
            self.awaiting = slot
            self.pending_slot = None
            answer = self.kb.templates["return"].format(question=self._question(slot))
            self.history.append({"role": "bot", "text": answer})
            return answer

        # После ответа «нет» на подтверждение уточняем, что именно исправить.
        if self.awaiting == "correction_target":
            answer = self._handle_confirm_target(text)
            if answer is not None:
                self.history.append({"role": "bot", "text": answer})
                return answer

        # Исправление ранее названного слота.
        if self.kb.is_correction(text):
            answer = self._handle_correction(text)
            self.history.append({"role": "bot", "text": answer})
            return answer

        # Вопрос по предметной области (FAQ) важнее общего «почему».
        # FAQ срабатывает только на вопрос, иначе обычный ответ «В Acro»
        # был бы принят за запрос «Что такое Acro?».
        faq = self.kb.find_faq(text) if self._looks_like_question(raw, text) else None
        if faq:
            answer = self._handle_faq(faq)
            self.history.append({"role": "bot", "text": answer})
            return answer

        if self.kb.is_why(text):
            answer = self._handle_why()
            self.history.append({"role": "bot", "text": answer})
            return answer

        if self.kb.is_offtopic(text):
            answer = self._handle_offtopic()
            self.history.append({"role": "bot", "text": answer})
            return answer

        updates, flags = self._parse(text)
        greeting = self.kb.is_greeting(text)

        if not updates and not flags:
            if greeting:
                question = self._current_question()
                answer = self.kb.templates["greeting_next"].format(question=question)
            elif self.awaiting:
                answer = self._handle_unclear(text)
            else:
                answer = self.kb.templates["no_data"]
            self.history.append({"role": "bot", "text": answer})
            return answer

        prefix = ""
        if greeting:
            prefix = "Здравствуйте!"
        answer = self._commit(updates, prefix=prefix, flags=flags)
        self.history.append({"role": "bot", "text": answer})
        return answer

    @staticmethod
    def _looks_like_question(raw: str, text: str) -> bool:
        if "?" in raw:
            return True
        starters = (
            "что ", "как ", "почему", "зачем", "объясни", "расскажи",
            "подскажи", "чем ", "какой ", "какая ", "какие ", "где ", "когда ",
        )
        return any(text == item.strip() or text.startswith(item) for item in starters)

    # -- разбор ответа ------------------------------------------------------
    def _parse(self, text: str) -> tuple[dict[str, Any], set[str]]:
        updates: dict[str, Any] = {}
        flags: set[str] = set()
        awaiting = self.awaiting

        axes = self.kb.find_group(text, "axes")
        symptoms = self.kb.find_symptoms(text)
        mode = self.kb.find_group(text, "modes")
        vibration = self.kb.find_level(text)
        confidence = self.kb.find_confidence(text)
        polarity = self.kb.polarity(text)
        vague = self.kb.is_vague(text)

        # Целевой разбор текущего вопроса.
        if awaiting in ("airmode_disabled", "thrust_curve", "rate_tuned"):
            value = self._yesno_value(awaiting, text)
            if value is not None:
                updates[awaiting] = value
        elif awaiting == "axis":
            if len(axes) == 1:
                updates["axis"] = axes[0]
            elif len(axes) > 1:
                flags.add("ambiguous_axis")
        elif awaiting == "symptom":
            if symptoms:
                updates["symptoms"] = symptoms
            elif vague or polarity == "unknown":
                flags.add("unknown_symptom")
        elif awaiting == "flight_mode":
            if mode:
                # Если названо несколько режимов, основным считаем первый:
                # «В Acro, в стабилизации почти не заметно» → Acro.
                updates["flight_mode"] = mode[0]
        elif awaiting == "vibration":
            if vibration:
                updates["vibration"] = vibration
            elif vague or polarity == "unknown":
                flags.add("unknown_vibration")
        elif awaiting == "confidence":
            if confidence:
                updates["confidence"] = confidence
            elif _has_any(text, ["низк"]):
                updates["confidence"] = "low"
            elif _has_any(text, ["высок"]):
                updates["confidence"] = "high"
            elif vague or polarity == "unknown":
                flags.add("unknown_confidence")
        elif awaiting == "confirm":
            if polarity is not None:
                updates["confirm"] = polarity

        # Свободный разбор: пользователь может сообщить несколько фактов сразу.
        if "axis" not in updates:
            if len(axes) == 1 and "axis" not in self.slots:
                updates["axis"] = axes[0]
            elif len(axes) > 1 and awaiting != "axis":
                flags.add("ambiguous_axis")

        if "symptoms" not in updates and symptoms:
            if awaiting == "symptom" or not self.symptoms:
                updates["symptoms"] = symptoms
            else:
                merged = list(self.symptoms)
                for item in symptoms:
                    if item not in merged:
                        merged.append(item)
                if merged != self.symptoms:
                    updates["symptoms"] = merged

        if "flight_mode" not in updates and mode:
            if awaiting == "flight_mode" or "flight_mode" not in self.slots:
                updates["flight_mode"] = mode[0]

        if "vibration" not in updates and vibration:
            vibration_context = _has_any(text, ["вибрац", "вибро", "тряс", "шум", "лог"])
            if awaiting == "vibration" or (vibration_context and "vibration" not in self.slots):
                updates["vibration"] = vibration

        if "confidence" not in updates and confidence:
            explicit_confidence = _has_any(text, ["уверен", "уверенность"])
            if awaiting == "confidence" or (explicit_confidence and "confidence" not in self.slots):
                updates["confidence"] = confidence

        if not updates and not flags and vague:
            flags.add("vague")

        return updates, flags

    def _yesno_value(self, slot: str, text: str) -> str | None:
        """Полярность с учётом формулировок конкретного предусловия."""
        if slot == "airmode_disabled":
            if _has_any(text, ["не отключ", "airmode 1", "airmode = 1", "airmode включ"]):
                return "no"
            if _has_any(text, ["отключ", "airmode 0", "airmode = 0"]):
                return "yes"
        elif slot == "thrust_curve":
            if _has_any(text, ["не установлен", "не настроен", "отсутств", "нет кривой", "не стоит"]):
                return "no"
            if _has_any(text, ["установлен", "настроен", "стоит", "есть кривая", "thr_mdl_fac"]):
                return "yes"
        elif slot == "rate_tuned":
            if _has_any(text, ["не настроен", "не настраивал", "не трогал"]):
                return "no"
            if _has_any(text, ["настроен", "настраивал", "отстроен"]):
                return "yes"
        return self.kb.polarity(text)

    def _extract_for_slot(self, slot: str, text: str) -> Any | None:
        if slot in ("airmode_disabled", "thrust_curve", "rate_tuned"):
            return self._yesno_value(slot, text)
        if slot == "axis":
            axes = self.kb.find_group(text, "axes")
            return axes[0] if len(axes) == 1 else None
        if slot == "symptom":
            symptoms = self.kb.find_symptoms(text)
            return symptoms if symptoms else None
        if slot == "flight_mode":
            modes = self.kb.find_group(text, "modes")
            return modes[0] if len(modes) == 1 else None
        if slot == "vibration":
            return self.kb.find_level(text)
        if slot == "confidence":
            return self.kb.find_confidence(text)
        return None

    # -- применение и продолжение ------------------------------------------
    def _commit(self, updates: dict[str, Any], prefix: str = "", flags: set[str] | None = None,
                from_return: bool = False) -> str:
        flags = flags or set()
        changed: list[str] = []

        if "confirm" in updates:
            return self._handle_confirm(updates["confirm"], prefix)

        if "axis" in updates:
            self._set_slot("axis", updates["axis"])
            changed.append("axis")
        if "symptoms" in updates:
            self._set_slot("symptoms", updates["symptoms"])
            changed.append("symptoms")
        for key in ("flight_mode", "vibration", "airmode_disabled", "thrust_curve", "rate_tuned", "confidence"):
            if key in updates:
                self._set_slot(key, updates[key])
                changed.append(key)

        self.awaiting = None

        ack = ""
        if changed:
            template = self.kb.templates["ack_low"] if self.slots.get("confidence") == "low" else self.kb.templates["ack"]
            ack = template.format(items=self._items(changed))
            if from_return:
                ack = "Возвращаемся. " + ack

        if flags:
            clarification = self._handle_flags(flags)
            if clarification:
                return self._join(prefix, ack, clarification)

        # Счётчики уточнений сбрасываем только после успешного разбора.
        self.clarify_count.clear()
        return self._continue(prefix + (" " + ack if ack else ""))

    def _handle_confirm(self, value: str, prefix: str) -> str:
        if value == "yes":
            self.confirmed = True
            self.route.append("confirm:yes")
            return self._final(prefix)
        if value == "no":
            self.route.append("confirm:no")
            self.confirmed = False
            self.stage = "collect"
            self.awaiting = "correction_target"
            return self._join(prefix, self.kb.templates["summary_no"])
        # «не знаю» на подтверждение — повторяем вопрос.
        self.awaiting = "confirm"
        return self._join(prefix, self.kb.templates["repeat"].format(
            question="Ответьте «да» или «нет»: всё, что я записал, верно?"))

    def _continue(self, prefix: str = "") -> str:
        if self.stage == "done":
            self.stage = "collect"
            self.confirmed = False

        slot = self._next_slot()
        if slot:
            self.awaiting = slot
            self.asked.add(slot)
            self.route.append("ask:" + slot)
            return self._join(prefix, self._question(slot))

        if not self.confirmed:
            self.stage = "confirm"
            self.awaiting = "confirm"
            self.route.append("confirm")
            summary = self._summary()
            return self._join(prefix, self.kb.templates["summary"].format(summary=summary))

        return self._final(prefix)

    def _next_slot(self) -> str | None:
        for key in self.kb.slot_order:
            if key in self.slots:
                continue
            # Rate Controller по рысканию в модели Lab3 не является предусловием
            # для изменения Attitude Controller по roll/pitch.
            if key == "rate_tuned" and self.slots.get("axis") == "yaw":
                continue
            return key
        return None

    def _set_slot(self, key: str, value: Any) -> None:
        if key == "symptoms":
            symptoms = list(value)
            self.symptoms = symptoms
            if symptoms:
                self.slots["symptom"] = symptoms[0]
            else:
                self.slots["symptom"] = "unknown"
        elif key == "symptom":
            self.slots["symptom"] = value
        else:
            self.slots[key] = str(value)
        self.confirmed = False
        self.stage = "collect"

    # -- уточнения и непонятные ответы -------------------------------------
    def _handle_flags(self, flags: set[str]) -> str:
        if "ambiguous_axis" in flags:
            self.awaiting = "axis"
            self.route.append("clarify:axis")
            return self.kb.slots["axis"]["clarify"]
        if "vague" in flags:
            slot = self.awaiting if self.awaiting in self.kb.slots else "axis"
            self.awaiting = slot
            self.route.append("clarify:" + slot)
            return self.kb.slots[slot]["clarify"]
        if "unknown_symptom" in flags:
            return self._clarify_or_unknown("symptom")
        if "unknown_vibration" in flags:
            return self._clarify_or_unknown("vibration")
        if "unknown_confidence" in flags:
            return self._clarify_or_unknown("confidence")
        return ""

    def _clarify_or_unknown(self, slot: str) -> str:
        count = self.clarify_count.get(slot, 0) + 1
        self.clarify_count[slot] = count
        if count <= 1:
            self.awaiting = slot
            self.route.append("clarify:" + slot)
            return self.kb.slots[slot]["clarify"]
        self._set_slot(slot, "unknown")
        self.awaiting = None
        self.clarify_count.pop(slot, None)
        self.route.append("unknown:" + slot)
        ack = self.kb.templates["clarify_unknown"].format(question="")
        return self._continue(ack.strip())

    def _handle_unclear(self, text: str) -> str:
        if self.stage == "confirm" or self.awaiting == "correction_target":
            return self.kb.templates["repeat"].format(
                question="Ответьте «да» или «нет»: всё, что я записал, верно?")
        if self.kb.is_vague(text) or self.kb.polarity(text) == "unknown":
            return self._clarify_or_unknown(self.awaiting) if self.awaiting else self.kb.templates["no_data"]
        return self.kb.templates["repeat"].format(question=self._current_question())

    # -- исправления --------------------------------------------------------
    def _handle_correction(self, text: str) -> str:
        # В конструкции «не X, а Y» предпочитаем часть после «а».
        tail = text.split(" а ", 1)[-1] if " а " in text else text
        axes = self.kb.find_group(tail, "axes") or self.kb.find_group(text, "axes")
        symptoms = self.kb.find_symptoms(tail) or self.kb.find_symptoms(text)

        changed: list[str] = []
        if len(axes) == 1:
            self._set_slot("axis", axes[0])
            changed.append("axis")
        if symptoms:
            self._set_slot("symptoms", symptoms)
            changed.append("symptoms")

        if not changed:
            self.awaiting = "correction_target"
            self.route.append("correction:ask")
            return self.kb.templates["summary_no"]

        self.route.append("correction:" + ",".join(changed))
        self.awaiting = None
        self.clarify_count.clear()
        if changed == ["axis"]:
            ack = self.kb.templates["correction_axis"].format(
                value=self.kb.meta["axis_labels"].get(axes[0], axes[0]))
        elif changed == ["symptoms"]:
            ack = self.kb.templates["correction_symptom"].format(
                value=self._symptom_labels(symptoms))
        else:
            ack = self.kb.templates["correction_other"].format(items=self._items(changed))
        return self._continue(ack)

    def _handle_confirm_target(self, text: str) -> str | None:
        if self.awaiting != "correction_target":
            return None

        # Пользователь может сразу назвать новое значение, например «тангаж».
        axes = self.kb.find_group(text, "axes")
        symptoms = self.kb.find_symptoms(text)
        modes = self.kb.find_group(text, "modes")
        vibration = self.kb.find_level(text)
        if len(axes) == 1:
            self._set_slot("axis", axes[0])
            self.awaiting = None
            self.route.append("correction:axis")
            ack = self.kb.templates["correction_axis"].format(
                value=self.kb.meta["axis_labels"].get(axes[0], axes[0]))
            return self._continue(ack)
        if symptoms:
            self._set_slot("symptoms", symptoms)
            self.awaiting = None
            self.route.append("correction:symptoms")
            ack = self.kb.templates["correction_symptom"].format(
                value=self._symptom_labels(symptoms))
            return self._continue(ack)
        if len(modes) == 1:
            self._set_slot("flight_mode", modes[0])
            self.awaiting = None
            self.route.append("correction:flight_mode")
            return self._continue("Понял, исправляю режим на «{}».".format(modes[0]))
        if vibration:
            self._set_slot("vibration", vibration)
            self.awaiting = None
            self.route.append("correction:vibration")
            return self._continue("Понял, исправляю уровень вибраций.")

        if _has_any(text, ["ось", "крен", "тангаж", "рыскан"]):
            self.awaiting = "axis"
            return self.kb.templates["summary_fix_axis"]
        if _has_any(text, ["симптом", "признак", "поведен"]):
            self.awaiting = "symptom"
            return self.kb.templates["summary_fix_symptom"]
        if _has_any(text, ["режим"]):
            self.awaiting = "flight_mode"
            return self.kb.templates["summary_fix_mode"]
        if _has_any(text, ["вибрац", "тряс"]):
            self.awaiting = "vibration"
            return self.kb.templates["summary_fix_vibration"]
        if _has_any(text, ["предуслов", "airmode", "thrust", "rate"]):
            self.awaiting = "airmode_disabled"
            self.slots.pop("airmode_disabled", None)
            self.slots.pop("thrust_curve", None)
            self.slots.pop("rate_tuned", None)
            return self.kb.templates["summary_fix_preconditions"].format(
                question=self._question("airmode_disabled"))
        return "Не понял, что исправить. " + self.kb.templates["summary_no"]

    # -- вопросы по теме и отвлечения --------------------------------------
    def _handle_faq(self, item: dict[str, Any]) -> str:
        self.route.append("faq:" + item["id"])
        answer = item["answer"]
        if self.stage == "confirm":
            answer += " " + self.kb.templates["summary"].format(summary=self._summary())
        elif self.awaiting:
            answer += " " + self._question(self.awaiting)
        elif self.stage != "done":
            slot = self._next_slot() or "axis"
            self.awaiting = slot
            answer += " " + self._question(slot)
        return answer

    def _handle_why(self) -> str:
        self.route.append("why")
        if self.last_recommendation:
            reasons = self.last_reasons or ["правила безопасности и диагностические правила базы знаний"]
            answer = "Рекомендация опирается на: " + "; ".join(reasons) + "."
            if self.last_recommendation.get("actions"):
                answer += " Действия: " + "; ".join(self.last_recommendation["actions"]) + "."
        else:
            answer = self.kb.templates["why_no_rec"].format(question="")
        if self.awaiting:
            answer += " " + self._question(self.awaiting)
        elif self.stage == "done":
            answer += " " + self.kb.templates["done"]
        else:
            answer += " " + self.kb.templates["why_no_rec"].format(question=self._current_question())
        return answer.strip()

    def _handle_offtopic(self) -> str:
        self.offtopic_count += 1
        self.route.append("offtopic")
        if self.awaiting and self.awaiting in self.kb.slots:
            self.pending_slot = self.awaiting
        if not self.pending_slot:
            self.pending_slot = "axis"
        slot = self.pending_slot
        self.awaiting = slot
        template = self.kb.templates["offtopic_persist"] if self.offtopic_count >= 2 else self.kb.templates["offtopic"]
        return template.format(question=self._question(slot))

    # -- финальная рекомендация --------------------------------------------
    def _final(self, prefix: str = "") -> str:
        safety = [
            rule for rule in self.kb.safety_rules
            if self.kb.condition(rule["when"], self.slots, self.symptoms)
        ]
        safety.sort(key=lambda rule: -int(rule.get("priority", 0)))
        refusals = [rule for rule in safety if rule.get("type") == "refusal"]
        warnings = [rule for rule in safety if rule.get("type") == "warning"]

        matched: list[dict[str, Any]] = []
        for rule in self.kb.diagnosis_rules:
            if not self.kb.condition(rule["when"], self.slots, self.symptoms):
                continue
            unless = rule.get("unless")
            if isinstance(unless, dict) and self.kb.condition(unless, self.slots, self.symptoms):
                continue
            matched.append(rule)

        recommendations: list[dict[str, Any]] = []
        seen_params: set[str] = set()
        for rule in matched:
            param = rule.get("parameter")
            if param and param in seen_params:
                continue
            if param:
                seen_params.add(param)
            recommendations.append(rule)

        intro = "По вашим ответам: " + self._summary() + "."
        self.last_reasons = []

        if refusals:
            reasons = [rule["action"] for rule in refusals]
            for rule in refusals:
                self.last_reasons.append(f"{rule['id']} ({rule.get('source', 'база знаний')}) — {rule['action']}")
            warning_text = ""
            if warnings:
                warning_text = " " + "; ".join(rule["action"] for rule in warnings) + "."
            text = self.kb.templates["refusal"].format(reasons="; ".join(reasons) + ".")
            text += warning_text
            text += " После этого возвращайтесь — продолжим с того же места."
            self.last_recommendation = {"type": "refusal", "reasons": reasons}
            self.route.append("refusal")
        else:
            warning_text = ""
            if warnings:
                warning_text = "Сначала: " + "; ".join(rule["action"] for rule in warnings) + "."
                for rule in warnings:
                    self.last_reasons.append(f"{rule['id']} ({rule.get('source', 'база знаний')}) — {rule['action']}")

            if recommendations:
                actions = [rule["action"] for rule in recommendations]
                for rule in recommendations:
                    self.last_reasons.append(f"{rule['id']} ({rule.get('source', 'база знаний')}) — {rule['action']}")
                action_text = "Рекомендация: " + "; ".join(actions) + "."
            else:
                actions = ["недостаточно данных для точной рекомендации: уточните симптом и ось, затем повторите тест; при противоречивых наблюдениях запустите Autotune"]
                action_text = "Рекомендация: " + actions[0] + "."
                self.last_reasons.append("нет подходящего диагностического правила — осторожная стратегия")

            if any(rule.get("type") == "conflict" for rule in recommendations):
                action_text += " " + self.kb.templates["conflict_note"]

            caveat = ""
            if self.slots.get("confidence") == "low":
                caveat += " " + self.kb.templates["caveat_low_confidence"]
            if any(self.slots.get(key) == "unknown" for key in (
                    "axis", "vibration", "airmode_disabled", "thrust_curve", "rate_tuned", "confidence")):
                caveat += " " + self.kb.templates["caveat_unknown"]

            text = self.kb.templates["recommendation"].format(
                intro=intro,
                actions=action_text,
                caveat=caveat.strip(),
                followup=self.kb.templates["followup"],
            )
            if warning_text:
                text = intro + " " + warning_text + " " + action_text + caveat + " " + self.kb.templates["followup"]
            self.last_recommendation = {"type": "recommendation", "actions": actions}
            self.route.append("recommend")

        self.stage = "done"
        self.awaiting = None
        self.pending_slot = None
        self.confirmed = True
        self.finished = True
        return self._join(prefix, text, self.kb.templates["done"])

    # -- текстовые помощники ------------------------------------------------
    def _say(self, text: str) -> str:
        self.history.append({"role": "bot", "text": text})
        return text

    def _join(self, *parts: str) -> str:
        text = " ".join(part.strip() for part in parts if part and part.strip())
        return re.sub(r"\s+", " ", text).strip()

    def _question(self, slot: str) -> str:
        if slot == "confirm":
            return self.kb.templates["summary"].format(summary=self._summary())
        return self.kb.slots[slot]["question"]

    def _current_question(self) -> str:
        if self.awaiting and self.awaiting in self.kb.slots:
            return self._question(self.awaiting)
        if self.stage == "confirm":
            return self.kb.templates["summary"].format(summary=self._summary())
        if self.stage == "done":
            return "Назовите новое наблюдение или скажите «сброс»."
        return self._question("axis")

    def _symptom_labels(self, symptoms: list[str]) -> str:
        labels = self.kb.meta.get("symptom_labels", {})
        return ", ".join(labels.get(item, item) for item in symptoms)

    def _items(self, keys: list[str]) -> str:
        items: list[str] = []
        for key in keys:
            if key == "axis":
                value = self.slots.get("axis", "unknown")
                items.append("ось — " + self.kb.meta["axis_labels"].get(value, value))
            elif key == "symptom":
                value = self.slots.get("symptom", "unknown")
                if value == "unknown":
                    items.append("симптом — неизвестен")
                else:
                    items.append("симптом — " + self._symptom_labels(self.symptoms or [value]))
            elif key == "symptoms":
                items.append("симптом — " + self._symptom_labels(self.symptoms))
            elif key == "flight_mode":
                items.append("режим — " + self.slots.get("flight_mode", "unknown"))
            elif key == "vibration":
                value = self.slots.get("vibration", "unknown")
                items.append("вибрации — " + self.kb.meta["vibration_labels"].get(value, value))
            elif key == "airmode_disabled":
                value = self.slots.get(key, "unknown")
                items.append("MC_AIRMODE " + {
                    "yes": "отключён", "no": "не отключён", "unknown": "— статус неизвестен",
                }.get(value, value))
            elif key == "thrust_curve":
                value = self.slots.get(key, "unknown")
                items.append("Thrust Curve " + {
                    "yes": "установлен", "no": "не установлен", "unknown": "— статус неизвестен",
                }.get(value, value))
            elif key == "rate_tuned":
                value = self.slots.get(key, "unknown")
                items.append("Rate Controller " + {
                    "yes": "настроен", "no": "не настроен", "unknown": "— статус неизвестен",
                }.get(value, value))
            elif key == "confidence":
                value = self.slots.get(key, "unknown")
                items.append("уверенность — " + self.kb.meta["confidence_labels"].get(value, value))
        return ", ".join(items)

    def _summary(self) -> str:
        keys = [key for key in self.kb.slot_order if key in self.slots]
        if not keys:
            return "данных пока нет"
        return self._items(keys)


# ---------------------------------------------------------------------------
# Сценарии и демонстрация
# ---------------------------------------------------------------------------
def run_scenario(kb: KnowledgeBase, scenario: dict[str, Any], with_start: bool = True) -> dict[str, Any]:
    engine = DialogueEngine(kb)
    transcript: list[dict[str, str]] = []
    if with_start:
        transcript.append({"role": "bot", "text": engine.start()})
    for turn in scenario["turns"]:
        user = turn if isinstance(turn, str) else turn.get("user", "")
        bot = engine.respond(user)
        transcript.append({"role": "user", "text": user})
        transcript.append({"role": "bot", "text": bot})
    return {
        "id": scenario.get("id", "scenario"),
        "title": scenario.get("title", ""),
        "transcript": transcript,
        "slots": dict(engine.slots),
        "symptoms": list(engine.symptoms),
        "route": list(engine.route),
        "final": engine.last_recommendation,
        "last_bot": transcript[-1]["text"] if transcript else "",
        "engine": engine,
    }


def format_transcript(result: dict[str, Any]) -> str:
    lines = [
        "=" * 78,
        result.get("title") or result["id"],
        "=" * 78,
    ]
    for turn in result["transcript"]:
        speaker = "Пользователь" if turn["role"] == "user" else "Консультант"
        lines.append(f"{speaker}: {turn['text']}")
        lines.append("")
    lines.append("Слоты: " + json.dumps(result["slots"], ensure_ascii=False, sort_keys=True))
    lines.append("Маршрут: " + " -> ".join(result["route"]))
    if result.get("final"):
        lines.append("Итог: " + json.dumps(result["final"], ensure_ascii=False))
    return "\n".join(lines)


def check_scenario(kb: KnowledgeBase, scenario: dict[str, Any]) -> list[str]:
    """Возвращает список несоответствий ожиданиям сценария."""
    result = run_scenario(kb, scenario)
    expect = scenario.get("expect", {})
    errors: list[str] = []

    min_turns = expect.get("min_user_turns")
    if min_turns is not None:
        users = sum(1 for turn in result["transcript"] if turn["role"] == "user")
        if users < int(min_turns):
            errors.append(f"мало реплик пользователя: {users} < {min_turns}")

    all_text = " ".join(turn["text"] for turn in result["transcript"] if turn["role"] == "bot")
    for fragment in expect.get("bot_contains", []):
        if fragment.lower() not in all_text.lower():
            errors.append(f"в ответах нет фрагмента: {fragment!r}")
    for fragment in expect.get("final_contains", []):
        if fragment.lower() not in result["last_bot"].lower():
            errors.append(f"в финале нет фрагмента: {fragment!r}")
    for fragment in expect.get("route_contains", []):
        if fragment not in result["route"]:
            errors.append(f"в маршруте нет шага: {fragment!r}")
    for key, value in expect.get("slots", {}).items():
        if result["slots"].get(key) != value:
            errors.append(f"слот {key}: {result['slots'].get(key)!r} != {value!r}")
    if expect.get("refused") is True and (result["final"] or {}).get("type") != "refusal":
        errors.append("ожидался отказ, но получена рекомендация")
    if expect.get("refused") is False and (result["final"] or {}).get("type") == "refusal":
        errors.append("ожидалась рекомендация, но получен отказ")
    return errors


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Диалоговая система настройки PID PX4")
    parser.add_argument("--knowledge", default=str(BASE / "knowledge.json"))
    parser.add_argument("--scenarios", default=str(BASE / "scenarios.json"))
    parser.add_argument("--scenario", help="id одного сценария")
    parser.add_argument("--demo", action="store_true", help="прогнать все сценарии и сохранить стенограмму")
    parser.add_argument("--interactive", action="store_true", help="живой диалог в консоли")
    parser.add_argument("--list", action="store_true", help="показать список сценариев")
    parser.add_argument("--out", help="файл для стенограммы (по умолчанию demo_dialogue.txt)")
    parser.add_argument("--json", action="store_true", help="вывести результат в JSON")
    args = parser.parse_args(argv)

    try:
        kb = KnowledgeBase(load_json(args.knowledge))
        data = load_json(args.scenarios)
        scenarios = data.get("scenarios", [])
        if not isinstance(scenarios, list) or not scenarios:
            raise DialogueError("В scenarios.json нет непустого списка scenarios")

        if args.list:
            for scenario in scenarios:
                print(f"{scenario['id']}: {scenario.get('title', '')}")
            return

        if args.interactive:
            engine = DialogueEngine(kb)
            print(engine.start())
            while True:
                try:
                    user = input("> ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                if user.lower() in ("выход", "exit", "quit", "q"):
                    print(engine.respond("пока"))
                    break
                print(engine.respond(user))
            return

        selected = scenarios
        if args.scenario:
            selected = [item for item in scenarios if item["id"] == args.scenario]
            if not selected:
                raise DialogueError(f"Сценарий {args.scenario!r} не найден")

        results = []
        failed = False
        for scenario in selected:
            result = run_scenario(kb, scenario)
            results.append(result)
            errors = check_scenario(kb, scenario)
            if errors:
                failed = True
            if args.json:
                continue
            print(format_transcript(result))
            if errors:
                print("ПРОВЕРКА: ОШИБКИ")
                for error in errors:
                    print("  - " + error)
            else:
                print("ПРОВЕРКА: OK")
            print()

        if args.json:
            print(json.dumps([
                {
                    "id": item["id"],
                    "transcript": item["transcript"],
                    "slots": item["slots"],
                    "route": item["route"],
                    "final": item["final"],
                }
                for item in results
            ], ensure_ascii=False, indent=2))
            return

        if args.demo or args.out:
            out = Path(args.out or BASE / "demo_dialogue.txt")
            out.write_text("\n\n".join(format_transcript(item) for item in results) + "\n", encoding="utf-8")
            print(f"Стенограмма сохранена: {out}")

        if failed:
            raise SystemExit(1)
    except DialogueError as exc:
        raise SystemExit(f"Ошибка диалоговой системы: {exc}") from exc


if __name__ == "__main__":
    main()
