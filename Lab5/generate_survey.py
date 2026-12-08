"""Моделирование опроса пяти экспертов для нечёткой системы Lab5.

Каждый эксперт отвечает 1, если modeled-степень выраженности терма в точке сетки
не ниже его личного порога уверенности. Ответы 0/1 сохраняются в survey.json.
Данные является модельными, а не реальным опросом.
"""

from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).parent
GRID = list(range(0, 101, 10))
THRESHOLDS = [0.40, 0.45, 0.50, 0.55, 0.60]


def triangle(u: float, a: float, b: float, c: float) -> float:
    if u <= a or u >= c:
        return 0.0
    if u <= b:
        return (u - a) / (b - a)
    return (c - u) / (c - b)


def trapezoid(u: float, a: float, b: float, c: float, d: float) -> float:
    if u <= a or u >= d:
        return 0.0
    if u < b:
        return (u - a) / (b - a)
    if u <= c:
        return 1.0
    return (d - u) / (d - c)


def ideal_membership(term: str, u: float) -> float:
    """Общая смысловая модель, которую уточняют пороги экспертов."""
    if term == "L":
        return max(0.0, 1.0 - u / 0.6)
    if term == "M":
        return trapezoid(u, 0.2, 0.4, 0.6, 0.8)
    if term == "H":
        return max(0.0, (u - 0.4) / 0.6)
    raise ValueError(term)


def main() -> None:
    variables = {}
    for var in ("slow_response", "hf_oscillation"):
        terms = {}
        for term in ("L", "M", "H"):
            rows = []
            for threshold in THRESHOLDS:
                rows.append([
                    1 if ideal_membership(term, x / 100.0) >= threshold - 1e-12 else 0
                    for x in GRID
                ])
            terms[term] = rows
        variables[var] = terms

    data = {
        "method": "Модельный опрос: 5 экспертов, пороги уверенности 0.40/0.45/0.50/0.55/0.60; "
                  "ответ 1, если modeled-степень терма >= порога",
        "experts": len(THRESHOLDS),
        "thresholds": THRESHOLDS,
        "grid": GRID,
        "variables": variables,
    }
    target = BASE / "survey.json"
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Опрос сохранён: {target}")


if __name__ == "__main__":
    main()
