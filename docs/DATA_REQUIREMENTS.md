# Data required for the first production run

Keep source spreadsheets in the ignored `data/private/` directory. Review files and output versions belong in `outputs/`. The reconciliation uses workbook cell coordinates and pseudonymous teacher codes. Private names and payroll details stay in the original files.

## What the updated evidence resolves

The school confirms that the actual second-quarter reference is `S6-R144` dated 2026-09-28. Its printed first-quarter title identifies the origin of the edition. It contains 15 classes and 490 scheduled lessons. The tariff carries forward to quarter three. The split matrix for English, Russian and informatics is confirmed for all 15 classes. No enrollment figures are needed to determine these splits.

`Лист1!C23` has no subject and contains 34 weekly hours in `D23:N23` and `R23`. The complete pattern across 12 classes and the exact number of hours per class uniquely close the Russian subgroup deficit. The existing explicit pair for 10в is at `O20/O22`. The row 21 Russian label has no class-hour entries. There is no basis for assigning it a class. Group order is not present in the spreadsheet.

`Лист1!B29:B31` is a vertical teacher merge. `B29` is the source for the informatics row `C31`, with entries `M31:O31` and `R31`. Only explicit teacher merges are propagated. Blank subjects are neither automatically filled from previous rows nor assigned using round-number hour totals. Teacher codes identify identical normalized names; the documented class/subject rows have no duplicate teacher-course entries.

Of 68 previous issues, 31 are resolved or removed from critical review and 27 are consolidated into two rows for shared decisions. Ten original issues remain individually. The updated workbook has 13 assignment questions and 10 questions grouping the order of the two teachers by subject and candidate pair. The order questions cover 39 class-subject pairs with exceptions recorded per class if needed. The 13 assignment rows are:

- Two history hour disagreements. For 10б and 10в, the class grid contains three sessions each and the tariff entries `N13` and `O14` specify four.
- Five class/subject profile allocations and two law appointments, with source references on every row.
- Kazakh in 9б, where `K8/K10` each gives four hours for a four-lesson course.
- One grouped ЗжТ/ЖК question across nine classes.
- One grouped labor question for nine classes. `D45:L45` supplies only one teacher per listed class, without a boys/girls mapping.
- One grouped extra-hours and availability question for columns `S:W`, including the unexplained 17-hour total at `W9`.

The local `audit.json` divides 196 class-subject pairs into 152 directly supported, 16 uniquely recovered, 3 ambiguous and 25 with missing required entries. Supported and recovered pairs can still need an explicit mapping to group 1 or group 2.

## Other required decisions

| Record | What to supply |
| --- | --- |
| `curriculum`, `tariff` | Approved third-quarter hours for the courses with outstanding discrepancies and reviewed group allocations. Record documented exceptions. |
| `group_synchrony` | Whether the two groups meet simultaneously for each applicable subject, including labor. Provide anonymous, consistent membership indices only for asynchronous cases. |
| Resource availability | Allowed time slots for teachers, rooms and classes. Include additional work and individual daily or weekly limits. |
| `fixed_lessons`, `profile_rules` | Immovable blocks and applicable profile days or periods. |
| `double_lessons`, `pupil_gaps`, `bell_schedule` | Rules for contiguous same-course blocks and gaps, lesson times, breaks and start-at-first policy. |
| `informatics_unsplit_room`, `informatics_delivery_requirements` | Confirm the room for 11а and 11б and any equipment requirements for group 2 in home classrooms. |
| `room_capacities`, `room_exceptions` | Applicable physical pupil-capacity limits and any approved special-course room uses. Numeric caps require the enrolled occupancy for those rooms. |
| `normative_rules`, `difficulty_mapping` | Applicable version, source and confirmed value of every required operational constraint and difficulty mapping. |

The approval gate checks source fingerprints, edition ID, review issue IDs and confirmed deviations from the class plan and tariff. The review template prefills the confirmed source revision. It does not designate unresolved group assignments, resource policies or experimental data as approved.
