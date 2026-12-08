"""Сборка отчёта Lab6.docx на основе оформления Lab5.docx."""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, Twips

BASE = Path(__file__).parent
TEMPLATE = BASE.parent / "Lab5" / "Lab5.docx"
TARGET = BASE / "Lab6.docx"


# ---------------------------------------------------------------------------
# Вспомогательные функции оформления
# ---------------------------------------------------------------------------
def set_run_font(run, size: int = 14, bold: bool = False, italic: bool = False,
                 name: str = "Times New Roman") -> None:
    run.font.name = name
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic


def add_body(doc: Document, text: str, bold_prefix: str | None = None) -> None:
    p = doc.add_paragraph(style="Body Text")
    if bold_prefix and text.startswith(bold_prefix):
        r = p.add_run(bold_prefix)
        set_run_font(r, 14, bold=True)
        rest = text[len(bold_prefix):]
        if rest:
            set_run_font(p.add_run(rest), 14)
    else:
        set_run_font(p.add_run(text), 14)


def add_bullet(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="Body Text")
    p.paragraph_format.left_indent = Inches(0.25)
    p.paragraph_format.first_line_indent = Inches(0.25)
    set_run_font(p.add_run("• " + text), 14)


def add_code(doc: Document, text: str, size: float = 9.5) -> None:
    p = doc.add_paragraph(style="Body Text")
    p.paragraph_format.first_line_indent = Inches(0)
    p.paragraph_format.left_indent = Inches(0.2)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.0
    lines = text.split("\n")
    for index, line in enumerate(lines):
        run = p.add_run(line)
        set_run_font(run, size, name="Consolas")
        if index < len(lines) - 1:
            run.add_break()


def add_caption(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="Body Text")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Inches(0)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(8)
    set_run_font(p.add_run(text), 12, italic=True)


def add_picture(doc: Document, path: Path, width_in: float, caption: str) -> None:
    doc.add_picture(str(path), width=Inches(width_in))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_caption(doc, caption)


def add_dialogue(doc: Document, turns: list[tuple[str, str]]) -> None:
    for speaker, text in turns:
        p = doc.add_paragraph(style="Body Text")
        p.paragraph_format.first_line_indent = Inches(0)
        p.paragraph_format.left_indent = Inches(0.3)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.0
        label = p.add_run(speaker + ": ")
        set_run_font(label, 11, bold=True)
        body = p.add_run(text)
        set_run_font(body, 11, italic=(speaker == "Консультант"))


def add_table_caption(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="Body Text")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Inches(0)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(3)
    set_run_font(p.add_run(text), 12, italic=True)


def _set_cell_borders(cell) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "000000")
        borders.append(element)
    tcPr.append(borders)


def _shade_cell(cell, fill: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def add_table(doc: Document, headers: list[str], rows: list[list[str]],
              widths: list[int], font_size: float = 9.0,
              header_fill: str = "EFEFEF") -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False

    tblPr = table._tbl.tblPr
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(sum(widths)))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)

    tblBorders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "000000")
        tblBorders.append(element)
    tblPr.append(tblBorders)

    cell_mar = OxmlElement("w:tblCellMar")
    for side, value in (("top", "20"), ("left", "80"), ("bottom", "20"), ("right", "80")):
        element = OxmlElement(f"w:{side}")
        element.set(qn("w:w"), value)
        element.set(qn("w:type"), "dxa")
        cell_mar.append(element)
    tblPr.append(cell_mar)

    header_cells = table.rows[0].cells
    trPr = table.rows[0]._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    trPr.append(tblHeader)

    for index, (cell, text) in enumerate(zip(header_cells, headers)):
        cell.width = Twips(widths[index])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _shade_cell(cell, header_fill)
        _set_cell_borders(cell)
        p = cell.paragraphs[0]
        p.style = doc.styles["Body Text"]
        p.paragraph_format.first_line_indent = Inches(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        set_run_font(p.add_run(text), font_size, bold=True)

    for row_values in rows:
        row_cells = table.add_row().cells
        for index, (cell, text) in enumerate(zip(row_cells, row_values)):
            cell.width = Twips(widths[index])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _set_cell_borders(cell)
            p = cell.paragraphs[0]
            p.style = doc.styles["Body Text"]
            p.paragraph_format.first_line_indent = Inches(0)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            set_run_font(p.add_run(text), font_size)


def add_toc_field(doc: Document) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)

    run = p.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run._r.append(fld_begin)

    run = p.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = ' TOC \\o "1-3" \\h \\z \\u '
    run._r.append(instr)

    run = p.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    run._r.append(fld_sep)

    placeholder = p.add_run(
        "Содержание будет построено автоматически при открытии документа "
        "в Word. Если этого не произошло, нажмите Ctrl+A и F9."
    )
    set_run_font(placeholder, 12, italic=True)

    run = p.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_end)


def enable_field_update(doc: Document) -> None:
    settings = doc.settings.element
    for existing in settings.findall(qn("w:updateFields")):
        settings.remove(existing)
    update = OxmlElement("w:updateFields")
    update.set(qn("w:val"), "true")
    settings.append(update)


