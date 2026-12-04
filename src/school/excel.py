"""Localized workbooks for review, publication and round-trip manual edits."""

from collections import defaultdict
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from config import digest

from .audit import SCHOOL_DAYS
from .layout import layout
from .reconciliation import SUBJECT_NAMES
from .schema import Timetable, days, fixed_times

TITLES = {
    "ru": ("Школа", "Преподаватели", "Кабинеты", "Валидация", "Сравнение", "Нагрузка", "Изменения", "Метаданные"),
    "kk": ("Мектеп", "Мұғалімдер", "Кабинеттер", "Тексеру", "Салыстыру", "Жүктеме", "Өзгерістер", "Метадеректер"),
}
EDIT_TITLE = tuple(labels[6] for labels in TITLES.values())
META_TITLE = tuple(labels[7] for labels in TITLES.values())
STATUS = {
    "ru": {"draft": "ЧЕРНОВИК", "validated": "ПРОВЕРЕНО · ОЖИДАЕТ УТВЕРЖДЕНИЯ", "approved": "УТВЕРЖДЕНО"},
    "kk": {"draft": "ЖОБА", "validated": "ТЕКСЕРІЛДІ · БЕКІТУДІ КҮТУДЕ", "approved": "БЕКІТІЛДІ"},
}
METRICS = ("AD", "B", "Z", "E", "Bn", "Zn", "F", "I", "peak", "fairness", "teacher_gaps",
           "pupil_gaps", "changes", "preferences", "comparison_blocks")
METRIC_NAMES = {
    "ru": ("Дневное отклонение AD", "Штраф за позицию B", "Пары сложных уроков Z", "Нормированный AD",
           "Нормированный B", "Нормированный Z", "Индекс F", "Целочисленный индекс I", "Дневной пик",
           "Разброс пиков классов", "Окна преподавателей", "Окна учеников", "Перемещения",
           "Штраф за пожелания", "Сопоставимые блоки"),
    "kk": ("Күндік ауытқу AD", "Сабақ реттілігінің айыбы B", "Күрделі сабақ жұптары Z", "Нормаланған AD",
           "Нормаланған B", "Нормаланған Z", "F индексі", "Бүтін I индексі", "Күндік ең жоғары жүктеме",
           "Сыныптар шыңдарының айырмасы", "Мұғалімдердің бос сабақтары", "Оқушылардың бос сабақтары",
           "Ауыстырылған блоктар", "Тілектер айыбы", "Салыстырылатын блоктар"),
}
REVIEW_NAMES = {
    "multiple_tariff_rows": ("Несколько строк тарификации", "Тарифте бірнеше жол"),
    "unallocated_profile_or_extra_hours": ("Профильные или дополнительные часы без класса", "Сыныпқа бекітілмеген бейіндік немесе қосымша сағат"),
    "missing_tariff_assignment": ("Нет строки тарификации для урока", "Сабақтың тариф жолы жоқ"),
    "profile_assignment_required": ("Требуется назначение профильного занятия", "Бейіндік сабаққа тағайындау қажет"),
    "class_tariff_hours_differ": ("Часы не совпадают с расписанием", "Сағат саны кестеге сәйкес емес"),
    "tariff_total_mismatch": ("Не сходится сумма часов в строке", "Жолдағы сағат жиыны сәйкес емес"),
    "teacher_without_class_hours": ("Строка преподавателя без часов", "Мұғалім жолында сағат жоқ"),
    "missing_subject": ("Пустое поле предмета", "Пән өрісі бос"),
    "missing_teacher": ("Пустое поле преподавателя", "Мұғалім өрісі бос"),
    "period_number": ("Номер урока в исходной сетке отсутствует или отличается", "Бастапқы кестедегі сабақ нөмірі бос немесе өзгеше"),
    "unknown_tariff_subject": ("Неизвестный предмет тарификации", "Тарифтегі белгісіз пән"),
    "unknown_timetable_subject": ("Неизвестный предмет расписания", "Кестедегі белгісіз пән"),
    "tariff_without_scheduled_course": ("Часы тарификации без урока в сетке", "Кестеде сабағы жоқ тарифтік сағаттар"),
    "unsupported_tariff_hours": ("Неподдерживаемый формат часов", "Қолдау көрсетілмейтін сағат пішімі"),
}
DAY_NAMES = {
    "ru": ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница"),
    "kk": ("Дүйсенбі", "Сейсенбі", "Сәрсенбі", "Бейсенбі", "Жұма"),
}


def append(sheet, values):
    sheet.append(list(values))
    for cell in sheet[sheet.max_row]:
        if isinstance(cell.value, str):
            cell.data_type = "s"


