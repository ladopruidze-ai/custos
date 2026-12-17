# TASK: Custos v0.1 (Ядро хранилища, очистка, поиск и экспорт)

## Контекст
- Папка проекта: `D:\Custos` (уже есть `PROJECT.md` и `git init`).
- Python 3.x в виртуальном окружении `.venv`.
- Это НЕ фоновая служба и НЕ ConPTY-хост. ConPTY будет в v0.2.

## Что нужно сделать (минимально и чисто)
1. Создать `.venv` и структуру пакета `custos/` (минимум внешних зависимостей — предпочитать stdlib: `sqlite3`, `argparse`, `re`, `datetime`).
2. `custos/db.py`:
   - SQLite в режиме `WAL` (файл по умолчанию `%LOCALAPPDATA%\Custos\custos.db`, с возможностью переопределить через флаг `--db`).
   - Таблица `sessions`: `id`, `shell`, `cwd`, `started_at_utc`, `ended_at_utc`, `exit_code`.
   - Таблица `events`: `id`, `session_id`, `timestamp_utc`, `direction` (`in`/`out`), `raw_data`, `clean_data`.
   - Виртуальная таблица `events_fts` (SQLite FTS5) по `clean_data` для быстрого поиска.
3. `custos/sanitize.py`:
   - Функция удаления ANSI escape sequences (`clean_ansi`).
   - Функция базовой маскировки секретов (`redact_secrets`: OpenAI/Anthropic/GitHub токены, `Bearer ...`, `API_KEY=...`, `PASSWORD=...`).
4. `custos/cli.py`:
   - `custos sessions [--limit N]` — список последних сессий (компактная таблица «строки-для-глаз»).
   - `custos search "<query>" [--date YYYY-MM-DD]` — поиск по `events_fts`.
   - `custos export (--last | --session ID | --date YYYY-MM-DD) [--grep "<text>"] [--clip]` — экспорт в чистый Markdown с таймштампами. При `--clip` копировать в буфер обмена Windows (`clip.exe`).
5. `tests/test_v01.py`:
   - Тест записи сессии с ANSI-кодами и фейковым API-ключом (`sk-test1234567890abcdef1234567890`).
   - Проверка: в `clean_data` нет ANSI и ключ замаскирован; `search` находит текст; `export` выдаёт валидный Markdown.

## Запреты
- Не писать ConPTY-обёртку на этом шаге.
- Не добавлять GUI, фоновых демонов, Docker или облако.
- Не выходить за пределы `D:\Custos`.
- Не оставлять отчёт «Готово» без реального вывода тестов.

## Критерии приёмки
1. Команда `pytest` (или `python -m unittest`) проходит без ошибок (вывод вставить в отчёт).
2. Ручная проверка: `python -m custos export --last` на тестовой БД печатает чистый Markdown с датой, временем и `[REDACTED]` вместо ключа.
3. Сделан `git commit` с сообщением `feat: v0.1 core storage, sanitize, search and export`.
4. Стоп после v0.1 — ждать приёмки перед v0.2.
