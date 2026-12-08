#!/usr/bin/env python3
"""
Экспертная система настройки PID-регуляторов мультикоптера PX4.
Веб-интерфейс (http://localhost:8080) + машина прямого вывода + фреймовая и продукционная БЗ.
Запуск: python3 px4_expert_app.py
Тестирование: python3 px4_expert_app.py --test
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


# ==================== 1. ФРЕЙМОВАЯ МОДЕЛЬ БЗ ====================
FRAMES = {
    "Контур_управления_PX4": {
        "тип": "базовый_класс",
        "слоты": {
            "назначение": "стабилизация угловой скорости и ориентации мультикоптера",
            "среда_настройки": "QGroundControl -> Vehicle Setup -> PID Tuning",
        },
    },
    "Rate_Controller": {
        "родитель": "Контур_управления_PX4",
        "слоты": {
            "порядок_настройки": "внутренний контур (настраивается первым: P -> D -> I)",
            "параметры_roll": ["MC_ROLLRATE_P", "MC_ROLLRATE_D", "MC_ROLLRATE_I"],
            "параметры_pitch": ["MC_PITCHRATE_P", "MC_PITCHRATE_D", "MC_PITCHRATE_I"],
            "параметры_yaw": ["MC_YAWRATE_P", "MC_YAWRATE_I"],
        },
    },
    "Attitude_Controller": {
        "родитель": "Контур_управления_PX4",
        "слоты": {
            "порядок_настройки": "внешний контур (только после настройки Rate Controller)",
            "параметры": ["MC_ROLL_P", "MC_PITCH_P", "MC_YAW_P"],
        },
    },
    "Предусловия_безопасности": {
        "тип": "класс_ограничений",
        "слоты": {
            "airmode_disabled": {"значения": ["да", "нет"], "требование": "MC_AIRMODE = 0"},
            "thrust_curve": {"значения": ["да", "нет"], "требование": "THR_MDL_FAC = 0.3 (PWM) / 1.0 (RPM)"},
            "vibration": {"значения": ["низкие", "средние", "высокие"], "требование": "не высокие"},
        },
    },
}


# ==================== 2. ПРОДУКЦИОННАЯ МОДЕЛЬ БЗ ====================
# Метапродукции (приводятся в начале базы знаний)
META_RULES = [
    {
        "id": "M-01",
        "leaf": "L-01",
        "priority": 100,
        "if": {"airmode_disabled": "нет"},
        "then": "Отказ от настройки PID: отключите MC_AIRMODE (установите 0) и выполните тестовый полёт.",
        "source": "PX4 User Guide: Tuning Procedure (K-09)",
    },
    {
        "id": "M-02",
        "leaf": "L-02",
        "priority": 95,
        "if": {"airmode_disabled": "да", "vibration": "высокие"},
        "then": "Отказ от настройки PID: высокие вибрации. Проверьте балансировку пропеллеров, крепление ПК и gyro-фильтры.",
        "source": "PX4 User Guide: Derivative & Noise (K-03)",
    },
    {
        "id": "M-03",
        "leaf": "L-03",
        "priority": 90,
        "if": {"airmode_disabled": "да", "vibration_not": "высокие", "flight_mode": "Stabilized", "rate_tuned": "нет"},
        "then": "Отказ от настройки Attitude Controller: сначала настройте внутренний контур Rate (P -> D -> I) в режиме Acro.",
        "source": "PX4 User Guide: Introduction (K-08)",
    },
]

# Основные продукционные правила (покрывают листья L-04..L-20)
RULES = [
    # Ветка Stabilized (Attitude Controller)
    {
        "id": "R-04", "leaf": "L-04", "priority": 80,
        "if": {"flight_mode": "Stabilized", "rate_tuned": "да", "symptom": "перерегулирование"},
        "then": "Уменьшите внешний коэффициент MC_ROLL_P / MC_PITCH_P на 10% и проверьте отклик в Stabilized.",
        "source": "PX4 User Guide: Attitude Controller (K-07)",
    },
    {
        "id": "R-05", "leaf": "L-05", "priority": 80,
        "if": {"flight_mode": "Stabilized", "rate_tuned": "да", "symptom": "медленная_реакция"},
        "then": "Проверьте ограничение угла наклона MPC_MAN_TILT_MAX и при необходимости увеличьте MC_ROLL_P / MC_PITCH_P на 5–10%.",
        "source": "PX4 User Guide: Attitude Controller (K-07)",
    },
    {
        "id": "R-06", "leaf": "L-06", "priority": 80,
        "if": {"flight_mode": "Stabilized", "rate_tuned": "да", "symptom": "дрожь"},
        "then": "Переключитесь в режим Acro и уменьшите MC_ROLLRATE_P / MC_PITCHRATE_P на 15–20%.",
        "source": "PX4 User Guide: Proportional Gain (K-01)",
    },
    # Ветка Acro -> roll
    {
        "id": "R-07", "leaf": "L-07", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "roll", "symptom": "дрожь", "confidence": "высокая"},
        "then": "Уменьшите MC_ROLLRATE_P на 20–30% и выполните короткий тестовый подлёт в Acro.",
        "source": "PX4 User Guide: Proportional Gain (K-01)",
    },
    {
        "id": "R-08", "leaf": "L-08", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "roll", "symptom": "дрожь", "confidence": "низкая"},
        "then": "Из-за низкой уверенности начните снижение MC_ROLLRATE_P с минимального шага 10% и проверьте лог .ulg.",
        "source": "PX4 User Guide (K-01) + модельное допущение (K-11)",
    },
    {
        "id": "R-09", "leaf": "L-09", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "roll", "symptom": "медленная_реакция", "thrust_curve": "да"},
        "then": "Увеличивайте MC_ROLLRATE_P шагами по 10% до получения чёткого отклика без дрожи.",
        "source": "PX4 User Guide: Proportional Gain (K-02)",
    },
    {
        "id": "R-10", "leaf": "L-10", "priority": 76,
        "if": {"flight_mode": "Acro", "axis": "roll", "symptom": "медленная_реакция", "thrust_curve": "нет"},
        "then": "Сначала настройте кривую тяги THR_MDL_FAC (~0.3 для PWM ESC или ~1.0 для RPM ESC), затем увеличивайте MC_ROLLRATE_P на 10%.",
        "source": "PX4 User Guide: Tuning Procedure (K-09)",
    },
    {
        "id": "R-11", "leaf": "L-11", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "roll", "symptom": "дёрганость_моторов"},
        "then": "Уменьшите MC_ROLLRATE_D на 10–20% для снижения усиления высокочастотного шума.",
        "source": "PX4 User Guide: Derivative Gain (K-03)",
    },
    {
        "id": "R-12", "leaf": "L-12", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "roll", "symptom": "перерегулирование"},
        "then": "Увеличивайте MC_ROLLRATE_D шагами по 10% до устранения отскока после резкого отклонения стика.",
        "source": "PX4 User Guide: Derivative Gain (K-04)",
    },
    {
        "id": "R-13", "leaf": "L-13", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "roll", "symptom": "медленные_колебания"},
        "then": "Уменьшите MC_ROLLRATE_I на 10–20%.",
        "source": "PX4 User Guide: Integral Gain (K-05)",
    },
    {
        "id": "R-14", "leaf": "L-14", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "roll", "symptom": "дрейф_в_acro"},
        "then": "Увеличивайте MC_ROLLRATE_I шагами по 10–20% для удержания угла в режиме Acro.",
        "source": "PX4 User Guide: Integral Gain (K-06)",
    },
    {
        "id": "R-15", "leaf": "L-15", "priority": 78,
        "if": {"flight_mode": "Acro", "axis": "roll", "symptom": "конфликт_дрожь_и_медлительность"},
        "then": "Не меняйте MC_ROLLRATE_P: по нечёткой модели при одновременной дрожи и медлительности сначала разделите симптомы и снимите лог.",
        "source": "Нечёткая модель (ЛР №5) + PX4 User Guide (K-01, K-02)",
    },
    # Ветка Acro -> pitch
    {
        "id": "R-16", "leaf": "L-16", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "pitch", "symptom": "дрожь"},
        "then": "Уменьшите MC_PITCHRATE_P на 20–30% (при низкой уверенности — на 10%).",
        "source": "PX4 User Guide: Proportional Gain (K-01)",
    },
    {
        "id": "R-17", "leaf": "L-17", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "pitch", "symptom": "медленная_реакция"},
        "then": "Увеличивайте MC_PITCHRATE_P шагами по 10% (при настроенном THR_MDL_FAC).",
        "source": "PX4 User Guide: Proportional Gain (K-02)",
    },
    {
        "id": "R-18", "leaf": "L-18", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "pitch", "symptom": "перерегулирование"},
        "then": "Увеличивайте MC_PITCHRATE_D шагами по 10%.",
        "source": "PX4 User Guide: Derivative Gain (K-04)",
    },
    {
        "id": "R-19", "leaf": "L-19", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "pitch", "symptom": "дёрганость_моторов"},
        "then": "Уменьшите MC_PITCHRATE_D на 10–20%.",
        "source": "PX4 User Guide: Derivative Gain (K-03)",
    },
    # Ветка Acro -> yaw
    {
        "id": "R-20", "leaf": "L-20", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "yaw", "symptom": "дрожь"},
        "then": "Уменьшите MC_YAWRATE_P на 20% (MC_YAWRATE_D не изменяйте).",
        "source": "PX4 User Guide: Yaw Rate Tuning (K-01)",
    },
    {
        "id": "R-21", "leaf": "L-21", "priority": 75,
        "if": {"flight_mode": "Acro", "axis": "yaw", "symptom": "медленная_реакция"},
        "then": "Увеличивайте MC_YAWRATE_P шагами по 10%.",
        "source": "PX4 User Guide: Yaw Rate Tuning (K-02)",
    },
]


def match_condition(cond: dict, facts: dict) -> bool:
    for key, expected in cond.items():
        if key == "vibration_not":
            if facts.get("vibration") == expected:
                return False
        elif facts.get(key) != expected:
            return False
    return True


def diagnose(facts: dict) -> dict:
    trace = []
    # 1. Сначала проверяем метапродукции (безопасность)
    for rule in sorted(META_RULES, key=lambda r: -r["priority"]):
        if match_condition(rule["if"], facts):
            trace.append({"rule_id": rule["id"], "leaf": rule["leaf"], "source": rule["source"]})
            return {
                "status": "refusal",
                "leaf": rule["leaf"],
                "rule_id": rule["id"],
                "recommendation": rule["then"],
                "source": rule["source"],
                "trace": trace,
            }

    # 2. Проверка основных продукционных правил
    for rule in sorted(RULES, key=lambda r: -r["priority"]):
        if match_condition(rule["if"], facts):
            trace.append({"rule_id": rule["id"], "leaf": rule["leaf"], "source": rule["source"]})
            return {
                "status": "recommendation",
                "leaf": rule["leaf"],
                "rule_id": rule["id"],
                "recommendation": rule["then"],
                "source": rule["source"],
                "trace": trace,
            }

    # 3. Запасной вариант при неполных/нестандартных данных
    return {
        "status": "fallback",
        "leaf": "L-22",
        "rule_id": "R-FALLBACK",
        "recommendation": "Для данного сочетания параметров нет прямого правила. Уточните симптом в режиме Acro или запустите Autotune (MC_AT_START = 1).",
        "source": "PX4 User Guide: Autotune",
        "trace": trace,
    }


HTML_PAGE = """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<title>ЭС настройки PID-регуляторов PX4</title>
<style>
  body { font-family: Arial, sans-serif; max-width: 780px; margin: 30px auto; padding: 0 16px; color: #111; }
  h1 { font-size: 20px; border-bottom: 1px solid #ccc; padding-bottom: 8px; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 16px; }
  label { display: block; font-weight: bold; font-size: 13px; margin-bottom: 4px; }
  select { width: 100%; padding: 6px; font-size: 14px; }
  button { margin-top: 18px; padding: 10px 20px; font-size: 14px; cursor: pointer; background: #111; color: #fff; border: none; }
  .result { margin-top: 20px; padding: 14px; border: 1px solid #999; background: #f9f9f9; }
  .meta { font-size: 12px; color: #444; margin-top: 6px; }
</style>
</head>
<body>
  <h1>Экспертная система настройки PID-регуляторов мультикоптера PX4</h1>
  <div class="grid">
    <div><label>1. Отключён ли MC_AIRMODE = 0?</label>
      <select id="airmode_disabled"><option value="да">Да</option><option value="нет">Нет</option></select></div>
    <div><label>2. Уровень вибраций</label>
      <select id="vibration"><option value="низкие">Низкие</option><option value="средние">Средние</option><option value="высокие">Высокие</option></select></div>
    <div><label>3. Полётный режим</label>
      <select id="flight_mode"><option value="Acro">Acro</option><option value="Stabilized">Stabilized</option></select></div>
    <div><label>4. Rate Controller уже настроен?</label>
      <select id="rate_tuned"><option value="да">Да</option><option value="нет">Нет</option></select></div>
    <div><label>5. Ось проблемы</label>
      <select id="axis"><option value="roll">Roll (крен)</option><option value="pitch">Pitch (тангаж)</option><option value="yaw">Yaw (рыскание)</option></select></div>
    <div><label>6. Наблюдаемый симптом</label>
      <select id="symptom">
        <option value="дрожь">ВЧ-дрожь (осцилляции)</option>
        <option value="медленная_реакция">Медленная реакция</option>
        <option value="перерегулирование">Перерегулирование</option>
        <option value="дёрганость_моторов">Дёрганость моторов</option>
        <option value="медленные_колебания">Медленные колебания</option>
        <option value="дрейф_в_acro">Дрейф в Acro</option>
        <option value="конфликт_дрожь_и_медлительность">Конфликт: дрожь + медлительность</option>
      </select></div>
    <div><label>7. Настроена ли THR_MDL_FAC?</label>
      <select id="thrust_curve"><option value="да">Да</option><option value="нет">Нет</option></select></div>
    <div><label>8. Уверенность в наблюдениях</label>
      <select id="confidence"><option value="высокая">Высокая</option><option value="низкая">Низкая</option></select></div>
  </div>
  <button onclick="runDiag()">Получить рекомендацию</button>
  <div id="out" class="result" style="display:none;"></div>
<script>
async function runDiag() {
  const keys = ["airmode_disabled","vibration","flight_mode","rate_tuned","axis","symptom","thrust_curve","confidence"];
  const payload = {};
  keys.forEach(k => payload[k] = document.getElementById(k).value);
  const res = await fetch("/api/diagnose", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  const box = document.getElementById("out");
  box.style.display = "block";
  box.innerHTML = "<strong>Рекомендация (" + data.rule_id + " / " + data.leaf + "):</strong><br>" + data.recommendation +
    "<div class='meta'>Источник: " + data.source + "</div>";
}
</script>
</body>
</html>"""


class ExpertHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML_PAGE.encode("utf-8"))
        elif self.path == "/api/kb":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"frames": FRAMES, "meta_rules": META_RULES, "rules": RULES}, ensure_ascii=False).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/api/diagnose":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            facts = json.loads(body)
            result = diagnose(facts)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))

    def log_message(self, format, *args):
        return


def run_tests():
    cases = [
        ({"airmode_disabled": "нет", "vibration": "низкие"}, "M-01", "L-01"),
        ({"airmode_disabled": "да", "vibration": "высокие"}, "M-02", "L-02"),
        ({"airmode_disabled": "да", "vibration": "низкие", "flight_mode": "Stabilized", "rate_tuned": "нет"}, "M-03", "L-03"),
        ({"airmode_disabled": "да", "vibration": "низкие", "flight_mode": "Acro", "axis": "roll", "symptom": "дрожь", "confidence": "высокая"}, "R-07", "L-07"),
        ({"airmode_disabled": "да", "vibration": "низкие", "flight_mode": "Acro", "axis": "roll", "symptom": "дрожь", "confidence": "низкая"}, "R-08", "L-08"),
        ({"airmode_disabled": "да", "vibration": "низкие", "flight_mode": "Acro", "axis": "roll", "symptom": "медленная_реакция", "thrust_curve": "нет"}, "R-10", "L-10"),
        ({"airmode_disabled": "да", "vibration": "низкие", "flight_mode": "Acro", "axis": "roll", "symptom": "конфликт_дрожь_и_медлительность"}, "R-15", "L-15"),
        ({"airmode_disabled": "да", "vibration": "низкие", "flight_mode": "Acro", "axis": "pitch", "symptom": "перерегулирование"}, "R-18", "L-18"),
        ({"airmode_disabled": "да", "vibration": "низкие", "flight_mode": "Acro", "axis": "yaw", "symptom": "дрожь"}, "R-20", "L-20"),
    ]
    for facts, exp_rule, exp_leaf in cases:
        res = diagnose(facts)
        assert res["rule_id"] == exp_rule and res["leaf"] == exp_leaf, f"Failed {facts}: got {res}"
    print(f"OK: all {len(cases)} test cases passed! Total rules: {len(META_RULES) + len(RULES)}")


if __name__ == "__main__":
    if "--test" in sys.argv:
        run_tests()
    else:
        server = HTTPServer(("127.0.0.1", 8080), ExpertHandler)
        print("Сервер ЭС запущен: http://127.0.0.1:8080")
        server.serve_forever()