"""Схемы промпт-варианта Lab6 (matplotlib).

Создаёт два рисунка:
  prompt_structure.png — состав системного промпта;
  prompt_flow.png      — маршрут обработки одной реплики LLM-консультантом.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

BASE = Path(__file__).parent
plt.rcParams["font.family"] = ["Times New Roman", "DejaVu Sans"]

BLUE = "#4C72B0"
GREEN = "#55A868"
RED = "#C44E52"
PURPLE = "#8172B2"
GREY = "#6F6F6F"
LIGHT_BLUE = "#E8EEF7"
LIGHT_GREEN = "#EAF3EA"
LIGHT_RED = "#F8E9E9"
LIGHT_PURPLE = "#F0ECF6"
LIGHT_GREY = "#F2F2F2"


def box(ax, x, y, w, h, text, face=LIGHT_GREY, edge=GREY,
        size=13, weight="normal"):
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.10",
        linewidth=1.5, edgecolor=edge, facecolor=face, zorder=2,
    ))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=size, color="#1E1E1E", fontweight=weight,
            zorder=3, linespacing=1.25)


def arrow(ax, start, end, color=GREY, style="-|>", rad=0.0, lw=1.5,
          label=None, label_pos=0.5):
    ax.add_patch(FancyArrowPatch(
        start, end, arrowstyle=style, mutation_scale=14,
        color=color, linewidth=lw, zorder=1,
        connectionstyle=f"arc3,rad={rad}",
    ))
    if label:
        mx = start[0] + (end[0] - start[0]) * label_pos
        my = start[1] + (end[1] - start[1]) * label_pos
        ax.text(mx, my + 0.10, label, fontsize=10, color=color,
                ha="center", va="bottom", style="italic", zorder=4)


def elbow(ax, points, color=GREY, lw=1.4, label=None, label_xy=None,
          label_rotation=0):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    ax.plot(xs, ys, color=color, lw=lw, zorder=1,
            solid_capstyle="round", solid_joinstyle="round")
    ax.add_patch(FancyArrowPatch(
        points[-2], points[-1], arrowstyle="-|>", mutation_scale=14,
        color=color, lw=lw, zorder=1,
    ))
    if label and label_xy:
        ax.text(label_xy[0], label_xy[1], label, fontsize=10, color=color,
                ha="center", va="center", style="italic",
                rotation=label_rotation, zorder=4)


def draw_structure() -> Path:
    fig, ax = plt.subplots(figsize=(12.5, 8.2))
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 10)
    ax.axis("off")
    ax.set_title("Состав системного промпта Lab6", fontsize=18, pad=8)

    # Левая колонка: участники
    box(ax, 0.20, 7.55, 2.55, 0.95,
        "Пользователь\n(оператор БПЛА)", LIGHT_BLUE, BLUE, 13, "bold")
    box(ax, 0.20, 5.90, 2.55, 0.95,
        "LLM-чат\nGigaChat / ChatGPT", LIGHT_BLUE, BLUE, 13, "bold")
    box(ax, 0.20, 4.25, 2.55, 0.95,
        "knowledge_base.md\n(приложение)", LIGHT_PURPLE, PURPLE, 12)
    box(ax, 0.20, 2.60, 2.55, 0.95,
        "PROMPT.md\n(системная роль)", LIGHT_GREEN, GREEN, 13, "bold")
    box(ax, 0.20, 0.75, 2.55, 1.10,
        "Ответ:\nвопрос, рекомендация\nили отказ", LIGHT_BLUE, BLUE, 12)

    # Центральный блок промпта
    box(ax, 3.35, 0.45, 8.15, 8.55, "", "white", GREY)
    ax.text(7.42, 8.55, "Содержимое PROMPT.md", ha="center", va="center",
            fontsize=15, fontweight="bold", color="#1E1E1E")

    blocks = [
        ("1. Роль и границы знаний", LIGHT_GREEN, GREEN),
        ("2. Стиль общения", LIGHT_GREEN, GREEN),
        ("3. Слоты и порядок вопросов", LIGHT_GREEN, GREEN),
        ("4. Уточнения, исправления, off-topic", LIGHT_RED, RED),
        ("5. Правила безопасности S-01…S-04", LIGHT_RED, RED),
        ("6. Диагностика D-01…D-15", LIGHT_PURPLE, PURPLE),
        ("7. База знаний и FAQ", LIGHT_PURPLE, PURPLE),
        ("8. Формат ответа", LIGHT_BLUE, BLUE),
        ("9. Примеры диалога", LIGHT_BLUE, BLUE),
        ("10. Самопроверка перед ответом", LIGHT_GREY, GREY),
    ]
    y = 7.95
    for text, face, edge in blocks:
        box(ax, 3.55, y, 7.75, 0.52, text, face, edge, 12)
        y -= 0.72

    # Правая колонка: результат
    box(ax, 12.05, 6.60, 2.65, 1.00, "Собранные\nслоты", LIGHT_GREEN, GREEN, 12)
    box(ax, 12.05, 4.95, 2.65, 1.00, "Проверка\nбезопасности", LIGHT_RED, RED, 12)
    box(ax, 12.05, 3.30, 2.65, 1.00, "Выбор\nP / D / I", LIGHT_PURPLE, PURPLE, 12)
    box(ax, 12.05, 1.65, 2.65, 1.00, "Ответ\nпо шаблону", LIGHT_BLUE, BLUE, 12)

    # Связи
    arrow(ax, (2.75, 8.02), (3.35, 8.02), BLUE, label="реплика")
    arrow(ax, (3.35, 6.37), (2.75, 6.37), BLUE, label="контекст")
    arrow(ax, (2.75, 4.72), (3.35, 4.72), PURPLE, label="знания")
    arrow(ax, (2.75, 3.07), (3.35, 3.07), GREEN, label="правила")
    arrow(ax, (8.15, 2.40), (12.05, 2.15), BLUE, label="ответ", label_pos=0.55)
    arrow(ax, (8.15, 4.00), (12.05, 3.80), PURPLE)
    arrow(ax, (8.15, 5.20), (12.05, 5.45), RED)
    arrow(ax, (8.15, 7.00), (12.05, 7.10), GREEN)
    arrow(ax, (13.37, 4.95), (13.37, 4.30), GREY)
    arrow(ax, (13.37, 3.30), (13.37, 2.65), GREY)
    arrow(ax, (12.05, 1.15), (2.75, 1.30), GREY, rad=0.08)

    plt.tight_layout()
    target = BASE / "prompt_structure.png"
    plt.savefig(target, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return target


def draw_flow() -> Path:
    fig, ax = plt.subplots(figsize=(9.4, 13.0))
    ax.set_xlim(0, 11.5)
    ax.set_ylim(0, 15.4)
    ax.axis("off")
    ax.set_title("Маршрут обработки реплики в LLM-чате", fontsize=18, pad=8)

    def node(x, y, w, h, text, face=LIGHT_GREEN, edge=GREEN,
             size=12.5, weight="normal"):
        box(ax, x, y, w, h, text, face, edge, size, weight)

    # Центральная колонка
    node(3.75, 14.55, 4.00, 0.60,
         "Пользователь отправляет реплику", LIGHT_BLUE, BLUE, 12.5, "bold")
    node(3.75, 13.40, 4.00, 0.70,
         "LLM читает PROMPT.md,\nисторию и knowledge_base.md", LIGHT_GREEN, GREEN, 12)
    node(3.75, 12.15, 4.00, 0.80,
         "Обновляет слоты\nи контекст диалога", LIGHT_GREEN, GREEN, 12.5)

    node(3.75, 10.75, 4.00, 0.85,
         "Ответ неоднозначен\nили непонятен?", LIGHT_PURPLE, PURPLE, 12.5, "bold")
    node(8.35, 10.70, 3.00, 0.85,
         "Уточняющий\nвопрос", LIGHT_PURPLE, PURPLE, 12)

    node(3.75, 9.35, 4.00, 0.85,
         "Off-topic или вопрос\nпо предметной области?", LIGHT_RED, RED, 12.5, "bold")
    node(0.15, 9.30, 3.00, 0.85,
         "Короткий ответ\nи возврат к вопросу", LIGHT_RED, RED, 12)

    node(3.75, 8.00, 4.00, 0.95,
         "Проверка S-01…S-04:\nMC_AIRMODE · Thrust Curve ·\nRate Controller · вибрации", LIGHT_RED, RED, 11.5)
    node(0.15, 7.95, 3.00, 0.95,
         "Отказ и действие\nдо настройки PID", LIGHT_RED, RED, 12)

    node(3.75, 6.70, 4.00, 0.85,
         "Все обязательные\nслоты собраны?", LIGHT_PURPLE, PURPLE, 12.5, "bold")
    node(0.15, 6.65, 3.00, 0.85,
         "Следующий вопрос\nпо порядку", LIGHT_GREEN, GREEN, 12)

    node(3.75, 5.40, 4.00, 0.85,
         "Сводка: «Всё верно?»", LIGHT_GREEN, GREEN, 12.5, "bold")
    node(0.15, 5.35, 3.00, 0.85,
         "«Нет»: что исправить?", LIGHT_RED, RED, 12)

    node(3.75, 4.05, 4.00, 0.95,
         "Диагностика D-01…D-15:\nP / D / I по оси,\nконфликты симптомов", LIGHT_GREEN, GREEN, 11.5)

    node(3.75, 2.70, 4.00, 0.95,
         "Рекомендация:\nпараметр, причина,\nшаг проверки", LIGHT_BLUE, BLUE, 12.5, "bold")
    node(8.35, 2.70, 3.00, 0.95,
         "«Почему?» —\nобъяснение правила", LIGHT_BLUE, BLUE, 12)

    node(3.75, 1.25, 4.00, 0.75,
         "Новое наблюдение\nили сброс", LIGHT_GREY, GREY, 12)

    # Основной путь
    arrow(ax, (5.75, 14.55), (5.75, 14.10), GREY)
    arrow(ax, (5.75, 13.40), (5.75, 12.95), GREY)
    arrow(ax, (5.75, 12.15), (5.75, 11.60), GREY)
    arrow(ax, (5.75, 10.75), (5.75, 10.20), GREY, label="нет")
    arrow(ax, (5.75, 9.35), (5.75, 8.95), GREY, label="нет")
    arrow(ax, (5.75, 8.00), (5.75, 7.55), GREY, label="нет отказа")
    arrow(ax, (5.75, 6.70), (5.75, 6.25), GREY, label="да")
    arrow(ax, (5.75, 5.40), (5.75, 5.00), GREY, label="да")
    arrow(ax, (5.75, 4.05), (5.75, 3.65), GREY)
    arrow(ax, (5.75, 2.70), (5.75, 2.00), GREY)

    # Ветка уточнения
    arrow(ax, (7.75, 11.18), (8.35, 11.18), PURPLE, label="да")
    elbow(ax, [(9.85, 10.70), (10.95, 10.70), (10.95, 12.55), (7.75, 12.55)],
          PURPLE, label="ответ", label_xy=(11.10, 11.65), label_rotation=90)

    # Ветка off-topic / FAQ
    arrow(ax, (3.75, 9.78), (3.15, 9.78), RED, label="да")
    arrow(ax, (1.65, 10.15), (3.75, 10.15), RED, rad=-0.20, label="возврат")

    # Отказ по безопасности
    arrow(ax, (3.75, 8.48), (3.15, 8.48), RED, label="отказ")
    elbow(ax, [(1.65, 8.00), (0.05, 8.00), (0.05, 3.20), (3.75, 3.20)],
          RED, label="после устранения\nпричины", label_xy=(0.75, 4.90))

    # Не все слоты собраны
    arrow(ax, (3.75, 7.13), (3.15, 7.13), GREEN, label="нет")

    # Исправление после сводки
    arrow(ax, (3.75, 5.83), (3.15, 5.83), RED, label="нет")
    elbow(ax, [(1.65, 5.35), (0.02, 5.35), (0.02, 12.55), (3.75, 12.55)],
          RED, label="исправление", label_xy=(0.55, 7.00), label_rotation=90)

    # Вопрос «почему»
    arrow(ax, (7.75, 3.18), (8.35, 3.18), BLUE, label="запрос")

    # Новый ход диалога
    elbow(ax, [(7.75, 1.62), (11.35, 1.62), (11.35, 14.85), (7.75, 14.85)],
          GREY, label="новый ход диалога", label_xy=(11.45, 8.05), label_rotation=90)

    plt.tight_layout()
    target = BASE / "prompt_flow.png"
    plt.savefig(target, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return target


def main() -> None:
    for path in (draw_structure(), draw_flow()):
        print(f"Сохранено: {path}")


if __name__ == "__main__":
    main()
