"""Схемы диалоговой системы Lab6 (matplotlib).

Создаёт два рисунка:
  dialogue_architecture.png — компоненты системы и связи между ними;
  dialogue_flow.png         — маршрут обработки одной реплики.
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
        size=15, weight="normal"):
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.12",
        linewidth=1.5, edgecolor=edge, facecolor=face, zorder=2,
    ))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=size, color="#1E1E1E", fontweight=weight,
            zorder=3, linespacing=1.25)


def arrow(ax, start, end, color=GREY, style="-|>", rad=0.0, lw=1.6,
          label=None, label_pos=0.5):
    ax.add_patch(FancyArrowPatch(
        start, end, arrowstyle=style, mutation_scale=14,
        color=color, linewidth=lw, zorder=1,
        connectionstyle=f"arc3,rad={rad}",
    ))
    if label:
        mx = start[0] + (end[0] - start[0]) * label_pos
        my = start[1] + (end[1] - start[1]) * label_pos
        ax.text(mx, my + 0.10, label, fontsize=11, color=color,
                ha="center", va="bottom", style="italic", zorder=4)


def draw_architecture() -> Path:
    fig, ax = plt.subplots(figsize=(12.0, 6.9))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9.2)
    ax.axis("off")
    ax.set_title("Архитектура диалоговой системы консультации по PID PX4",
                 fontsize=18, pad=8)

    # Пользователь и интерфейсы
    box(ax, 0.30, 7.40, 2.70, 0.90, "Пользователь\n(оператор БПЛА)",
        LIGHT_BLUE, BLUE, 15, "bold")
    box(ax, 0.30, 5.95, 2.70, 0.85, "CLI-диалог\n--interactive", LIGHT_BLUE, BLUE, 14)
    box(ax, 0.30, 4.50, 2.70, 0.85, "Сценарии\n--demo / --scenario", LIGHT_BLUE, BLUE, 14)
    box(ax, 0.30, 3.05, 2.70, 0.85, "Автотесты\nunittest tests.py", LIGHT_BLUE, BLUE, 14)
    box(ax, 0.30, 1.60, 2.70, 0.85, "Стенограммы\nи отчёт Lab6.docx", LIGHT_BLUE, BLUE, 14)

    # Ядро диалога
    box(ax, 4.00, 7.35, 4.45, 0.95, "Нормализация текста",
        LIGHT_GREEN, GREEN, 16, "bold")
    box(ax, 4.00, 5.55, 4.45, 1.35, "Анализ реплики\nлексикон · слоты\nFAQ · off-topic · исправления",
        LIGHT_GREEN, GREEN, 14)
    box(ax, 4.00, 3.75, 4.45, 1.35, "Контекст диалога\nslots · symptoms\nawaiting · pending_slot · history",
        LIGHT_GREEN, GREEN, 14)
    box(ax, 4.00, 2.20, 4.45, 1.10, "Уточнения и возврат\nclarify / unknown · return",
        LIGHT_GREEN, GREEN, 14)
    box(ax, 4.00, 1.05, 4.45, 0.75, "Формирование ответа",
        LIGHT_GREEN, GREEN, 16, "bold")

    # База знаний
    box(ax, 9.45, 7.45, 6.25, 0.75, "knowledge.json — база знаний",
        LIGHT_PURPLE, PURPLE, 16, "bold")
    box(ax, 9.45, 6.35, 6.25, 0.75, "Лексикон и слоты",
        LIGHT_PURPLE, PURPLE, 14)
    box(ax, 9.45, 5.25, 6.25, 0.75, "Шаблоны ответов",
        LIGHT_PURPLE, PURPLE, 14)
    box(ax, 9.45, 4.15, 6.25, 0.75, "safety_rules: предусловия",
        LIGHT_RED, RED, 14)
    box(ax, 9.45, 3.05, 6.25, 0.75, "diagnosis_rules: P / D / I",
        LIGHT_PURPLE, PURPLE, 14)
    box(ax, 9.45, 1.95, 6.25, 0.75, "FAQ и глоссарий",
        LIGHT_PURPLE, PURPLE, 14)
    box(ax, 9.45, 0.75, 6.25, 0.85, "scenarios.json · tests.py",
        LIGHT_BLUE, BLUE, 14)

    # Связи
    arrow(ax, (3.00, 7.82), (4.00, 7.82), BLUE, label="реплика")
    arrow(ax, (6.22, 7.35), (6.22, 6.90), GREEN)
    arrow(ax, (6.22, 5.55), (6.22, 5.10), GREEN)
    arrow(ax, (6.22, 3.75), (6.22, 3.30), GREEN)
    arrow(ax, (6.22, 2.20), (6.22, 1.80), GREEN)
    arrow(ax, (8.45, 1.42), (9.45, 1.42), GREY, label="ответ")
    arrow(ax, (8.45, 7.82), (9.45, 7.82), PURPLE, label="правила")
    arrow(ax, (8.45, 6.10), (9.45, 6.55), PURPLE, label="лексикон", rad=-0.05)
    arrow(ax, (8.45, 4.35), (9.45, 4.50), PURPLE, label="safety", rad=-0.05)
    arrow(ax, (8.45, 4.00), (9.45, 3.45), PURPLE, label="diagnosis", rad=-0.05)
    arrow(ax, (8.45, 3.85), (9.45, 2.35), PURPLE, label="FAQ", rad=-0.05)
    arrow(ax, (9.45, 1.18), (8.45, 1.18), BLUE, label="сценарии")
    arrow(ax, (3.00, 3.45), (4.00, 2.75), BLUE, label="проверки", rad=0.10)
    arrow(ax, (3.00, 4.90), (4.00, 4.10), BLUE, label="запуск", rad=0.10)
    arrow(ax, (3.00, 6.35), (4.00, 6.20), BLUE, label="ввод")

    # Возврат ответа пользователю
    arrow(ax, (4.00, 1.25), (2.20, 2.90), GREY, rad=0.20)
    ax.text(2.15, 2.15, "ответ", fontsize=11, color=GREY,
            ha="right", va="center", style="italic")

    plt.tight_layout()
    target = BASE / "dialogue_architecture.png"
    plt.savefig(target, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return target


def draw_flow() -> Path:
    fig, ax = plt.subplots(figsize=(9.0, 12.4))
    ax.set_xlim(0, 11.5)
    ax.set_ylim(0, 15.2)
    ax.axis("off")
    ax.set_title("Маршрут обработки реплики", fontsize=18, pad=8)

    def node(x, y, w, h, text, face=LIGHT_GREEN, edge=GREEN,
             size=13, weight="normal"):
        box(ax, x, y, w, h, text, face, edge, size, weight)

    node(3.90, 13.95, 3.70, 0.60, "Начало диалога:\nвопрос об оси", LIGHT_BLUE, BLUE, 13, "bold")
    node(3.90, 12.80, 3.70, 0.60, "Ввод реплики", LIGHT_BLUE, BLUE, 13, "bold")
    node(3.90, 11.65, 3.70, 0.70, "Нормализация\nи разбор лексикона", LIGHT_GREEN, GREEN, 13)

    node(0.15, 10.10, 2.95, 0.95, "Спецкоманда?\nсброс · помощь ·\nспасибо · пока", LIGHT_RED, RED, 12)
    node(8.40, 10.10, 2.95, 0.95, "FAQ / «почему» /\noff-topic?\nответ и возврат", LIGHT_RED, RED, 12)

    node(3.90, 10.10, 3.70, 0.95, "Извлечение слотов\nось · симптом ·\nрежим · вибрации", LIGHT_GREEN, GREEN, 13)

    node(3.90, 8.60, 3.70, 0.85, "Неоднозначно\nили непонятно?", LIGHT_PURPLE, PURPLE, 13, "bold")
    node(0.15, 8.50, 2.95, 0.85, "Уточняющий\nвопрос", LIGHT_PURPLE, PURPLE, 12)
    node(8.40, 8.50, 2.95, 0.85, "«Неизвестно»\nв слоте", LIGHT_PURPLE, PURPLE, 12)

    node(3.90, 7.10, 3.70, 0.85, "Все слоты\nзаполнены?", LIGHT_PURPLE, PURPLE, 13, "bold")
    node(0.15, 6.90, 2.95, 0.85, "Следующий вопрос\nпо slot_order", LIGHT_GREEN, GREEN, 12)

    node(3.90, 5.70, 3.70, 0.75, "Сводка:\n«Всё верно?»", LIGHT_GREEN, GREEN, 13, "bold")
    node(0.15, 5.50, 2.95, 0.85, "«Нет»: что\nисправить?", LIGHT_RED, RED, 12)

    node(3.90, 4.05, 3.70, 0.95, "safety_rules:\nMC_AIRMODE · Thrust Curve ·\nRate Controller · вибрации", LIGHT_RED, RED, 12)
    node(0.15, 3.85, 2.95, 0.95, "Отказ от изменения\nPID и причина", LIGHT_RED, RED, 12)

    node(3.90, 2.55, 3.70, 0.95, "diagnosis_rules:\nP / D / I по оси,\nконфликты симптомов", LIGHT_GREEN, GREEN, 12)

    node(3.90, 0.95, 3.70, 0.85, "Рекомендация\nи шаг проверки", LIGHT_BLUE, BLUE, 13, "bold")
    node(8.40, 0.95, 2.95, 0.85, "«Почему?» —\nобъяснение правил", LIGHT_BLUE, BLUE, 12)

    # Основной путь
    arrow(ax, (5.75, 13.95), (5.75, 13.40), GREY)
    arrow(ax, (5.75, 12.80), (5.75, 12.35), GREY)
    arrow(ax, (5.75, 11.65), (5.75, 11.05), GREY)
    arrow(ax, (3.90, 10.58), (3.10, 10.58), RED, label="да")
    arrow(ax, (7.60, 10.58), (8.40, 10.58), RED, label="да")
    arrow(ax, (5.75, 10.10), (5.75, 9.45), GREY, label="обычный ответ")
    arrow(ax, (3.90, 9.03), (3.10, 9.03), PURPLE, label="да")
    arrow(ax, (7.60, 9.03), (8.40, 9.03), PURPLE, label="не знаю")
    arrow(ax, (5.75, 8.60), (5.75, 7.95), GREY, label="нет")
    arrow(ax, (3.90, 7.53), (3.10, 7.53), GREEN, label="нет")
    arrow(ax, (5.75, 7.10), (5.75, 6.45), GREY, label="да")
    arrow(ax, (3.90, 6.08), (3.10, 6.08), RED, label="нет")
    arrow(ax, (5.75, 5.70), (5.75, 5.00), GREY, label="да")
    arrow(ax, (3.90, 4.53), (3.10, 4.53), RED, label="отказ")
    arrow(ax, (5.75, 4.05), (5.75, 3.50), GREY, label="нет отказа")
    arrow(ax, (5.75, 2.55), (5.75, 1.80), GREY, label="правила")
    arrow(ax, (7.60, 1.38), (8.40, 1.38), BLUE, label="запрос")

    # Возвраты
    arrow(ax, (3.10, 8.93), (5.75, 9.75), PURPLE, rad=-0.25)
    ax.text(3.55, 9.65, "ответ", fontsize=10, color=PURPLE, style="italic")
    arrow(ax, (3.10, 7.33), (5.75, 9.55), GREEN, rad=-0.22)
    ax.text(2.40, 8.35, "новый слот", fontsize=10, color=GREEN, style="italic")
    arrow(ax, (3.10, 5.93), (5.75, 5.30), RED, rad=0.18)
    ax.text(3.45, 5.20, "исправление", fontsize=10, color=RED, style="italic")
    arrow(ax, (3.10, 4.30), (5.75, 1.45), RED, rad=0.22)
    ax.text(2.35, 2.65, "после устранения\nпричины", fontsize=10, color=RED, style="italic")
    arrow(ax, (8.40, 10.48), (5.75, 10.80), RED, rad=0.12)
    ax.text(6.95, 11.10, "возврат к вопросу", fontsize=10, color=RED, style="italic")
    arrow(ax, (9.87, 0.95), (9.87, 12.95), GREY, lw=1.3)
    ax.text(10.05, 7.10, "новое наблюдение / сброс", fontsize=10, color=GREY,
            rotation=90, va="center", style="italic")

    plt.tight_layout()
    target = BASE / "dialogue_flow.png"
    plt.savefig(target, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return target


def main() -> None:
    for path in (draw_architecture(), draw_flow()):
        print(f"Сохранено: {path}")


if __name__ == "__main__":
    main()
