# Мектептің сабақ кестесін оңтайландыру

[English](README.md) · **Қазақша** · [Русский](README.ru.md)

CP-SAT және SCIP арқылы кесте құру, тәуелсіз тексеру, дәл метрикалар,
сақталған зерттеулер, қазақша веб-интерфейс және Gemini көмекшісі.

## Іске қосу

Python 3.12+, Node.js 22.12+ немесе 24+, npm және Linux/macOS/WSL қажет.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
npm ci --prefix frontend
.venv/bin/python run.py serve
```

http://127.0.0.1:8000 мекенжайын ашыңыз. Сервер деректерді тексеріп, интерфейсті жинайды.
Codespaces үшін `run.py serve --host 0.0.0.0` қолданып, 8000 портын ашыңыз.

Чат үшін `.env.example` файлын `.env` деп көшіріп, `GEMINI_API_KEY` енгізіңіз.
Модель — `gemini-4-hydrogen`, жылдамдық параметрі — `thinkingLevel: low`.
Кілт тек серверде сақталады. Gemini қолжетімсіз болса, solver жұмыс істей береді.
Google API сұрақты, сөйлесу тарихын, таңдалған ғылыми деректерді және мақаланың
үш бетке дейінгі үзінділерін алады. Ұсынылған есептеу пайдаланушы батырманы басқанда басталады.

## Мектеп пилоты

Басты бет 2026 жылғы 28 қыркүйектегі мектеп кестесінің алты 10–11-сынып
бойынша салыстыруын ашады. Синтетикалық тәжірибелер `/#overview` мекенжайындағы
«Тәжірибелер» бөлімінде сақталған. Пилот бекітілген сабақ орындары мен
дерекпен расталған ресурс шектеулерінің бөлігін қамтиды.

Тексеру жинағы `results/school_pilot_2026-09-28/` каталогында орналасқан.
Ондағы `sha256sum -c SHA256SUMS` файлдарды тексереді, ал
`python3 verify_metrics.py` көрсеткіштерді кестелерден қайта есептейді.
Аты-жөні көрсетілмеген кесте мен тарификация деректері `docs/pilot/` каталогында.
Қайта есептеу үшін `.venv/bin/python scripts/run_school_pilot.py --output outputs/pilot-new` орындаңыз.

## Құрамы

| Жол | Мазмұны |
| --- | --- |
| `docs/final paper.pdf`, `docs/pilot/` | Аты-жөні көрсетілмеген мақала мен пилот деректері |
| `src/`, `run.py` | Модель, валидатор, метрикалар, API және Gemini |
| `frontend/` | Интерфейстің бастапқы коды мен тесттері |
| `data/` | Синтетикалық кіріс деректері мен сауалнама |
| `results/` | 36 тарихи және алты P1 нәтижесі, бастапқы журналдар |
| `results/provenance/` | Тарихи PDF құжаттарының аты-жөні көрсетілмеген нұсқалары мен хештері |
| `src/benchmark_core/` | Модель мен валидатордың тарихи нұсқалары |
| `src/paper_context.json` | Gemini үшін final paper мәтіні мен беттері |
| `scripts/`, `tests/`, `.github/` | Құрастыру, тексеру және CI |

Тарихи есептеу нәтижелері мен бастапқы бақылау сомалары сақталған.
Аты-жөні көрсетілмеген PDF нұсқаларының хештері бөлек тіркелген. Мақала жаңарса, `.venv/bin/python scripts/prepare_paper.py` орындаңыз.

## Нәтижелер

<!-- benchmark:start -->
36 runs; 22 independently VALID timetables. CP-SAT: 17/18 VALID (baseline 9/9, optimization 8/9).

Optimization improves F in all 10/10 comparable pairs; median improvement **30.41%**. Minimum observed F: **0.192574** (`S6_202_CP-SAT_optimization`). No optimization run proves global optimality.
<!-- benchmark:end -->

P1 зерттеуінде алты нәтиженің бесеуі VALID. Ең жақсы сақталған нәтиже —
S6_303 / CP-SAT / optimization: F = 12120981/62807500 (0.192986).
FEASIBLE жаһандық оптимумды дәлелдемейді; NO_SOLUTION уақыт ішінде шешім табылмағанын білдіреді.

## Тексеру

```bash
.venv/bin/python -m pytest -q
.venv/bin/python run.py verify-evidence
.venv/bin/python scripts/check_offline.py
npm run check --prefix frontend
npm test --prefix frontend
npm run build --prefix frontend
```

Браузер тесттері үшін серверді бөлек терминалда іске қосып,
`npx --prefix frontend playwright install chromium` және
`npm run test:browser --prefix frontend` орындаңыз. Тесттер нақты 60 секундтық
есептеулерді іске қосады; 600 секундтық тест `TIMETABLE_FULL_REPRO=1` арқылы қосылады.

Архивке бастапқы код кіреді. Тәуелділіктер, кэштер, жинақтар, уақытша есептеулер,
Git тарихы мен жеке `.env` қосылмаған. Статикалық нұсқа сақталған нәтижелерді
көрсетеді; жаңа есептеулер мен Gemini үшін Python сервері қажет.
Жобаның толық нұсқасына лицензия әлі таңдалмаған.