# ---------------------------------------------------------------------------
# Сборка документа
# ---------------------------------------------------------------------------
def build() -> Path:
    shutil.copyfile(TEMPLATE, TARGET)
    doc = Document(TARGET)
    body = doc.element.body

    # Титульный лист: меняем номер и название работы.
    title_paragraph = doc.paragraphs[7]
    title_paragraph.runs[0].text = "Отчёт по лабораторной работе №6 «Диалоговая система»"

    # Подзаголовок с предметной областью.
    subtitle = doc.add_paragraph(style="Normal")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_before = Pt(0)
    subtitle.paragraph_format.space_after = Pt(0)
    set_run_font(
        subtitle.add_run("Предметная область: настройка PID-регуляторов мультикоптера PX4"),
        12, italic=True,
    )
    title_paragraph._p.addnext(subtitle._p)

    # Удаляем старое содержимое Lab5, сохраняя титульный лист и sectPr.
    # Начало старого содержания — элемент sdt с оглавлением.
    children = list(body)
    start = next(
        index for index, child in enumerate(children)
        if child.tag == qn("w:sdt")
    )
    for child in children[start:-1]:
        body.remove(child)

    # Содержание.
    doc.add_page_break()
    toc_title = doc.add_paragraph(style="Normal")
    toc_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    toc_title.paragraph_format.space_before = Pt(0)
    toc_title.paragraph_format.space_after = Pt(12)
    set_run_font(toc_title.add_run("Содержание"), 18, bold=True)
    add_toc_field(doc)
    doc.add_page_break()
    enable_field_update(doc)

    # ------------------------------------------------------------------
    # 1. Введение
    # ------------------------------------------------------------------
    doc.add_heading("Введение", level=1)
    add_body(doc,
        "Диалоговая система — это программа, которая ведёт с пользователем связную "
        "беседу: учитывает предыдущие реплики, задаёт уточняющие вопросы, замечает "
        "исправления и возвращается к текущей задаче после отвлечения. В отличие от "
        "анкеты или однократного запроса к экспертной системе, диалоговая система "
        "поддерживает состояние разговора и строит ответ с учётом уже известных фактов."
    )
    add_body(doc,
        "Цель работы — разработать диалоговую систему консультации по настройке "
        "PID-регуляторов мультикоптера PX4. Система должна собрать наблюдения "
        "пользователя, проверить безопасность настройки и выдать обоснованную "
        "рекомендацию либо отказ, если предусловия не выполнены."
    )
    add_body(doc, "Задачи работы:")
    add_bullet(doc, "формализовать предметную область и повторно использовать знания Lab3–Lab5;")
    add_bullet(doc, "спроектировать состояние диалога и механизм извлечения слотов из свободного текста;")
    add_bullet(doc, "реализовать уточнения, исправления, ответы на вопросы по теме и возврат после off-topic;")
    add_bullet(doc, "подготовить демонстрационные сценарии для обычного разговора, неоднозначности и ухода от темы;")
    add_bullet(doc, "покрыть базу знаний и движок автоматическими проверками;")
    add_bullet(doc, "оформить отчёт и инструкцию по запуску.")
    add_body(doc,
        "В качестве основного выбран детерминированный подход: правила, слоты и шаблоны "
        "хранятся в JSON, а движок написан на стандартной библиотеке Python. Такой вариант "
        "воспроизводим, не требует ключей API и позволяет на экзамене показать, почему "
        "система задала именно этот вопрос и выдала именно эту рекомендацию. Дополнительно "
        "подготовлен промпт для LLM-варианта (файл llm_prompt.md), но он не используется "
        "основным движком."
    )
    add_body(doc,
        "Тематика связана с предыдущими работами: Lab3 дала паспорта знаний K-01…K-10 и "
        "продукционные правила, Lab4 — И/ИЛИ-граф альтернатив, Lab5 — нечёткую модель "
        "подбора MC_ROLLRATE_P. В Lab6 эти знания превращены в сценарий разговора."
    )

    # ------------------------------------------------------------------
    # 2. Постановка задачи
    # ------------------------------------------------------------------
    doc.add_heading("Постановка задачи", level=1)
    add_body(doc,
        "Пользователь — оператор БПЛА или инженер, который настраивает мультикоптер в "
        "QGroundControl и умеет менять параметры, но не всегда понимает, какой именно "
        "коэффициент отвечает за наблюдаемое поведение. Система должна не заменить "
        "инженера, а провести его по безопасной последовательности: собрать симптомы, "
        "проверить предусловия, предложить один следующий шаг и объяснить основание."
    )
    add_body(doc,
        "Вход системы — свободный текст на русском языке. Пользователь может ответить "
        "кратко («крен», «в Acro», «вибрации низкие») или сразу сообщить несколько фактов "
        "в одной реплике. Выход — уточняющий вопрос, ответ на вопрос по предметной области, "
        "отказ от настройки или рекомендация с параметром, величиной изменения и способом "
        "проверки."
    )

    add_table_caption(doc, "Таблица 1. Требования задания и их реализация")
    add_table(doc,
        ["Требование", "Реализация в Lab6"],
        [
            ["Знания предметной области", "knowledge.json: лексикон, слоты, правила безопасности, диагностические правила, FAQ, глоссарий"],
            ["Учёт предыдущих реплик", "слоты диалога, symptoms, awaiting, pending_slot, история реплик"],
            ["Уточнение непонятного ответа", "флаги ambiguous_axis, unknown_symptom, unknown_vibration, unknown_confidence и до двух попыток уточнения"],
            ["Возврат к теме после отвлечения", "off-topic перехватывается, текущий вопрос сохраняется в pending_slot и повторяется"],
            ["Связный диалог больше 10 реплик", "сценарий N1: 8 реплик пользователя и 26 предложений консультанта"],
            ["Демонстрация преподавателю", "7 сценариев, CLI --interactive, стенограмма demo_dialogue.txt, автоматические проверки"],
        ],
        [2500, 7136], font_size=9.0,
    )

    add_body(doc, "Границы применения системы:")
    add_bullet(doc, "рассматривается настройка Rate Controller и Attitude Controller PX4, прежде всего по осям roll и pitch;")
    add_bullet(doc, "система не читает логи полёта и не вычисляет спектры: наблюдения вводит пользователь;")
    add_bullet(doc, "вибрации и уверенность задаются качественно (низкие/средние/высокие, высокая/низкая);")
    add_bullet(doc, "рекомендация не заменяет повторный безопасный полёт и проверку лога;")
    add_bullet(doc, "вопросы вне темы PID не поддерживаются: система явно сообщает об ограничении.")

    # ------------------------------------------------------------------
    # 3. База знаний
    # ------------------------------------------------------------------
    doc.add_heading("База знаний", level=1)
    add_body(doc,
        "База знаний вынесена в knowledge.json и отделена от программной логики. "
        "Это позволяет менять формулировки вопросов, добавлять симптомы и правила без "
        "правки движка. При загрузке выполняется валидация: проверяются обязательные "
        "секции, типы слотов, наличие вопросов, шаблонов и корректность правил."
    )

    add_table_caption(doc, "Таблица 2. Секции knowledge.json")
    add_table(doc,
        ["Секция", "Назначение"],
        [
            ["meta", "порядок слотов, приоритет симптомов, подписи осей, режимов, вибраций и уверенности"],
            ["lexicon", "синонимы и регулярные фрагменты для осей, симптомов, режимов, полярности, уверенности, off-topic"],
            ["slots", "вопрос, уточнение и объяснение для каждого слота"],
            ["templates", "готовые шаблоны приветствия, подтверждения, уточнения, отказа, рекомендации, возврата к теме"],
            ["safety_rules", "запреты и предупреждения, которые проверяются до диагностики"],
            ["diagnosis_rules", "правила выбора параметра и действия по оси и симптому"],
            ["faq", "ответы на типовые вопросы по PID, Acro, вибрациям и Autotune"],
            ["glossary, sources", "глоссарий и список источников"],
        ],
        [1900, 7736], font_size=9.0,
    )

    add_body(doc,
        "Диалог описывается восемью слотами. Порядок задан в meta.slot_order: сначала "
        "ось и симптом, затем режим и вибрации, потом предусловия и уверенность. "
        "Такой порядок не случаен: параметр зависит от оси, а решение о безопасности — "
        "от режима и вибраций."
    )
    add_table_caption(doc, "Таблица 3. Слоты диалога")
    add_table(doc,
        ["Слот", "Тип", "Смысл и типичный вопрос"],
        [
            ["axis", "choice", "ось: крен, тангаж или рыскание"],
            ["symptom", "choice", "дрожь, медленная реакция, перерегулирование, дёрганость моторов, раскачивание, дрейф в Acro"],
            ["flight_mode", "choice", "Acro, Stabilized или Position"],
            ["vibration", "choice", "низкие, средние или высокие вибрации"],
            ["airmode_disabled", "yes/no", "отключён ли MC_AIRMODE перед настройкой"],
            ["thrust_curve", "yes/no", "установлен ли Thrust Curve (THR_MDL_FAC)"],
            ["rate_tuned", "yes/no", "настроен ли Rate Controller по нужной оси"],
            ["confidence", "choice", "высокая или низкая уверенность в наблюдениях"],
        ],
        [1900, 900, 6836], font_size=9.0,
    )

    add_body(doc,
        "Лексикон хранит не только точные слова, но и основы слов и регулярные фрагменты. "
        "Например, для оси крена используются «крен», «крену», «крена», «по крену», "
        "«roll», «rollrate»; для высокой частоты — «дрож», «высокочастот», «вибрац», "
        "«тряс», «трепых», «мелк.*колеб». Для off-topic заданы «погода», «анекдот», "
        "«футбол», «кино», «политик», «новости» и другие маркеры, но если в тексте есть "
        "маркер предметной области (PID, MC_, Acro, мотор, крен, вибрации, лог), "
        "система не считает реплику отвлечением."
    )
    add_body(doc,
        "Полярность распознаётся отдельно: «да», «ага», «конечно», «верно» дают yes; "
        "«нет», «неверно», «не установлен» — no; «не знаю», «не уверен», «затрудняюсь» — "
        "unknown. Для предусловий добавлены специальные формулировки: «Airmode не отключён» "
        "даёт no, «Airmode отключён» — yes, «Thrust Curve не настроен» — no."
    )

    add_body(doc,
        "Правила безопасности проверяются раньше диагностических. Если предусловие не "
        "выполнено, система не предлагает менять PID, а объясняет, что сделать сначала. "
        "Это принципиально: настройка P на неотключённом MC_AIRMODE или при высоких "
        "вибрациях даёт невоспроизводимый результат."
    )
    add_table_caption(doc, "Таблица 4. Правила безопасности")
    add_table(doc,
        ["ID", "Условие", "Действие"],
        [
            ["S-01", "MC_AIRMODE не отключён или статус неизвестен", "отключить MC_AIRMODE (0), выполнить повторный тест, только потом менять PID"],
            ["S-02", "Thrust Curve не установлен или статус неизвестен", "настроить THR_MDL_FAC (около 0.3 для PWM ESC, около 1 для RPM-based ESC)"],
            ["S-03", "Rate Controller по roll/pitch не настроен", "сначала настроить внутренний контур P → D → I"],
            ["S-04", "Высокие вибрации", "проверить балансировку, крепление контроллера и gyro-фильтры"],
        ],
        [900, 3100, 5636], font_size=9.0,
    )

    add_body(doc,
        "Диагностические правила выбирают параметр по оси и ведущему симптому. "
        "Для дрожи по крену или тангажу P уменьшают на 20–30%; для медленной реакции — "
        "увеличивают шагами по 10%; для дёрганости моторов и перегрева уменьшают D; "
        "для перерегулирования D увеличивают; для медленных колебаний уменьшают I; "
        "для дрейфа в Acro I увеличивают. По рысканию P уменьшают, а D обычно не трогают."
    )
    add_table_caption(doc, "Таблица 5. Группы диагностических правил")
    add_table(doc,
        ["Правила", "Симптом и ось", "Параметр и действие"],
        [
            ["D-01…D-04", "одновременно дрожь и медленная реакция", "конфликт: при высоких вибрациях сначала устранить вибрации; при низких/средних — разделить симптомы"],
            ["D-05…D-07", "высокочастотные колебания", "уменьшить MC_ROLLRATE_P / MC_PITCHRATE_P / MC_YAWRATE_P на 20–30%"],
            ["D-08…D-09", "медленная реакция", "увеличивать MC_ROLLRATE_P / MC_PITCHRATE_P шагами по 10%"],
            ["D-10…D-11", "дёрганость моторов, треск, перегрев", "уменьшить MC_ROLLRATE_D / MC_PITCHRATE_D на 10–20%"],
            ["D-12…D-13", "перерегулирование", "увеличивать MC_ROLLRATE_D / MC_PITCHRATE_D шагами по 10%"],
            ["D-14", "медленные колебания (раскачивание)", "уменьшить MC_ROLLRATE_I и MC_PITCHRATE_I на 10–20%"],
            ["D-15", "дрейф в Acro", "увеличивать MC_ROLLRATE_I и MC_PITCHRATE_I шагами по 10–20%"],
        ],
        [1500, 3100, 5036], font_size=9.0,
    )
    add_body(doc,
        "В базе 15 диагностических правил. У правил D-05, D-06, D-08 и D-09 есть вложенное "
        "исключение unless: правило для дрожи не срабатывает, если одновременно наблюдается "
        "медленная реакция, и наоборот. Поэтому конфликт не маскируется одной рекомендацией, "
        "а обрабатывается отдельными правилами D-01…D-04."
    )
    add_body(doc,
        "FAQ содержит 11 тем: MC_ROLLRATE_P, MC_PITCHRATE_P, MC_ROLLRATE_D, MC_ROLLRATE_I, "
        "MC_AIRMODE, Thrust Curve, Acro, Autotune, Rate Controller, вибрации и общий принцип "
        "PID. FAQ срабатывает только на вопрос: если пользователь отвечает «В Acro», это "
        "не должно превращаться в запрос «Что такое Acro?». Поэтому проверяется наличие "
        "вопросительного знака или вопросительного слова в начале реплики."
    )
    add_body(doc,
        "Шаблоны отделяют форму от содержания. Например, ack подставляет список принятых "
        "фактов, ack_low используется при низкой уверенности («Принял предварительно»), "
        "offtopic напоминает границы компетенции, return возвращает к отложенному вопросу, "
        "recommendation собирает вступление, действие, caveat и шаг проверки."
    )

    # ------------------------------------------------------------------
    # 4. Архитектура и алгоритм
    # ------------------------------------------------------------------
    doc.add_heading("Архитектура и алгоритм диалога", level=1)
    add_body(doc,
        "Система построена как конечный автомат с контекстом. База знаний отвечает за "
        "содержание, движок — за порядок вопросов и интерпретацию ответов, а сценарии и "
        "тесты — за воспроизводимую проверку. На рисунке 1 показаны основные компоненты."
    )
    add_picture(doc, BASE / "dialogue_architecture.png", 6.5,
                "Рис. 1. Архитектура диалоговой системы.")

    add_body(doc, "Обработка одной реплики состоит из следующих шагов:")
    add_bullet(doc, "нормализация: нижний регистр, замена ё на е, удаление пунктуации, сжатие пробелов;")
    add_bullet(doc, "проверка специальных команд: сброс, помощь, благодарность, прощание;")
    add_bullet(doc, "обработка возврата к теме, исправлений, FAQ, вопроса «почему» и off-topic;")
    add_bullet(doc, "извлечение слотов из текущего вопроса и из свободного текста;")
    add_bullet(doc, "фиксация фактов в контексте и обработка флагов неоднозначности;")
    add_bullet(doc, "переход к следующему вопросу, сводке или финальному выводу.")
    add_body(doc,
        "Состояние диалога хранится в полях slots, symptoms, awaiting, pending_slot, "
        "clarify_count, stage, history и route. Поле awaiting показывает, какой вопрос "
        "сейчас задан; pending_slot запоминает вопрос, отложенный из-за off-topic; "
        "clarify_count ограничивает число попыток уточнения; route фиксирует маршрут "
        "для тестов и стенограммы."
    )

    add_body(doc,
        "Уточнение работает в два шага. Если ответ не распознан или содержит несколько "
        "осей одновременно, система задаёт уточняющий вопрос. Если и вторая попытка "
        "не дала значения, слот фиксируется как «неизвестно», и диалог продолжается. "
        "Это лучше бесконечного переспроса: пользователь может не знать ответа, а "
        "система обязана работать с неполными данными."
    )
    add_body(doc,
        "Исправление распознаётся по словам «перепутал», «ошибся», «на самом деле», "
        "«точнее», «я имел в виду». В конструкции «не X, а Y» предпочтение отдаётся "
        "части после «а». После исправления система не начинает диалог заново, а "
        "пересчитывает зависимые поля и продолжает с текущего места. Например, "
        "исправление оси с крена на тангаж меняет параметр с MC_ROLLRATE_P на "
        "MC_PITCHRATE_P."
    )
    add_body(doc,
        "Off-topic обрабатывается мягко: система сообщает, что консультирует только по "
        "PID PX4, и повторяет текущий вопрос. Если отвлечение повторяется, формулировка "
        "становится настойчивее. Вопрос сохраняется в pending_slot, поэтому после фразы "
        "«давай вернёмся к делу» диалог продолжается с того же места, а не с начала."
    )

    add_body(doc,
        "Финальный вывод сначала проверяет safety_rules. Отказы имеют приоритет и "
        "сортируются по полю priority. Если отказов нет, выбираются диагностические "
        "правила, подходящие по оси и симптому; вложенное unless отсекает конфликтующие "
        "правила; рекомендации дедуплицируются по имени параметра. При конфликте "
        "симптомов добавляется пояснение со ссылкой на нечёткую модель Lab5: при "
        "одновременной высокой выраженности дрожи и медлительности P не меняют, а "
        "сначала устраняют вибрации и шум."
    )
    add_body(doc,
        "Если рекомендаций нет, система не выдумывает параметр, а предлагает уточнить "
        "симптом и ось или запустить Autotune. При низкой уверенности добавляется "
        "caveat: начать с минимального шага около 10% и проверить лог. При неизвестных "
        "предусловиях рекомендация помечается как предварительная."
    )

    add_picture(doc, BASE / "dialogue_flow.png", 5.2,
                "Рис. 2. Маршрут обработки реплики и возвраты в диалоге.")

    add_body(doc,
        "Пример маршрута обычного диалога N1: start → ask:axis → ask:flight_mode → "
        "ask:vibration → ask:airmode_disabled → ask:thrust_curve → ask:rate_tuned → "
        "ask:confidence → confirm → confirm:yes → recommend. Маршрут сохраняется в "
        "стенограмме и проверяется в сценариях, поэтому регрессии в порядке вопросов "
        "видны автоматически."
    )

    # ------------------------------------------------------------------
    # 5. Реализация
    # ------------------------------------------------------------------
    doc.add_heading("Реализация", level=1)
    add_body(doc, "Структура проекта:")
    add_code(doc,
        "Lab6/\n"
        "├── knowledge.json            # лексикон, слоты, шаблоны, правила, FAQ\n"
        "├── dialogue.py               # движок диалога, CLI, прогон сценариев\n"
        "├── scenarios.json            # 7 демонстрационных диалогов\n"
        "├── tests.py                  # 20 модульных проверок\n"
        "├── demo_dialogue.txt         # полная стенограмма сценариев\n"
        "├── draw_scheme.py            # схемы архитектуры и маршрута\n"
        "├── dialogue_architecture.png\n"
        "├── dialogue_flow.png\n"
        "├── llm_prompt.md             # дополнительный LLM-вариант\n"
        "└── Lab6.docx                 # отчёт"
    )
    add_body(doc,
        "Нормализация приводит текст к единому виду. Она сохраняет дефисы и подчёркивания, "
        "потому что в предметной области важны имена параметров вида MC_ROLLRATE_P."
    )
    add_code(doc,
        "def normalize(text: str) -> str:\n"
        "    text = text.lower().replace(\"ё\", \"е\")\n"
        "    text = re.sub(r\"[^a-zа-я0-9_.\\-\\s]+\", \" \", text)\n"
        "    return re.sub(r\"\\s+\", \" \", text).strip()"
    )
    add_body(doc,
        "Разбор реплики сначала учитывает текущий вопрос awaiting, а затем свободно "
        "извлекает дополнительные факты. Поэтому фраза «крен дрожит в Acro» может "
        "заполнить сразу три слота, даже если система спросила только про ось."
    )
    add_code(doc,
        "if awaiting == \"axis\":\n"
        "    if len(axes) == 1:\n"
        "        updates[\"axis\"] = axes[0]\n"
        "    elif len(axes) > 1:\n"
        "        flags.add(\"ambiguous_axis\")\n"
        "elif awaiting == \"symptom\":\n"
        "    if symptoms:\n"
        "        updates[\"symptoms\"] = symptoms\n"
        "    elif vague or polarity == \"unknown\":\n"
        "        flags.add(\"unknown_symptom\")"
    )
    add_body(doc,
        "Условия правил поддерживают симптомы, ось, режим, вибрации, предусловия и "
        "вложенное unless. Функция condition рекурсивно проверяет вложенный словарь, "
        "поэтому конфликтующие правила не требуют отдельного кода."
    )
    add_code(doc,
        "def condition(self, cond, slots, symptoms):\n"
        "    for key, value in cond.items():\n"
        "        if key == \"symptoms_any\" and not set(value) & set(symptoms):\n"
        "            return False\n"
        "        if key == \"symptoms_all\" and not set(value) <= set(symptoms):\n"
        "            return False\n"
        "        if key == \"unless\" and self.condition(value, slots, symptoms):\n"
        "            return False\n"
        "        if key == \"axis\" and slots.get(\"axis\") not in value:\n"
        "            return False\n"
        "    return True"
    )
    add_body(doc,
        "Финальный вывод разделяет отказы и предупреждения, выбирает диагностические "
        "правила и собирает текст по шаблону. В стенограмму попадают основания: ID "
        "правила, источник и действие. Это позволяет ответить на вопрос «почему?»."
    )
    add_code(doc,
        "refusals = [r for r in safety if r[\"type\"] == \"refusal\"]\n"
        "if refusals:\n"
        "    text = templates[\"refusal\"].format(\n"
        "        reasons=\"; \".join(r[\"action\"] for r in refusals))\n"
        "else:\n"
        "    actions = [r[\"action\"] for r in recommendations]\n"
        "    text = templates[\"recommendation\"].format(...)"
    )
    add_body(doc, "Команды запуска и проверки:")
    add_code(doc,
        "python dialogue.py --list\n"
        "python dialogue.py --scenario N1_normal_roll_hf\n"
        "python dialogue.py --interactive\n"
        "python dialogue.py --demo --out demo_dialogue.txt\n"
        "python -m unittest tests -v\n"
        "python draw_scheme.py"
    )
    add_body(doc,
        "Сценарии хранятся в scenarios.json и содержат не только реплики, но и ожидания: "
        "минимальное число ходов, обязательные фрагменты ответа, шаги маршрута, значения "
        "слотов и тип финального результата. Функция check_scenario прогоняет диалог и "
        "возвращает список несоответствий; CLI завершается с кодом 1, если хотя бы один "
        "сценарий не прошёл."
    )

    # ------------------------------------------------------------------
    # 6. Сценарии
    # ------------------------------------------------------------------
    doc.add_heading("Демонстрационные сценарии", level=1)
    add_body(doc,
        "Подготовлены семь сценариев. Они покрывают требования задания: обычный разговор, "
        "неоднозначный ответ, уход от темы с возвратом, а также дополнительные случаи — "
        "исправление, отказ по безопасности, вопрос по предметной области и конфликт "
        "симптомов."
    )
    add_table_caption(doc, "Таблица 6. Демонстрационные сценарии Lab6")
    add_table(doc,
        ["ID", "Что проверяется", "Ожидаемый итог"],
        [
            ["N1", "обычный разговор: дрожь по крену, все предусловия выполнены", "уменьшить MC_ROLLRATE_P на 20–30%"],
            ["N2", "неоднозначные ответы: «что-то странно», «наверное, по крену»", "уточнение оси, предварительная рекомендация при низкой уверенности"],
            ["N3", "уход от темы: вопрос о погоде и возврат к делу", "напоминание о границах, возврат к вопросу о симптоме, затем рекомендация"],
            ["N4", "исправление ранее названной оси", "пересчёт с MC_ROLLRATE_P на MC_PITCHRATE_P"],
            ["N5", "не выполнено предусловие MC_AIRMODE", "отказ от изменения PID и требование сначала отключить MC_AIRMODE"],
            ["N6", "вопрос «Что такое MC_ROLLRATE_P?» и продолжение диалога", "ответ FAQ, затем обычный сбор данных и рекомендация"],
            ["N7", "конфликт: одновременно дрожь и медленная реакция при высоких вибрациях", "сначала устранить вибрации, P не менять, ссылка на Lab5"],
        ],
        [900, 4800, 3936], font_size=8.8,
    )

    add_body(doc,
        "Ниже приведён полный диалог N1. Это обычный разговор из 8 реплик пользователя; "
        "консультант произносит 26 предложений, что превышает требование «больше 10 фраз»."
    )
    add_dialogue(doc, [
        ("Консультант", "Здравствуйте! Я консультант по настройке PID в PX4. На какой оси проявляется проблема: крен (roll), тангаж (pitch) или рыскание (yaw)?"),
        ("Пользователь", "Здравствуйте! Помогите с настройкой: крен дрожит на высоких оборотах."),
        ("Консультант", "Здравствуйте! Принял: ось — крен (roll), симптом — высокочастотные колебания (дрожь). В каком режиме полёта вы наблюдаете проблему: Acro, Stabilized или Position?"),
        ("Пользователь", "В Acro, в стабилизации почти не заметно."),
        ("Консультант", "Принял: режим — Acro. Какой уровень вибраций по логам или по ощущениям: низкий, средний или высокий?"),
        ("Пользователь", "Вибрации низкие, по логам чисто."),
        ("Консультант", "Принял: вибрации — низкие. Перед настройкой отключён MC_AIRMODE (параметр равен 0)? Это обязательное предусловие."),
        ("Пользователь", "Да, MC_AIRMODE отключён."),
        ("Консультант", "Принял: MC_AIRMODE отключён. Установлен Thrust Curve (THR_MDL_FAC: около 0.3 для PWM ESC или 1 для RPM-based ESC)?"),
        ("Пользователь", "Да, Thrust Curve установлен."),
        ("Консультант", "Принял: Thrust Curve установлен. Rate Controller по этой оси уже настроен (P → D → I), прежде чем менять Attitude Controller?"),
        ("Пользователь", "Да, Rate Controller настроен."),
        ("Консультант", "Принял: Rate Controller настроен. Насколько вы уверены в наблюдениях: высокая или низкая уверенность?"),
        ("Пользователь", "Уверен, наблюдал несколько полётов."),
        ("Консультант", "Принял: уверенность — высокая. Проверим, что я записал: ось — крен (roll), симптом — высокочастотные колебания (дрожь), режим — Acro, вибрации — низкие, MC_AIRMODE отключён, Thrust Curve установлен, Rate Controller настроен, уверенность — высокая. Всё верно?"),
        ("Пользователь", "Да, всё верно."),
        ("Консультант", "По вашим ответам: ось — крен (roll), симптом — высокочастотные колебания (дрожь), режим — Acro, вибрации — низкие, MC_AIRMODE отключён, Thrust Curve установлен, Rate Controller настроен, уверенность — высокая. Рекомендация: уменьшите MC_ROLLRATE_P на 20–30% и повторите тест в Acro. После изменения параметра выполните короткий тест в Acro и сравните лог: реакция должна стать быстрее без дрожи и перерегулирования. Готово. Если хотите, спросите «почему» — объясню основание, или назовите новое наблюдение, и я пересчитаю рекомендацию."),
    ])

    add_body(doc,
        "В сценарии N2 пользователь не уверен в наблюдениях. Система не подставляет "
        "значение молча: сначала уточняет ось, затем принимает ответ предварительно и "
        "в финале добавляет caveat о минимальном шаге."
    )
    add_dialogue(doc, [
        ("Пользователь", "Привет! Что-то аппарат ведёт себя странно, не пойму."),
        ("Консультант", "Здравствуйте! Не совсем понял ось. Скажите «крен», «тангаж» или «рыскание» — можно своими словами."),
        ("Пользователь", "Наверное, по крену, но не уверен."),
        ("Консультант", "Принял предварительно: ось — крен (roll), уверенность — низкая. Что именно происходит: дрожь/высокочастотные колебания, медленная реакция, перерегулирование, дёрганость моторов, медленное раскачивание или дрейф в Acro?"),
        ("Пользователь", "Кажется, дрожит, но могу ошибаться."),
        ("Консультант", "Принял предварительно: симптом — высокочастотные колебания (дрожь). В каком режиме полёта вы наблюдаете проблему: Acro, Stabilized или Position?"),
    ])
    add_body(doc,
        "Финальный ответ N2 содержит рекомендацию MC_ROLLRATE_P и предупреждение: "
        "«Уверенность низкая, поэтому начните с минимального шага (около 10%) и проверьте "
        "лог перед следующим изменением»."
    )

    add_body(doc, "Сценарий N3 показывает уход от темы и возврат:")
    add_dialogue(doc, [
        ("Пользователь", "Здравствуйте, проблема по крену."),
        ("Консультант", "Здравствуйте! Принял: ось — крен (roll). Что именно происходит: дрожь/высокочастотные колебания, медленная реакция, перерегулирование, дёрганость моторов, медленное раскачивание или дрейф в Acro?"),
        ("Пользователь", "Кстати, какая сегодня погода в Саратове?"),
        ("Консультант", "Это выходит за рамки настройки PID PX4: я консультирую только по Rate/Attitude контроллерам и предусловиям настройки. Что именно происходит: дрожь/высокочастотные колебания, медленная реакция, перерегулирование, дёрганость моторов, медленное раскачивание или дрейф в Acro?"),
        ("Пользователь", "Давай вернёмся к делу."),
        ("Консультант", "Возвращаемся к вопросу. Что именно происходит: дрожь/высокочастотные колебания, медленная реакция, перерегулирование, дёрганость моторов, медленное раскачивание или дрейф в Acro?"),
    ])

    add_body(doc, "Сценарий N4 демонстрирует исправление уже названной оси:")
    add_dialogue(doc, [
        ("Пользователь", "Проблема по крену, дрожит."),
        ("Консультант", "Принял: ось — крен (roll), симптом — высокочастотные колебания (дрожь). В каком режиме полёта вы наблюдаете проблему: Acro, Stabilized или Position?"),
        ("Пользователь", "Нет, я перепутал: проблема по тангажу."),
        ("Консультант", "Понял, исправляю ось на «тангаж (pitch)». Какой уровень вибраций по логам или по ощущениям: низкий, средний или высокий?"),
    ])
    add_body(doc,
        "В финале N4 система рекомендует уже MC_PITCHRATE_P, а не MC_ROLLRATE_P. "
        "Это проверяется в тесте test_correction_replaces_axis."
    )

    add_body(doc, "Сценарий N5 — отказ по безопасности:")
    add_dialogue(doc, [
        ("Пользователь", "Airmode не отключён."),
        ("Консультант", "Принял: MC_AIRMODE не отключён. Установлен Thrust Curve (THR_MDL_FAC: около 0.3 для PWM ESC или 1 для RPM-based ESC)?"),
        ("Пользователь", "Да."),
        ("Консультант", "Пока не могу рекомендовать изменение PID: отключите MC_AIRMODE (установите 0), выполните повторный тест и только потом меняйте PID. После этого возвращайтесь — продолжим с того же места."),
    ])

    add_body(doc, "Сценарий N6 — вопрос по предметной области:")
    add_dialogue(doc, [
        ("Пользователь", "Что такое MC_ROLLRATE_P?"),
        ("Консультант", "MC_ROLLRATE_P — пропорциональный коэффициент внутреннего Rate Controller по крену. Он определяет, насколько сильно моторы реагируют на рассогласование угловой скорости: слишком высокий P даёт высокочастотную дрожь, слишком низкий — вялую реакцию. Меняют его малыми шагами и проверяют в Acro. На какой оси проявляется проблема: крен (roll), тангаж (pitch) или рыскание (yaw)?"),
        ("Пользователь", "Понял. Проблема по крену, дрожит."),
        ("Консультант", "Принял: ось — крен (roll), симптом — высокочастотные колебания (дрожь). В каком режиме полёта вы наблюдаете проблему: Acro, Stabilized или Position?"),
    ])

    add_body(doc, "Сценарий N7 — конфликт симптомов при высоких вибрациях:")
    add_dialogue(doc, [
        ("Пользователь", "По крену одновременно дрожит и медленно реагирует."),
        ("Консультант", "Принял: ось — крен (roll), симптом — высокочастотные колебания (дрожь), медленная реакция на стик. В каком режиме полёта вы наблюдаете проблему: Acro, Stabilized или Position?"),
        ("Пользователь", "Вибрации высокие."),
        ("Консультант", "Принял: вибрации — высокие. Перед настройкой отключён MC_AIRMODE (параметр равен 0)? Это обязательное предусловие."),
    ])
    add_body(doc,
        "В финале N7 система сначала требует устранить вибрации, затем рекомендует не "
        "менять MC_ROLLRATE_P и добавляет пояснение: «Симптомы конфликтуют: снижение P "
        "уменьшит дрожь, но усилит медлительность. По нечёткой модели Lab5 при "
        "одновременной высокой выраженности обоих признаков P не меняют, а сначала "
        "устраняют вибрации и шум»."
    )

    # ------------------------------------------------------------------
    # 7. Тестирование
    # ------------------------------------------------------------------
    doc.add_heading("Тестирование", level=1)
    add_body(doc,
        "Для проверки используются модульные тесты tests.py. Всего 20 проверок: 4 — "
        "структура и валидация базы знаний, 10 — поведение движка, 6 — сценарии и "
        "интегральные свойства."
    )
    add_table_caption(doc, "Таблица 7. Группы тестов")
    add_table(doc,
        ["Группа", "Кол-во", "Что проверяется"],
        [
            ["TestKnowledgeBase", "4", "обязательные шаблоны, порядок слотов, нормализация, лексикон, отказ при неверном типе слота и отсутствующем шаблоне"],
            ["TestDialogueEngine", "10", "приветствие, извлечение нескольких слотов, уточнение, неизвестный симптом, off-topic и возврат, исправление, FAQ, сброс, «почему», «помощь»"],
            ["TestScenarios", "6", "все 7 сценариев, длина N1 больше 10 предложений, параметр N1, отказ N5, конфликт N7, возврат N3"],
        ],
        [2100, 900, 6636], font_size=9.0,
    )
    add_body(doc,
        "Дополнительно CLI проверяет сценарии при каждом запуске: для каждого диалога "
        "выводится «ПРОВЕРКА: OK» или список несоответствий. Код возврата равен 0 только "
        "при успешном прохождении всех сценариев. Стенограмма demo_dialogue.txt "
        "формируется командой --demo."
    )
    add_body(doc, "Результат выполнения:")
    add_code(doc,
        "python -m unittest tests -v\n"
        "...\n"
        "Ran 20 tests in 0.08s\n"
        "OK\n\n"
        "python dialogue.py\n"
        "...\n"
        "Стенограмма сохранена: demo_dialogue.txt\n"
        "exit=0"
    )
    add_body(doc,
        "Проверяемые свойства важны для задания: система не просто отвечает, а "
        "демонстрирует память контекста (N1, N4), уточнение (N2), возврат после "
        "отвлечения (N3), отказ (N5), ответ на вопрос по теме (N6) и обработку "
        "противоречивых данных (N7)."
    )
    add_body(doc,
        "Ограничение тестов: они проверяют сценарии и структуру, но не качество "
        "формулировок на всём множестве русских ответов. Лексикон покрывает типичные "
        "варианты, однако редкая фраза может потребовать уточнения. Это осознанный "
        "компромисс детерминированного подхода."
    )

    # ------------------------------------------------------------------
    # 8. Рефлексия
    # ------------------------------------------------------------------
    doc.add_heading("Рефлексия", level=1)
    add_body(doc,
        "Главное достоинство работы — разделение знаний и логики. knowledge.json можно "
        "читать и править без программирования, а dialogue.py остаётся небольшим и "
        "предсказуемым. Сценарии фиксируют ожидаемое поведение, поэтому изменение "
        "лексикона или порядка слотов сразу показывает регрессию."
    )
    add_body(doc,
        "Самым сложным оказалось не написание правил, а разрешение неоднозначности "
        "русского текста. Одна и та же фраза может содержать симптом, режим и оценку "
        "вибраций; слово «высоких» в «высоких оборотах» не должно означать высокие "
        "вибрации; ответ «В Acro» не должен восприниматься как вопрос «Что такое Acro?». "
        "Пришлось ввести контекстные ограничения: вибрации извлекаются свободно только "
        "при словах «вибрац», «вибро», «тряс», «шум», «лог», а FAQ срабатывает только "
        "на вопрос."
    )
    add_body(doc,
        "Второй сложный момент — счётчик уточнений. Если сбрасывать его при каждом "
        "уточнении, система может переспрашивать бесконечно. Решение: счётчик хранится "
        "по слоту и очищается только после успешного разбора; после второй неудачи "
        "слот фиксируется как «неизвестно»."
    )
    add_body(doc,
        "Третий момент — конфликт правил. Простое правило «дрожь → уменьшить P» и "
        "правило «медленная реакция → увеличить P» одновременно дают противоречие. "
        "Вложенное unless и отдельные правила D-01…D-04 позволили не выбирать один "
        "совет наугад, а честно сообщить о конфликте и предложить сначала устранить "
        "вибрации. Здесь особенно пригодилась нечёткая модель Lab5."
    )
    add_body(doc,
        "По сравнению с LLM-вариантом детерминированная система выигрывает в "
        "воспроизводимости и объяснимости, но проигрывает в гибкости формулировок. "
        "LLM лучше понимает свободный текст, однако может выдумать параметр и не "
        "гарантирует одинаковый ответ. Разумное развитие — гибрид: LLM извлекает "
        "слоты и переформулирует ответ, а правила безопасности и диагностики остаются "
        "детерминированными."
    )
    add_body(doc,
        "Возможные улучшения: добавить разбор логов PX4, числовую оценку вибраций, "
        "больше осей и параметров, поддержку английского языка, а также диалоговый "
        "акт-классификатор для редких формулировок. Но в рамках задания текущая "
        "система полностью решает поставленную задачу: ведёт связный диалог, "
        "уточняет, возвращается к теме и выдаёт безопасную рекомендацию."
    )

    # ------------------------------------------------------------------
    # 9. Источники
    # ------------------------------------------------------------------
    doc.add_heading("Источники", level=1)
    sources = [
        "Лабораторная работа 06 «Диалоговая система» (методические материалы курса «Интеллектуальные информационные системы и технологии»).",
        "PX4 User Guide. Multicopter PID Tuning Guide. https://docs.px4.io/main/en/config_mc/pid_tuning_guide_multicopter_basic",
        "PX4 Parameter Reference. https://docs.px4.io/main/en/advanced_config/parameter_reference",
        "Lab3/Lab3.docx — паспорта знаний K-01…K-10 и продукционные правила.",
        "Lab4/Lab4.docx — И/ИЛИ-граф поддержки решений по той же теме.",
        "Lab5/Lab5.docx — нечёткая модель подбора MC_ROLLRATE_P.",
        "Sber Developers. Prompt Engineering GigaChat: элементы промпта и рекомендации по разработке промптов.",
        "Рассел С., Норвиг П. Искусственный интеллект: современный подход. — М.: Вильямс, 2016.",
        "Jurafsky D., Martin J. H. Speech and Language Processing. — 3rd ed. (draft).",
    ]
    for source in sources:
        add_body(doc, source)

    doc.save(TARGET)
    return TARGET


if __name__ == "__main__":
    path = build()
    print(f"Сохранено: {path}")
