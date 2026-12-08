"""Графики функций принадлежности и агрегированных выходов (matplotlib)."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from fuzzy import FuzzyModel, interpolate, load_json, output_membership

BASE = Path(__file__).parent
plt.rcParams["font.family"] = "Times New Roman"
plt.rcParams["axes.titlesize"] = 13
plt.rcParams["axes.labelsize"] = 11
plt.rcParams["legend.fontsize"] = 9

COLORS = {"L": "#C44E52", "M": "#55A868", "H": "#4C72B0"}


def plot_memberships(model: FuzzyModel) -> Path:
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.6))
    fig.suptitle("Функции принадлежности нечёткой системы подбора MC_ROLLRATE_P", fontsize=15)

    for ax, (name, var) in zip(axes[:2], model.inputs.items()):
        xs = [var["range"][0] + i * 0.5 for i in range(int((var["range"][1] - var["range"][0]) / 0.5) + 1)]
        for term, defn in var["terms"].items():
            ys = [interpolate(defn["knots"], x) for x in xs]
            ax.plot(xs, ys, lw=2.2, color=COLORS[term],
                    label=f"{term} — {defn['label']}")
        ax.set_title(var["label"])
        ax.set_xlabel("входной балл, 0–100")
        ax.set_ylabel("μ")
        ax.set_xlim(*var["range"])
        ax.set_ylim(-0.03, 1.05)
        ax.grid(alpha=0.3, ls="--")
        ax.legend(loc="upper right")

    ax = axes[2]
    zs = model.z_grid
    for term, defn in model.output_terms.items():
        ys = [output_membership(defn, z) for z in zs]
        ax.plot(zs, ys, lw=2.2, color=COLORS[term],
                label=f"{term} — {defn['label']}")
    ax.axvline(0.5, color="#888888", ls=":", lw=1.2)
    ax.text(0.505, 1.02, "без изменений", fontsize=9, color="#666666")
    ax.set_title(model.output.get("label", "Выход"))
    ax.set_xlabel("z (нормированная рекомендация)")
    ax.set_ylabel("μ")
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.03, 1.05)
    ax.grid(alpha=0.3, ls="--")
    ax.legend(loc="upper center")

    plt.tight_layout(rect=(0, 0, 1, 0.93))
    target = BASE / "membership_functions.png"
    plt.savefig(target, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return target


def plot_scenarios(model: FuzzyModel, scenarios: list[dict]) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5.4))
    styles = ["-", "--", "-.", ":"]
    for style, scenario in zip(styles, scenarios):
        result = model.infer(scenario["inputs"], include_curve=True)
        term = result["winners"][0]
        ax.plot(model.z_grid, result["aggregated"], lw=2.2, ls=style,
                color=COLORS[term],
                label=f"{scenario['id']}: x={scenario['inputs'][model.input_order[0]]:g}, "
                      f"y={scenario['inputs'][model.input_order[1]]:g}, "
                      f"z*={result['z']:.4f} ({term})")
        ax.axvline(result["z"], color=COLORS[term], lw=1.0, alpha=0.55, ls=style)

    ax.axvline(0.5, color="#999999", lw=1.0, ls=":")
    ax.set_title("Агрегированные выходные множества и центры тяжести")
    ax.set_xlabel("z (нормированная рекомендация по MC_ROLLRATE_P)")
    ax.set_ylabel("μout(z)")
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.03, 1.05)
    ax.grid(alpha=0.3, ls="--")
    ax.legend(loc="upper right", fontsize=8.5)
    plt.tight_layout()
    target = BASE / "scenario_outputs.png"
    plt.savefig(target, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return target


def main() -> None:
    model = FuzzyModel(load_json(BASE / "fuzzy_model.json"))
    scenarios = load_json(BASE / "scenarios.json")["scenarios"]
    for target in (plot_memberships(model), plot_scenarios(model, scenarios)):
        print(f"График сохранён: {target}")


if __name__ == "__main__":
    main()
