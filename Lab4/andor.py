"""Расчёт И/ИЛИ-графа поддержки решений для подбора PID-параметров PX4.

Модель: q = k * q(u); OR: 1 - PRODUCT(1 - k_i * q(u_i));
AND: k_AND * MIN(q(u_i)). q и k лежат в [0, 1].

Структура графа хранится отдельно от сценариев (graph.json / scenarios.json).
Стандартная библиотека Python, внешние зависимости не нужны.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

EPS = 1e-9
BASE = Path(__file__).parent


class ModelError(ValueError):
    """Понятная ошибка структуры графа или входных данных."""


# ---------------------------------------------------------------------------
# Загрузка и проверка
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
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ModelError(f"{name}: значение {value} вне диапазона [0, 1]")
    return value


class Graph:
    """Проверенная модель графа, готовая к расчёту."""

    def __init__(self, raw: dict[str, Any]):
        nodes = raw.get("nodes")
        links = raw.get("links")
        groups = raw.get("and_groups")
        if not isinstance(nodes, list) or not isinstance(links, list) or not isinstance(groups, list):
            raise ModelError("Граф должен содержать списки nodes, links и and_groups")

        self.nodes: dict[str, dict[str, Any]] = {}
        for node in nodes:
            nid = node.get("id")
            if not isinstance(nid, str) or not nid:
                raise ModelError(f"Узел без корректного id: {node!r}")
            if nid in self.nodes:
                raise ModelError(f"Повторяющийся id узла: {nid}")
            if node.get("kind") not in ("input", "intermediate", "output"):
                raise ModelError(f"Узел {nid}: неизвестный kind {node.get('kind')!r}")
            self.nodes[nid] = node

        self.inputs = [n["id"] for n in nodes if n["kind"] == "input"]
        self.outputs = [n["id"] for n in nodes if n["kind"] == "output"]

        # Входящие связи: "one" / "or" (у AND-групп дуги задаются участниками).
        self.edges: dict[str, list[dict[str, Any]]] = {nid: [] for nid in self.nodes}
        self.groups: dict[str, dict[str, Any]] = {}

        for link in links:
            src, dst, op = link.get("from"), link.get("to"), link.get("op")
            if src not in self.nodes or dst not in self.nodes:
                raise ModelError(f"Связь {link!r} ссылается на несуществующий узел")
            if op not in ("one", "or"):
                raise ModelError(f"Связь {src} -> {dst}: неизвестная операция {op!r}. "
                                 f"Для И используйте секцию and_groups")
            if self.nodes[dst]["kind"] == "input":
                raise ModelError(f"Связь входит во входной узел {dst}")
            k = _number(link.get("k"), f"k ({src} -> {dst})")
            self.edges[dst].append({"from": src, "op": op, "k": k, "source": link.get("source", "")})

        for group in groups:
            gid, dst = group.get("id"), group.get("to")
            if not isinstance(gid, str) or not gid:
                raise ModelError(f"И-группа без корректного id: {group!r}")
            if gid in self.groups:
                raise ModelError(f"Повторяющийся id И-группы: {gid}")
            if dst not in self.nodes:
                raise ModelError(f"И-группа {gid}: неизвестный приёмник {dst!r}")
            if self.nodes[dst]["kind"] == "input":
                raise ModelError(f"И-группа {gid} входит во входной узел {dst}")
            members = group.get("members")
            if not isinstance(members, list) or len(members) < 2:
                raise ModelError(f"И-группа {gid}: нужно минимум два условия")
            for member in members:
                if member not in self.nodes:
                    raise ModelError(f"И-группа {gid}: неизвестный участник {member!r}")
            if dst in self.groups:
                raise ModelError(f"Узел {dst}: несколько И-групп")
            self.groups[dst] = {
                "id": gid,
                "k_and": _number(group.get("k_and"), f"k_AND ({gid})"),
                "members": list(members),
                "source": group.get("source", ""),
                "note": group.get("note", ""),
            }

        # Каждый не-входной узел должен иметь ровно один тип операции.
        for nid, node in self.nodes.items():
            if node["kind"] == "input":
                if self.edges[nid] or nid in self.groups:
                    raise ModelError(f"Входной узел {nid} не может иметь входящих дуг")
                continue
            op = node.get("op")
            if op not in ("one", "or", "and"):
                raise ModelError(f"Узел {nid}: неизвестная операция {op!r}")
            edge_ops = {e["op"] for e in self.edges[nid]}
            if op == "one":
                if len(self.edges[nid]) != 1 or nid in self.groups:
                    raise ModelError(f"Узел {nid} ('one'): ожидается ровно одна связь")
            elif op == "or":
                if not edge_ops or edge_ops != {"or"} or nid in self.groups:
                    raise ModelError(f"Узел {nid} ('or'): ожидаются только связи 'or'")
            else:
                if self.edges[nid] or nid not in self.groups:
                    raise ModelError(f"Узел {nid} ('and'): ожидается одна И-группа без дуг 'one'/'or'")

        # Выходной узел не может быть источником дуг.
        for dst_edges in self.edges.values():
            for edge in dst_edges:
                if self.nodes[edge["from"]]["kind"] == "output":
                    raise ModelError(f"Выходной узел {edge['from']} не может быть источником")
        for group in self.groups.values():
            for member in group["members"]:
                if self.nodes[member]["kind"] == "output":
                    raise ModelError(f"Выходной узел {member} не может быть участником И-группы")

        self.order = self._topological_order()

    def _predecessors(self, nid: str) -> list[str]:
        preds = [e["from"] for e in self.edges[nid]]
        if nid in self.groups:
            preds.extend(self.groups[nid]["members"])
        return preds

    def _topological_order(self) -> list[str]:
        indegree = {nid: len(set(self._predecessors(nid))) for nid in self.nodes}
        succ: dict[str, list[str]] = {nid: [] for nid in self.nodes}
        for nid in self.nodes:
            for pred in set(self._predecessors(nid)):
                succ[pred].append(nid)

        queue = [nid for nid, deg in indegree.items() if deg == 0]
        order: list[str] = []
        while queue:
            nid = queue.pop(0)
            order.append(nid)
            for nxt in succ[nid]:
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    queue.append(nxt)

        if len(order) != len(self.nodes):
            cyclic = [nid for nid, deg in indegree.items() if deg > 0]
            raise ModelError(f"Обнаружен цикл в графе: {', '.join(sorted(cyclic))}")
        return order


# ---------------------------------------------------------------------------
# Расчёт
# ---------------------------------------------------------------------------

def evaluate(graph: Graph, inputs: dict[str, Any]) -> tuple[dict[str, float], dict[str, Any]]:
    """Возвращает (значения всех узлов, трассировку расчёта)."""
    unknown = sorted(set(inputs) - set(graph.inputs))
    if unknown:
        raise ModelError(f"Неизвестные входные узлы: {', '.join(unknown)}")
    missing = [nid for nid in graph.inputs if nid not in inputs]
    if missing:
        # Неизвестный вход НЕ подменяется нулём — это явно указано в задании.
        raise ModelError("Не заданы входные оценки (нужно запросить или задать допущение): "
                         + ", ".join(missing))

    values: dict[str, float] = {}
    trace: dict[str, Any] = {}

    for nid in graph.order:
        node = graph.nodes[nid]
        if node["kind"] == "input":
            values[nid] = _number(inputs[nid], f"q({nid})")
            trace[nid] = {"op": "input", "value": values[nid]}
            continue

        op = node["op"]
        if op in ("one", "or"):
            terms = []
            contributions = []
            for edge in graph.edges[nid]:
                src = edge["from"]
                contribution = edge["k"] * values[src]
                terms.append({"from": src, "k": edge["k"], "q_src": values[src],
                              "contribution": contribution, "source": edge["source"]})
                contributions.append(contribution)
            if op == "one":
                value = contributions[0]
            else:
                value = 1.0
                for c in contributions:
                    value *= (1.0 - c)
                value = 1.0 - value
            trace[nid] = {"op": op, "terms": terms, "value": value,
                          "source": node.get("source", "")}
        else:
            group = graph.groups[nid]
            members = [
                {"from": m, "k": 1.0, "q_src": values[m], "contribution": values[m]}
                for m in group["members"]
            ]
            minimum = min(item["q_src"] for item in members)
            value = group["k_and"] * minimum
            trace[nid] = {"op": "and", "group": group["id"], "k_and": group["k_and"],
                          "members": members, "min": minimum, "value": value,
                          "source": group["source"], "note": group["note"]}

        values[nid] = min(1.0, max(0.0, value))

    return values, trace


def rank_outputs(graph: Graph, values: dict[str, float]) -> list[tuple[int, str, float]]:
    """Ранжирование выходов; равные значения получают одинаковый ранг."""
    ordered = sorted(graph.outputs, key=lambda nid: -values[nid])
    result: list[tuple[int, str, float]] = []
    prev_value: float | None = None
    rank = 0
    for index, nid in enumerate(ordered, 1):
        value = values[nid]
        if prev_value is None or abs(value - prev_value) > EPS:
            rank = index
        result.append((rank, nid, value))
        prev_value = value
    return result


def leaders(graph: Graph, values: dict[str, float]) -> list[str]:
    max_value = max(values[nid] for nid in graph.outputs)
    return [nid for nid in graph.outputs if abs(values[nid] - max_value) <= EPS]


def explain(graph: Graph, values: dict[str, float], trace: dict[str, Any], nid: str) -> str:
    """Краткая трассировка: от входов к выбранному решению."""
    lines = [f"Выход {nid}: {graph.nodes[nid]['label']} — q = {values[nid]:.3f}"]

    def walk(current: str, depth: int, seen: set[str]) -> None:
        if current in seen or depth > 6:
            return
        seen.add(current)
        info = trace[current]
        prefix = "  " * depth
        if info["op"] == "input":
            lines.append(f"{prefix}• вход {current}: q = {values[current]:.2f}")
            return
        if info["op"] == "and":
            lines.append(f"{prefix}И {info['group']}: k_AND = {info['k_and']}, "
                         f"min = {info['min']:.3f} → {info['value']:.3f}")
        elif info["op"] == "or":
            lines.append(f"{prefix}ИЛИ: " + ", ".join(
                f"{t['from']} ({t['k']}×{t['q_src']:.2f}={t['contribution']:.3f})"
                for t in info["terms"]) + f" → {info['value']:.3f}")
        else:
            t = info["terms"][0]
            lines.append(f"{prefix}связь {t['from']} → {current}: "
                         f"{t['k']}×{t['q_src']:.2f} = {info['value']:.3f}")
        for item in info.get("terms", info.get("members", [])):
            walk(item["from"], depth + 1, seen)
        seen.remove(current)

    walk(nid, 1, set())
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Контрольный расчёт из задания
# ---------------------------------------------------------------------------

def control_test() -> None:
    """Воспроизводит контрольные числа: 0.72, 0.804, 0.45."""
    one = Graph({
        "nodes": [
            {"id": "e1", "kind": "input"},
            {"id": "a", "kind": "intermediate", "op": "one"},
        ],
        "links": [{"from": "e1", "to": "a", "op": "one", "k": 0.9}],
        "and_groups": [],
    })
    v, _ = evaluate(one, {"e1": 0.8})
    assert abs(v["a"] - 0.72) < EPS, v

    or_graph = Graph({
        "nodes": [
            {"id": "e1", "kind": "input"},
            {"id": "e2", "kind": "input"},
            {"id": "b", "kind": "intermediate", "op": "or"},
        ],
        "links": [
            {"from": "e1", "to": "b", "op": "or", "k": 0.9},
            {"from": "e2", "to": "b", "op": "or", "k": 0.6},
        ],
        "and_groups": [],
    })
    v, _ = evaluate(or_graph, {"e1": 0.8, "e2": 0.5})
    assert abs(v["b"] - 0.804) < EPS, v

    and_graph = Graph({
        "nodes": [
            {"id": "e1", "kind": "input"},
            {"id": "e2", "kind": "input"},
            {"id": "c", "kind": "intermediate", "op": "and"},
        ],
        "links": [],
        "and_groups": [{"id": "G", "to": "c", "k_and": 0.9, "members": ["e1", "e2"]}],
    })
    v, _ = evaluate(and_graph, {"e1": 0.8, "e2": 0.5})
    assert abs(v["c"] - 0.45) < EPS, v
    print("Контрольный расчёт задания пройден: 0.72 / 0.804 / 0.45")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _print_scenario(graph: Graph, scenario: dict[str, Any]) -> None:
    values, trace = evaluate(graph, scenario["inputs"])
    ranked = rank_outputs(graph, values)
    found = leaders(graph, values)
    expected = scenario.get("expected", [])

    print("\n" + "=" * 72)
    print(scenario.get("title", scenario["id"]))
    print("=" * 72)
    print("Входные оценки (q):")
    for nid in graph.inputs:
        print(f"  {nid}: {values[nid]:.2f}")
    print("\nВсе выходы (q), по убыванию:")
    for rank, nid, value in ranked:
        mark = " <- лидер" if nid in found else ""
        print(f"  {rank:>2}. {nid}  {value:.3f}  {graph.nodes[nid]['label']}{mark}")
    print(f"\nОжидалось: {', '.join(expected) or '—'}")
    print(f"Получено:  {', '.join(found)}  "
          f"{'СОВПАЛО' if sorted(expected) == sorted(found) else 'РАСХОЖДЕНИЕ'}")
    for nid in found:
        print("\n" + explain(graph, values, trace, nid))


def _interactive(graph: Graph) -> None:
    print("Введите оценки q от 0 до 1 для каждого входа.")
    print("'?' — показать вопрос/описание, 'выход' — прервать.\n")
    inputs: dict[str, float] = {}
    for nid in graph.inputs:
        node = graph.nodes[nid]
        while True:
            raw = input(f"{nid} [{node['label']}] q = ").strip().lower()
            if raw in ("выход", "exit"):
                print("Сеанс прерван.")
                return
            if raw == "?":
                print(f"  {node['label']} (источник {node.get('source', '—')})")
                continue
            try:
                inputs[nid] = _number(float(raw), f"q({nid})")
                break
            except (ValueError, ModelError) as exc:
                print(f"  Некорректный ввод: {exc}")
    values, trace = evaluate(graph, inputs)
    print("\nРанжирование выходов:")
    for rank, nid, value in rank_outputs(graph, values):
        print(f"  {rank:>2}. {nid}  {value:.3f}  {graph.nodes[nid]['label']}")
    for nid in leaders(graph, values):
        print("\n" + explain(graph, values, trace, nid))


def main() -> None:
    parser = argparse.ArgumentParser(description="Расчёт И/ИЛИ-графа подбора PID PX4")
    parser.add_argument("--graph", default=str(BASE / "graph.json"), help="путь к graph.json")
    parser.add_argument("--scenarios", default=str(BASE / "scenarios.json"))
    parser.add_argument("--scenario", help="id одного сценария из scenarios.json")
    parser.add_argument("--interactive", action="store_true", help="опрос входов с консоли")
    parser.add_argument("--control-test", action="store_true", help="проверка формул задания")
    args = parser.parse_args()

    try:
        if args.control_test:
            control_test()
            return
        graph = Graph(load_json(args.graph))
        print(f"Загружено узлов: {len(graph.nodes)} "
              f"(входов {len(graph.inputs)}, выходов {len(graph.outputs)}), "
              f"И-групп: {len(graph.groups)}")
        if args.interactive:
            _interactive(graph)
            return
        data = load_json(args.scenarios)
        scenarios = data["scenarios"]
        if args.scenario:
            scenarios = [s for s in scenarios if s["id"] == args.scenario]
            if not scenarios:
                raise ModelError(f"Сценарий {args.scenario!r} не найден")
        for scenario in scenarios:
            _print_scenario(graph, scenario)
    except ModelError as exc:
        raise SystemExit(f"Ошибка модели: {exc}") from exc


if __name__ == "__main__":
    main()