def sheet(workbook, name, headings, rows):
    page = workbook.create_sheet(name)
    append(page, headings)
    for row in rows:
        append(page, row)
    page.freeze_panes = "A2"
    page.auto_filter.ref = page.dimensions
    for cell in page[1]:
        cell.fill = PatternFill("solid", fgColor="12354B")
        cell.font = Font(color="FFFFFF", bold=True)
    for column_index, column in enumerate(page.columns, start=1):
        width = max((len(str(cell.value or "")) for cell in column), default=12)
        page.column_dimensions[get_column_letter(column_index)].width = min(54, max(13, width+2))
        for cell in column[1:]:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    return page


def serialize(workbook):
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def review_xlsx(report, language="ru", links=None):
    if report.get("confirmed_context"):
        return headteacher_xlsx(report, language, links)
    ru = language == "ru"
    workbook = Workbook()
    workbook.remove(workbook.active)
    sheet(workbook, "Редакции" if ru else "Нұсқалар",
          ("ID", "Лист" if ru else "Парақ", "Дата" if ru else "Күні", "Учебный год" if ru else "Оқу жылы",
           "Четверть" if ru else "Тоқсан", "Уроки" if ru else "Сабақтар", "Строка" if ru else "Жол"),
          ((x["id"], x["sheet"], x["date"], x["school_year"], x["quarter"], x["class_lessons"], x["first_row"])
           for x in report["editions"]))
    headers = ("ID", "Проблема", "Класс", "Предмет", "Уроков класса", "Часы тарификации", "Ячейки", "Детали", "Решение") if ru else (
        "ID", "Мәселе", "Сынып", "Пән", "Сынып сабақтары", "Тариф сағаттары", "Ұяшықтар", "Деректер", "Шешім")
    sheet(workbook, "Согласование" if ru else "Келісу", headers,
          ((row["id"], REVIEW_NAMES.get(row["code"], (row["code"], row["code"]))[0 if ru else 1],
            row.get("class_id"), row.get("subject"), row.get("class_hours"),
            ", ".join(map(str, row.get("tariff_hours", []))),
            "\n".join(f"{'Тарификация' if x['workbook']=='tariff' else 'Расписание'} / {x['sheet']}!{x['cell']}"
                      if ru else f"{'Тариф' if x['workbook']=='tariff' else 'Кесте'} / {x['sheet']}!{x['cell']}"
                      for x in row["sources"]) +
            ("\n" + ", ".join(row.get("affected_cells", [])) if row.get("affected_cells") else ""),
            f"{row['calculated']} / {row['declared']}" if "declared" in row else row.get("slot"), None)
           for row in report["issues"]))
    return serialize(workbook)


QUESTIONS = {
    "group_teacher_order": ("Кто ведёт группы 1 и 2?", "1 және 2-топты кім жүргізеді?"),
    "labor_teacher_split": ("Кто ведёт труд у мальчиков и девочек?", "Ұлдар мен қыздардың еңбек сабағын кім жүргізеді?"),
    "outside_class_hours": ("Какие дополнительные часы заносятся в сетку или ограничивают доступность?", "Қосымша сағаттардың қайсысы кестеге кіреді немесе қолжетімділікті шектейді?"),
    "safety_teacher": ("Кто ведёт ЗжТ/ЖК в перечисленных классах?", "Көрсетілген сыныптарда ЗжТ/ЖК пәнін кім жүргізеді?"),
    "profile_assignment_required": ("Укажите преподавателя и часы профильного занятия.", "Бейіндік сабақтың мұғалімі мен сағатын көрсетіңіз."),
    "missing_tariff_assignment": ("Укажите утверждённого преподавателя по предмету.", "Пәннің бекітілген мұғалімін көрсетіңіз."),
    "class_tariff_hours_differ": ("Сколько классных уроков и часов преподавателя утверждено?", "Сынып сабақтары мен мұғалім сағаттарының бекітілген саны қанша?"),
    "multiple_tariff_rows": ("Разделите часы между двумя записями или укажите действующую запись.", "Сағаттарды екі жазбаға бөліңіз немесе қолданылатын жазбаны көрсетіңіз."),
}


