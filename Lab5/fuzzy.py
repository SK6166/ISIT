"""Нечёткая система Мамдани для подбора MC_ROLLRATE_P в PX4.

Два входа (slow_response, hf_oscillation), один выход (p_adjust).
Функции принадлежности входов заданы усреднёнными ответами 5 модельных экспертов
и кусочно-линейно интерполируются по сетке 0, 10, ..., 100.
Выходные термы — аналитические (decreasing / trapezoid / increasing).

Расчёт: min-активация, min-импликация, max-агрегирование, центр тяжести
на равномерной сетке с шагом 0.001 (трапецеидальное интегрирование).
Для расчёта используется только стандартная библиотека Python.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
from pathlib import Path
from typing import Any

EPS = 1e-9
BASE = Path(__file__).parent


class ModelError(ValueError):
    """Понятная ошибка модели, входных данных или расчёта."""


# ---------------------------------------------------------------------------
# Загрузка и проверки
# ---------------------------------------------------------------------------
def load_json(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise ModelError(f"Файл не найден: {path}")
    with path.open("r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError as exc:
            raise ModelError(f"Неверный JSON в {path}: {exc}") from exc


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ModelError(f"{name}: ожидалось число, получено {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ModelError(f"{name}: значение должно быть конечным, получено {value!r}")
    return value


def _in_unit(value: Any, name: str) -> float:
    value = _number(value, name)
    if not 0.0 <= value <= 1.0:
        raise ModelError(f"{name}: степень принадлежности {value} вне [0, 1]")
    return value


def interpolate(knots: list[list[float]], x: float) -> float:
    """Кусочно-линейная интерполяция по упорядоченным узлам (x, μ)."""
    if x <= knots[0][0]:
        return knots[0][1]
    if x >= knots[-1][0]:
        return knots[-1][1]
    for (x0, m0), (x1, m1) in zip(knots, knots[1:]):
        if x <= x1:
            return m0 + (m1 - m0) * (x - x0) / (x1 - x0)
    return knots[-1][1]  # недостижимо при корректной проверке диапазона


def output_membership(term: dict[str, Any], z: float) -> float:
    """Аналитическая функция принадлежности выходного терма."""
    kind = term["kind"]
    p = term["params"]
    if kind == "decreasing":
        a, b = p
        if z <= a:
            return 1.0
        if z >= b:
            return 0.0
        return (b - z) / (b - a)
    if kind == "increasing":
        a, b = p
        if z <= a:
            return 0.0
        if z >= b:
            return 1.0
        return (z - a) / (b - a)
    if kind == "triangle":
        a, b, c = p
        if z <= a or z >= c:
            return 0.0
        if z <= b:
            return (z - a) / (b - a)
        return (c - z) / (c - b)
    if kind == "trapezoid":
        a, b, c, d = p
        if z <= a or z >= d:
            return 0.0
        if z < b:
            return (z - a) / (b - a)
        if z <= c:
            return 1.0
        return (d - z) / (d - c)
    raise ModelError(f"Неизвестный тип функции принадлежности: {kind!r}")


class FuzzyModel:
    """Проверенная модель: переменные, функции принадлежности и правила."""

    def __init__(self, raw: dict[str, Any]):
        if not isinstance(raw, dict):
            raise ModelError("Модель должна быть JSON-объектом")
        inputs = raw.get("inputs")
        output = raw.get("output")
        rules = raw.get("rules")
        if not isinstance(inputs, dict) or not inputs:
            raise ModelError("Модель должна содержать непустую секцию inputs")
        if not isinstance(output, dict) or not isinstance(output.get("terms"), dict):
            raise ModelError("Модель должна содержать output с секцией terms")
        if not isinstance(rules, list) or not rules:
            raise ModelError("Модель должна содержать непустой список rules")

        self.meta: dict[str, Any] = raw.get("meta", {})
        self.inputs = inputs
        self.input_order = list(inputs)
        if len(self.input_order) != 2:
            raise ModelError(f"Ожидалось 2 входные переменные, получено {len(self.input_order)}")
        self.output = output
        self.output_name = output.get("name", "p_adjust")
        self.output_terms = output["terms"]
        if not self.output_terms:
            raise ModelError("Выходная переменная должна иметь хотя бы один терм")

        # --- входные переменные ---
        self.input_terms: dict[str, list[str]] = {}
        for name, var in self.inputs.items():
            bounds = var.get("range")
            if not isinstance(bounds, list) or len(bounds) != 2:
                raise ModelError(f"{name}: range должен быть [min, max]")
            lo, hi = _number(bounds[0], f"{name}.range[0]"), _number(bounds[1], f"{name}.range[1]")
            if lo >= hi:
                raise ModelError(f"{name}: range должен иметь min < max")
            var["range"] = [lo, hi]
            terms = var.get("terms")
            if not isinstance(terms, dict) or not terms:
                raise ModelError(f"{name}: отсутствуют термы")
            self.input_terms[name] = list(terms)
            for term_name, term in terms.items():
                if term.get("kind") != "interpolated":
                    raise ModelError(f"{name}/{term_name}: ожидался kind='interpolated'")
                knots_raw = term.get("knots")
                if not isinstance(knots_raw, list) or len(knots_raw) < 2:
                    raise ModelError(f"{name}/{term_name}: нужно минимум два узла интерполяции")
                knots: list[list[float]] = []
                for point in knots_raw:
                    if not isinstance(point, list) or len(point) != 2:
                        raise ModelError(f"{name}/{term_name}: узел должен быть [x, μ]")
                    knots.append([
                        _number(point[0], f"{name}/{term_name}.x"),
                        _in_unit(point[1], f"{name}/{term_name}.μ"),
                    ])
                for (x0, _), (x1, _) in zip(knots, knots[1:]):
                    if x1 <= x0:
                        raise ModelError(f"{name}/{term_name}: узлы интерполяции не возрастают")
                if abs(knots[0][0] - lo) > EPS or abs(knots[-1][0] - hi) > EPS:
                    raise ModelError(f"{name}/{term_name}: узлы должны покрывать весь range")
                term["knots"] = knots

            # Проверка отсутствия участков без активных термов.
            for x, _ in terms[self.input_terms[name][0]]["knots"]:
                if max(interpolate(terms[t]["knots"], x) for t in terms) <= EPS:
                    raise ModelError(f"{name}: в точке {x:g} нет активных термов")

        # --- выходная переменная ---
        out_bounds = output.get("range")
        if not isinstance(out_bounds, list) or len(out_bounds) != 2:
            raise ModelError("output: range должен быть [min, max]")
        self.out_lo = _number(out_bounds[0], "output.range[0]")
        self.out_hi = _number(out_bounds[1], "output.range[1]")
        if self.out_lo >= self.out_hi:
            raise ModelError("output: range должен иметь min < max")
        output["range"] = [self.out_lo, self.out_hi]

        for term_name, term in self.output_terms.items():
            kind = term.get("kind")
            p = term.get("params")
            if not isinstance(p, list) or not p:
                raise ModelError(f"output/{term_name}: отсутствуют params")
            p = [_number(v, f"output/{term_name}.params") for v in p]
            expected_len = {"decreasing": 2, "increasing": 2, "triangle": 3, "trapezoid": 4}.get(kind)
            if expected_len is None:
                raise ModelError(f"output/{term_name}: неизвестный kind {kind!r}")
            if len(p) != expected_len:
                raise ModelError(f"output/{term_name}: kind={kind} ожидает {expected_len} параметра")
            if any(not self.out_lo <= v <= self.out_hi for v in p):
                raise ModelError(f"output/{term_name}: параметры вне диапазона выхода")
            if any(b <= a for a, b in zip(p, p[1:])):
                raise ModelError(f"output/{term_name}: параметры должны строго возрастать")
            term["params"] = p
            # Проверка непрерывности покрытия output-шкалы.
            if kind == "decreasing" and abs(p[0] - self.out_lo) > EPS:
                raise ModelError(f"output/{term_name}: decreasing должен начинаться на левой границе")
            if kind == "increasing" and abs(p[1] - self.out_hi) > EPS:
                raise ModelError(f"output/{term_name}: increasing должен заканчиваться на правой границе")

        # --- сетка дефаззификации ---
        step = _number(self.meta.get("defuzz_step", 0.001), "meta.defuzz_step")
        if step <= 0 or step > 0.01:
            raise ModelError("meta.defuzz_step должен лежать в (0; 0.01]")
        count = int(round((self.out_hi - self.out_lo) / step))
        if count < 2 or abs(self.out_lo + count * step - self.out_hi) > 1e-8:
            raise ModelError("meta.defuzz_step не делит диапазон выхода на целое число шагов")
        self.z_grid = [self.out_lo + i * step for i in range(count + 1)]

        # --- правила ---
        self.rules: list[dict[str, Any]] = []
        seen: set[tuple[str, ...]] = set()
        for rule in rules:
            rid = rule.get("id", f"R{len(self.rules) + 1}")
            cond = rule.get("if")
            if not isinstance(cond, dict) or set(cond) != set(self.input_order):
                raise ModelError(f"Правило {rid}: условие должно содержать ровно {self.input_order}")
            then = rule.get("then")
            if then not in self.output_terms:
                raise ModelError(f"Правило {rid}: неизвестный выходной терм {then!r}")
            op = rule.get("op", "and")
            if op not in ("and", "or"):
                raise ModelError(f"Правило {rid}: неизвестная операция {op!r}")
            for name in self.input_order:
                if cond[name] not in self.input_terms[name]:
                    raise ModelError(f"Правило {rid}: неизвестный терм {cond[name]!r} у {name}")
            key = tuple(cond[name] for name in self.input_order)
            if key in seen:
                raise ModelError(f"Правило {rid}: дублируется сочетание {key}")
            seen.add(key)
            self.rules.append({
                "id": rid,
                "conditions": [(name, cond[name]) for name in self.input_order],
                "then": then,
                "op": op,
                "source": rule.get("source", ""),
            })

        expected = set(itertools.product(*(self.input_terms[n] for n in self.input_order)))
        missing = sorted(expected - seen)
        if missing:
            raise ModelError(f"База правил не покрывает сочетания: {missing}")

    # -----------------------------------------------------------------------
    # Вывод
    # -----------------------------------------------------------------------
    def fuzzify(self, name: str, x: Any) -> dict[str, float]:
        if name not in self.inputs:
            raise ModelError(f"Неизвестная входная переменная: {name!r}")
        x = _number(x, f"{name}")
        lo, hi = self.inputs[name]["range"]
        if not lo <= x <= hi:
            raise ModelError(f"{name}: значение {x} вне диапазона [{lo:g}, {hi:g}]; введите корректный ввод")
        return {
            term: min(1.0, max(0.0, interpolate(defn["knots"], x)))
            for term, defn in self.inputs[name]["terms"].items()
        }

    def infer(self, inputs: dict[str, Any], include_curve: bool = False) -> dict[str, Any]:
        unknown = sorted(set(inputs) - set(self.input_order))
        if unknown:
            raise ModelError(f"Неизвестные входные переменные: {', '.join(unknown)}")
        missing = [name for name in self.input_order if name not in inputs]
        if missing:
            raise ModelError(f"Не заданы входные переменные: {', '.join(missing)}")

        mfs = {name: self.fuzzify(name, inputs[name]) for name in self.input_order}

        activations: list[dict[str, Any]] = []
        for rule in self.rules:
            values = [mfs[name][term] for name, term in rule["conditions"]]
            alpha = min(values) if rule["op"] == "and" else max(values)
            activations.append({
                "id": rule["id"],
                "conditions": rule["conditions"],
                "then": rule["then"],
                "op": rule["op"],
                "alpha": alpha,
                "source": rule["source"],
            })
        activations.sort(key=lambda item: (-item["alpha"], item["id"]))

        aggregated: list[float] = []
        for z in self.z_grid:
            best = 0.0
            for item in activations:
                if item["alpha"] <= EPS:
                    continue
                clipped = min(item["alpha"], output_membership(self.output_terms[item["then"]], z))
                if clipped > best:
                    best = clipped
            aggregated.append(best)

        zstar, area, moment = _defuzzify(aggregated, self.z_grid)
        term_mu = {
            term: min(1.0, max(0.0, output_membership(defn, zstar)))
            for term, defn in self.output_terms.items()
        }
        best_mu = max(term_mu.values())
        winners = [term for term, mu in term_mu.items() if abs(mu - best_mu) <= EPS]
        ambiguous = len(winners) > 1
        actions = self.meta.get("actions", {})
        if ambiguous:
            interpretation = "неоднозначно: " + ", ".join(
                f"{term} ({self.output_terms[term].get('label', term)})" for term in winners
            )
        else:
            winner = winners[0]
            interpretation = actions.get(winner, self.output_terms[winner].get("label", winner))

        return {
            "inputs": {name: float(inputs[name]) for name in self.input_order},
            "memberships": mfs,
            "activations": activations,
            "z": zstar,
            "area": area,
            "moment": moment,
            "output_memberships": term_mu,
            "winners": winners,
            "ambiguous": ambiguous,
            "interpretation": interpretation,
            "aggregated": aggregated if include_curve else None,
        }


def _defuzzify(aggregated: list[float], grid: list[float]) -> tuple[float, float, float]:
    """Центр тяжести, трапецеидальное интегрирование по заданной сетке."""
    if len(aggregated) != len(grid) or len(grid) < 2:
        raise ModelError("Несовпадение сетки и агрегированного множества")
    area = 0.0
    moment = 0.0
    for i in range(len(grid) - 1):
        h = grid[i + 1] - grid[i]
        area += (aggregated[i] + aggregated[i + 1]) * h / 2.0
        moment += (grid[i] * aggregated[i] + grid[i + 1] * aggregated[i + 1]) * h / 2.0
    if area <= EPS:
        raise ModelError("нет активных правил: площадь агрегированного множества равна нулю")
    return moment / area, area, moment


def explain_result(model: FuzzyModel, result: dict[str, Any]) -> str:
    """Развёрнутое объяснение: от μ входов до словесной рекомендации."""
    lines: list[str] = []
    lines.append("Входные значения и степени принадлежности:")
    for name in model.input_order:
        mfs = result["memberships"][name]
        rendered = ", ".join(f"{t}={mfs[t]:.3f}" for t in mfs)
        lines.append(f"  {name} = {result['inputs'][name]:g} → {rendered}")

    lines.append("\nАктивация правил (α = min по условиям, ИЛИ — max):")
    for item in result["activations"]:
        cond = " И ".join(f"{name}={term}" for name, term in item["conditions"])
        mark = " *" if item["alpha"] > EPS else ""
        lines.append(f"  {item['id']}: ЕСЛИ {cond} ТО {item['then']} → α={item['alpha']:.3f}{mark}")

    lines.append("\nИмпликация, агрегирование и дефаззификация:")
    lines.append(f"  μ_r(z) = min(α_r, μC(z)); μout(z) = max_r μ_r(z)")
    lines.append(f"  площадь = {result['area']:.6f}, момент = {result['moment']:.6f}")
    lines.append(f"  z* = момент / площадь = {result['z']:.4f}")

    lines.append("\nПринадлежность центра тяжести выходным термам:")
    for term, mu in result["output_memberships"].items():
        label = model.output_terms[term].get("label", term)
        mark = " <- максимум" if term in result["winners"] else ""
        lines.append(f"  μ{term}(z*) = {mu:.4f}  ({label}){mark}")

    lines.append(f"\nИнтерпретация: {result['interpretation']}")
    if result["ambiguous"]:
        lines.append("  Внимание: несколько термов имеют одинаковую степень принадлежности — результат неоднозначен.")
    lines.append("  Напоминание: α правил и μC(z*) — разные величины: первое описывает силу")
    lines.append("  срабатывания правила, второе — степень принадлежности полученного числа z*.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Проверки задания
# ---------------------------------------------------------------------------
def control_test() -> None:
    """Воспроизводит учебный пример задания: x=80, y=75 → z* ≈ 0.5704."""
    grid = list(range(0, 101, 10))

    def l(u: float) -> float:
        return max(0.0, 1.0 - 2.0 * u)

    def m(u: float) -> float:
        return max(0.0, 1.0 - 2.0 * abs(u - 0.5))

    def h(u: float) -> float:
        return max(0.0, 2.0 * u - 1.0)

    template = {
        name: {
            "range": [0, 100],
            "terms": {
                term: {
                    "kind": "interpolated",
                    "knots": [[x, fn(x / 100.0)] for x in grid],
                }
                for term, fn in (("L", l), ("M", m), ("H", h))
            },
        }
        for name in ("level", "complexity")
    }
    # Матрица из задания: строки — уровень, столбцы — сложность.
    table = [
        ["H", "M", "L"],
        ["H", "H", "M"],
        ["H", "H", "H"],
    ]
    rules = []
    for i, row in enumerate(table):
        for j, then in enumerate(row):
            rules.append({
                "id": f"D{i + 1}{j + 1}",
                "if": {"level": "LMH"[i], "complexity": "LMH"[j]},
                "then": then,
                "op": "and",
                "source": "учебный пример задания",
            })

    demo = {
        "meta": {"defuzz_step": 0.001, "actions": {"L": "низкое", "M": "среднее", "H": "высокое"}},
        "inputs": template,
        "output": {
            "name": "fit",
            "range": [0, 1],
            "terms": {
                "L": {"kind": "decreasing", "params": [0.0, 0.5]},
                "M": {"kind": "triangle", "params": [0.0, 0.5, 1.0]},
                "H": {"kind": "increasing", "params": [0.5, 1.0]},
            },
        },
        "rules": rules,
    }
    result = FuzzyModel(demo).infer({"level": 80, "complexity": 75})
    if abs(result["z"] - 0.5704) > 5e-4:
        raise ModelError(f"Контрольный пример задания не совпал: z*={result['z']:.6f}")
    if result["winners"] != ["M"]:
        raise ModelError(f"Контрольный пример: ожидался терм M, получено {result['winners']}")
    print(f"Контрольный расчёт задания пройден: z* = {result['z']:.4f} (M)")


def zero_area_test() -> None:
    """Проверка защиты от деления на ноль при пустом выходном множестве."""
    grid = [0.0, 0.25, 0.5, 0.75, 1.0]
    try:
        _defuzzify([0.0] * len(grid), grid)
    except ModelError as exc:
        print(f"Проверка «нет активных правил» пройдена: {exc}")
        return
    raise ModelError("Проверка «нет активных правил» не сработала")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _print_result(model: FuzzyModel, result: dict[str, Any], expected: dict[str, Any] | None = None) -> None:
    print(explain_result(model, result))
    if expected:
        z_exp = expected.get("z")
        ok = (
            result["winners"] == [expected.get("term")]
            and z_exp is not None
            and abs(result["z"] - float(z_exp)) <= 0.002
        )
        print(f"\nОжидалось: {expected.get('term')}, z* ≈ {z_exp}")
        print(f"Получено:  {result['winners'][0]}, z* = {result['z']:.4f}  "
              f"{'СОВПАЛО' if ok else 'РАСХОЖДЕНИЕ'}")
        if expected.get("comment"):
            print(f"Комментарий: {expected['comment']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Нечёткая система Мамдани подбора MC_ROLLRATE_P PX4")
    parser.add_argument("--model", default=str(BASE / "fuzzy_model.json"))
    parser.add_argument("--scenarios", default=str(BASE / "scenarios.json"))
    parser.add_argument("--scenario", help="id одного сценария из scenarios.json")
    parser.add_argument("--values", nargs=2, type=float, metavar=("X", "Y"),
                        help="произвольные значения двух входов")
    parser.add_argument("--control-test", action="store_true", help="учебный пример: 0.5704")
    parser.add_argument("--no-rules-test", action="store_true", help="проверка нулевой площади")
    args = parser.parse_args()

    try:
        if args.control_test:
            control_test()
            return
        if args.no_rules_test:
            zero_area_test()
            return

        model = FuzzyModel(load_json(args.model))
        print(f"Загружено: входов {len(model.input_order)} ({', '.join(model.input_order)}), "
              f"выход {model.output_name}, термов выхода {len(model.output_terms)}, "
              f"правил {len(model.rules)}; сетка z: {len(model.z_grid)} точек, шаг {model.meta.get('defuzz_step', 0.001)}")

        if args.values:
            values = dict(zip(model.input_order, args.values))
            _print_result(model, model.infer(values))
            return

        data = load_json(args.scenarios)
        scenarios = data["scenarios"]
        if args.scenario:
            scenarios = [s for s in scenarios if s["id"] == args.scenario]
            if not scenarios:
                raise ModelError(f"Сценарий {args.scenario!r} не найден")
        for scenario in scenarios:
            print("\n" + "=" * 72)
            print(scenario.get("title", scenario["id"]))
            print("=" * 72)
            result = model.infer(scenario["inputs"])
            _print_result(model, result, scenario.get("expected"))
    except ModelError as exc:
        raise SystemExit(f"Ошибка модели: {exc}") from exc


if __name__ == "__main__":
    main()
