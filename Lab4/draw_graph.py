"""Визуализация И/ИЛИ-графа (matplotlib, опционально)."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Arc

from andor import Graph, load_json

BASE = Path(__file__).parent
COLORS = {"input": "#4C72B0", "intermediate": "#55A868", "output": "#C44E52"}
EDGE_COLORS = {"one": "#777777", "or": "#8172B2", "and": "#DA8BC3"}


def main() -> None:
    graph = Graph(load_json(BASE / "graph.json"))

    depth: dict[str, int] = {}
    for nid in graph.order:
        preds = graph._predecessors(nid)
        depth[nid] = 0 if not preds else max(depth[p] + 1 for p in preds)

    layers: dict[int, list[str]] = {}
    for nid in graph.order:
        layers.setdefault(depth[nid], []).append(nid)

    positions: dict[str, tuple[float, float]] = {}
    for level, ids in layers.items():
        count = len(ids)
        for index, nid in enumerate(ids):
            y = count / 2.0 - index
            positions[nid] = (level * 3.0, y)

    fig, ax = plt.subplots(figsize=(17, 12))
    ax.set_title("И/ИЛИ-граф подбора PID-параметров PX4", fontsize=16, pad=16)

    # Дуги
    for nid in graph.order:
        tx, ty = positions[nid]
        for edge in graph.edges[nid]:
            x0, y0 = positions[edge["from"]]
            ax.annotate("", xy=(tx - 0.16, ty), xytext=(x0 + 0.16, y0),
                        arrowprops=dict(arrowstyle="-|>", color=EDGE_COLORS[edge["op"]],
                                        lw=1.0, alpha=0.55,
                                        connectionstyle="arc3,rad=0.06"))
            mx, my = (x0 + tx) / 2, (y0 + ty) / 2
            ax.text(mx, my, f"k={edge['k']:g}", fontsize=6, color=EDGE_COLORS[edge["op"]],
                    ha="center", va="center", rotation=18)
        if nid in graph.groups:
            group = graph.groups[nid]
            # Стрелки участников И соединяются полукругом, затем одна стрелка идёт в узел.
            junction_x = tx - 0.85
            radius = 0.30
            ordered = sorted(group["members"], key=lambda m: positions[m][1])
            count = len(ordered)

            # Небольшой полукруг (правая половина окружности) перед узлом И.
            ax.add_patch(Arc(
                (junction_x, ty), width=2 * radius, height=2 * radius,
                theta1=-90, theta2=90, color=EDGE_COLORS["and"],
                lw=1.8, alpha=0.85, zorder=2,
            ))

            for index, member in enumerate(ordered):
                x0, y0 = positions[member]
                # Равномерно распределяем точки входа по дуге снизу вверх.
                angle = -90.0 + 180.0 * index / max(count - 1, 1)
                rad = math.radians(angle)
                px = junction_x + radius * math.cos(rad)
                py = ty + radius * math.sin(rad)
                ax.annotate("", xy=(px - 0.01, py), xytext=(x0 + 0.16, y0),
                            arrowprops=dict(arrowstyle="-|>", color=EDGE_COLORS["and"],
                                            lw=1.0, alpha=0.55,
                                            connectionstyle="arc3,rad=0.0"))

            # Единая стрелка от вершины полукруга к узлу И.
            ax.annotate("", xy=(tx - 0.16, ty), xytext=(junction_x + radius, ty),
                        arrowprops=dict(arrowstyle="-|>", color=EDGE_COLORS["and"],
                                        lw=1.6, alpha=0.9))
            ax.text(junction_x, ty + radius + 0.14, f"И k={group['k_and']:g}",
                    fontsize=6, color="#A34B8C", ha="center", va="bottom")

    # Узлы
    for nid, (x, y) in positions.items():
        node = graph.nodes[nid]
        ax.scatter([x], [y], s=420, color=COLORS[node["kind"]],
                   edgecolors="white", linewidths=1.2, zorder=3)
        ax.text(x, y, nid, fontsize=8, color="white", weight="bold",
                ha="center", va="center", zorder=4)

    for level, ids in layers.items():
        ax.text(level * 3.0, len(ids) / 2.0 + 0.9,
                {0: "ВХОДЫ e", 1: "ПРОМЕЖУТОЧНЫЕ u", 2: "ПРОМЕЖУТОЧНЫЕ u",
                 3: "ВЫХОДЫ r"}.get(level, f"уровень {level}"),
                fontsize=10, ha="center", weight="bold")

    legend = [
        Line2D([0], [0], marker="o", color="w", label="вход",
               markerfacecolor=COLORS["input"], markersize=10),
        Line2D([0], [0], marker="o", color="w", label="промежуточный узел",
               markerfacecolor=COLORS["intermediate"], markersize=10),
        Line2D([0], [0], marker="o", color="w", label="выход (решение)",
               markerfacecolor=COLORS["output"], markersize=10),
        Line2D([0], [0], color=EDGE_COLORS["one"], label="одна связь"),
        Line2D([0], [0], color=EDGE_COLORS["or"], label="ИЛИ"),
        Line2D([0], [0], color=EDGE_COLORS["and"], label="И (полукруг, k_AND)"),
    ]
    ax.legend(handles=legend, loc="lower center", ncol=6, fontsize=9, frameon=False,
              bbox_to_anchor=(0.5, -0.06))
    ax.set_axis_off()
    plt.tight_layout()
    target = BASE / "andor_graph.png"
    plt.savefig(target, dpi=180, bbox_inches="tight")
    print(f"Граф сохранён: {target}")


if __name__ == "__main__":
    main()