def headteacher_xlsx(report, language, links):
    ru = language == "ru"
    workbook = Workbook()
    workbook.remove(workbook.active)
    headings = ("ID", "Класс", "Предмет", "Вопрос", "Известно / варианты", "Ячейки", "Ответ", "Примечание") if ru else (
        "ID", "Сынып", "Пән", "Сұрақ", "Белгілі деректер / нұсқалар", "Ұяшықтар", "Жауап", "Ескертпе")

    def contents(question):
        refs = [f"{r['sheet']}!{r['cell']}" for r in question["sources"]]
        cls = ", ".join(question.get("classes", [])) or question.get("class_id")
        passed = question.get("hours_by_class", {})
        hours = ", ".join(f"{c}: {h}" for c, h in passed.items()) or question.get("class_hours")
        known = ([f"{'Уроки по сетке' if ru else 'Кестедегі сабақтар'} · {hours}"] if hours else [])
        known += question.get("options", [])
        key = question.get("subject", "")
        name = SUBJECT_NAMES.get(key, key) if ru else {
            "english": "Ағылшын тілі", "russian": "Орыс тілі", "informatics": "Информатика",
            "technology": "Көркем еңбек", "history": "Тарих", "law": "Құқық негіздері",
            "kazakh": "Қазақ тілі", "safety": "ЗжТ/ЖК",
        }.get(key, SUBJECT_NAMES.get(key, key))
        question_text = QUESTIONS.get(question["code"], (question["code"], question["code"]))[0 if ru else 1]
        return question["id"], cls, name, question_text, "\n".join(known), ", ".join(refs), None, None

    for direct in (True, False):
        questions = [q for q in report["issues"] if (q["code"] != "group_teacher_order") == direct]
        title = ("Назначения" if ru else "Тағайындаулар") if direct else ("Порядок групп" if ru else "Топ реті")
        page = sheet(workbook, title, headings, map(contents, questions))
        page.column_dimensions["G"].width = 30
        page.column_dimensions["H"].width = 34
        for index, question in enumerate(questions, start=2):
            refs = question["sources"]
            if refs and links and refs[0]["workbook"] in links:
                source = refs[0]
                place = f"'{source['sheet'].replace(chr(39), chr(39)*2)}'!{source['cell']}"
                cell = page[f"F{index}"]
                cell.hyperlink = Hyperlink(ref=cell.coordinate, target=links[source["workbook"]], location=place)
            if not direct:
                choice = DataValidation(type="list", formula1='"'+",".join(question["options"])+'"', allow_blank=True)
                choice.showErrorMessage = True
                page.add_data_validation(choice)
                choice.add(page[f"G{index}"])
    return serialize(workbook)


