# SCTP — оптимизация школьного расписания

[Қазақша](README.md) · **Русский**

Полная рабочая версия: CP-SAT и SCIP, независимая проверка расписаний,
точные метрики, сохранённые исследования, веб-интерфейс и Gemini-помощник.
Интерфейс и ответы помощника — на казахском языке.

## Запуск

Нужны Python 3.12+, Node.js 22.12+ или 24+, npm и Linux/macOS/WSL.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
npm ci --prefix frontend
.venv/bin/python run.py serve
```

Откройте http://127.0.0.1:8000. Сервер проверит данные и соберёт интерфейс.
Для Codespaces используйте `run.py serve --host 0.0.0.0` и откройте порт 8000.

Для чата скопируйте `.env.example` в `.env` и задайте `GEMINI_API_KEY`.
Модель — `gemini-4-hydrogen`, режим `thinkingLevel: low`.
Ключ хранится только на сервере. При недоступности Gemini расчёты продолжают работать.
В Google API передаются вопрос, история чата, выбранные научные данные
и выдержки максимум из трёх страниц статьи. Предложенный расчёт запускается
после нажатия кнопки пользователем.

## Содержимое

- `docs/final paper.pdf` — единственный документ в `docs`; открывается в интерфейсе.
- `src/`, `run.py` — модель, валидатор, точные метрики, API и Gemini.
- `frontend/` — исходники интерфейса и тесты.
- `data/` — синтетические входные данные и анкета.
- `results/` — 36 исторических и шесть P1-результатов с исходными журналами.
- `results/provenance/` — исходные PDF, необходимые для проверки исторических хешей.
- `src/benchmark_core/` — исторические версии модели и валидатора для проверки хешей.
- `src/paper_context.json` — текст final paper по страницам для Gemini.
- `scripts/`, `tests/`, `.github/` — сборка, проверка и CI.

Старые научные артефакты сохранены без изменения байтов; их исходные пути
разрешаются через `src/evidence.py`. При замене final paper обновите контекст:

```bash
.venv/bin/python scripts/prepare_paper.py
```

## Проверки

```bash
.venv/bin/python -m pytest -q
.venv/bin/python run.py verify-evidence
.venv/bin/python scripts/check_offline.py
npm run check --prefix frontend
npm test --prefix frontend
npm run build --prefix frontend
```

Браузерные тесты: запустите сервер в другом терминале, затем выполните
`npx --prefix frontend playwright install chromium` и
`npm run test:browser --prefix frontend`. Они включают реальные 60-секундные
расчёты; 600-секундный тест включается через `SCTP_FULL_REPRO=1`.

Архив содержит исходники: зависимости, кэши, сборки, временные запуски,
Git-история и приватный `.env` в него не входят. Статическая сборка показывает
сохранённые данные; новые расчёты и Gemini требуют Python-сервера.
Лицензия полного проекта пока не выбрана.