def timetable_xlsx(data, timetable, validation, metrics=None, baseline=None, approved=False, language="ru", revision=None):
    if not validation["valid"] or (approved and not validation["approvable"]):
        raise ValueError("Export requires an independently validated placement and valid approval status")
    ru = language == "ru"
    school, teacher_page, room_page, audit_page, metric_page, load_page, edit_page, meta_page = TITLES[language]
    columns = ("День", "Урок", "Класс", "Предмет", "Группа", "Преподаватель", "Кабинет") if ru else (
        "Күн", "Сабақ", "Сынып", "Пән", "Топ", "Мұғалім", "Кабинет")
    calendar = days(data)
    day_names = dict(zip(SCHOOL_DAYS, DAY_NAMES[language]))
    workbook = Workbook()
    workbook.remove(workbook.active)
    status = STATUS[language]["approved" if approved else "draft" if data.mode == "draft" else "validated"]
    sheet(workbook, meta_page, ("school-timetable-v2", digest(data.model_dump())),
          [("Статус" if ru else "Күй", status), ("Версия" if ru else "Нұсқа", revision),
           ("Допущения" if ru else "Болжамдар", "\n".join(data.assumptions))])
    order = {slot: (i, j) for i, slots in enumerate(calendar.values()) for j, slot in enumerate(slots)}
    grid = defaultdict(list)
    values = []
    for block, time in timetable.slots.items():
        series = data.series[block.rsplit(":", 1)[0]]
        for assignment in series.assignments:
            course = data.curriculum[assignment.course]
            title = getattr(data.subjects[course.subject], language)
            grid[time, course.class_id].append(title if assignment.group is None else f"{title} / {assignment.group}")
            row = (day_names.get(data.slots[time].day, data.slots[time].day), data.slots[time].period, course.class_id,
                   title, assignment.group, assignment.teacher, assignment.room or timetable.rooms[block])
            values.append((time, row))
    sorted_slots = sorted(data.slots, key=order.get)
    sheet(workbook, school, columns[:2]+tuple(data.classes),
          ((day_names.get(data.slots[time].day, data.slots[time].day), data.slots[time].period,
            *("\n".join(grid[time, cls]) for cls in data.classes)) for time in sorted_slots))
    ordered = sorted(values, key=lambda item: (order[item[0]], item[1][2], item[1][4] or ""))
    for cls in data.classes:
        sheet(workbook, cls, columns, (row for _, row in ordered if row[2] == cls))
    sheet(workbook, teacher_page, (columns[5],)+columns[:5]+(columns[6],),
          ((row[5], *row[:5], row[6]) for _, row in sorted(ordered, key=lambda item: item[1][5])))
    sheet(workbook, room_page, (columns[6],)+columns[:6],
          ((row[6], *row[:6]) for _, row in sorted(ordered, key=lambda item: item[1][6])))
    key_title, value_title = ("Проверка", "Значение") if ru else ("Тексеру", "Мәні")
    sheet(workbook, audit_page, (key_title, value_title), [
        ("Статус" if ru else "Күй", status),
        ("Независимая валидация" if ru else "Тәуелсіз тексеру", validation["valid"]),
        ("Утверждение разрешено" if ru else "Бекітуге болады", validation["approvable"]),
        ("Классные уроки" if ru else "Сынып сабақтары", validation["class_lessons"]),
        ("Учебные блоки" if ru else "Оқу блоктары", validation["blocks"]),
        ("Открытые параметры" if ru else "Ашық параметрлер", "\n".join(validation["missing"])),
    ])
    sheet(workbook, metric_page, ("Метрика", "Исходное", "Текущее") if ru else ("Өлшем", "Бастапқы", "Ағымдағы"),
          ((name, (baseline or {}).get(key), (metrics or {}).get(key))
           for key, name in zip(METRICS, METRIC_NAMES[language])))
    _, blocks = layout(data)
    assigned = [blocks[block] for block in timetable.slots]
    types = (("Преподаватель", "Кабинет", "Класс") if ru else ("Мұғалім", "Кабинет", "Сынып"))
    sheet(workbook, load_page, ("Тип", "Код", "Часы") if ru else ("Түр", "Код", "Сағат"), [
        *((types[0], t, sum(b.teachers.get(t, 0) for b in assigned)) for t in data.teachers),
        *((types[1], r, sum(b.rooms.get(r, 0) for b in assigned) + sum(name == r for name in timetable.rooms.values())) for r in data.rooms),
        *((types[2], cls, sum(c.hours for c in data.curriculum.values() if c.class_id == cls)) for cls in data.classes),
    ])
    room_header = ("room_id",) if data.rules.dynamic_language_rooms else ()
    sheet(workbook, edit_page, ("block_id", "slot_id", "fixed") + room_header,
          ((block, time, block in fixed_times(data)) + ((timetable.rooms.get(block),) if room_header else ())
           for block, time in sorted(timetable.slots.items())))
    return serialize(workbook)


def import_placements(source, data):
    workbook = load_workbook(source, data_only=False, keep_links=False, read_only=True)
    try:
        edit = [name for name in EDIT_TITLE if name in workbook.sheetnames]
        meta = [name for name in META_TITLE if name in workbook.sheetnames]
        if len(edit) != 1 or len(meta) != 1:
            raise ValueError("Expected a workbook exported by school-v2")
        tag, fingerprint = next(workbook[meta[0]].values)[:2]
        raw = data.model_dump()
        eligible = {digest(raw)}
        if not data.rules.dynamic_language_rooms and data.rules.split_matrix is None:
            eligible.add(digest(data.model_dump(exclude={"rules": {"split_matrix", "dynamic_language_rooms"}})))
        if tag != "school-timetable-v2" or fingerprint not in eligible:
            raise ValueError("Workbook belongs to a different input version")
        rows = workbook[edit[0]].values
        base_headers = ("block_id", "slot_id", "fixed")
        if next(rows, None) != base_headers + (("room_id",) if data.rules.dynamic_language_rooms else ()):
            raise ValueError("Placement worksheet headers were changed")
        placed, fixed, rooms = {}, {}, {}
        for number, row in enumerate(rows, start=2):
            block, time, lock = row[:3]
            if len(row) == 4 and row[3] is not None:
                rooms[block] = row[3]
            if not isinstance(block, str) or not isinstance(time, str) or type(lock) is not bool or block in placed:
                raise ValueError(f"Invalid or duplicate placement row {number}")
            placed[block] = time
            if lock:
                fixed[block] = time
        for block, slot in data.fixed.items():
            if placed.get(block) != slot or fixed.get(block) != slot:
                raise ValueError(f"Existing fixed block cannot be changed by XLSX import: {block}")
        return Timetable(slots=placed, rooms=rooms), {block: slot for block, slot in fixed.items() if block not in data.fixed}
    finally:
        workbook.close()
