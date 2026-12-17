import argparse
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .db import CustosDB
from .pty_runner import run_pty_session


def _format_session_markdown(session, events) -> str:
    lines = [
        f"## Custos Session #{session['id']} ({session['shell']})",
        f"- **CWD:** `{session['cwd']}`",
        f"- **Started:** `{session['started_at_utc']}`",
        f"- **Ended:** `{session['ended_at_utc'] or 'running'}`",
        f"- **Exit code:** `{session['exit_code'] if session['exit_code'] is not None else 'n/a'}`",
        "",
        "```text",
    ]
    filtered = []
    for ev in events:
        tag = "IN " if ev["direction"] == "in" else "OUT"
        ts = ev["timestamp_utc"]
        body = (ev["clean_data"] or "").strip("\n")
        if not body:
            continue
        # Схлопываем посимвольные перерисовки PSReadLine (e -> ex -> exi -> exit)
        norm = body.lstrip("> ").strip()
        if tag == "OUT" and filtered and filtered[-1][1] == "OUT":
            prev_norm = filtered[-1][2].lstrip("> ").strip()
            if prev_norm and norm and norm.startswith(prev_norm):
                filtered[-1] = (ts, tag, body)
                continue
        filtered.append((ts, tag, body))

    for ts, tag, body in filtered:
        lines.append(f"[{ts}] {tag} | {body}")
    lines.append("```")
    return "\n".join(lines)


def _copy_to_clipboard(text: str) -> None:
    subprocess.run(
        ["clip.exe"],
        input=text.encode("utf-16-le"),
        check=True,
    )


def cmd_ps(db: CustosDB, args) -> int:
    return run_pty_session(db, "ps", cwd=args.cwd)


def cmd_cmd(db: CustosDB, args) -> int:
    return run_pty_session(db, "cmd", cwd=args.cwd)


def cmd_sessions(db: CustosDB, args) -> int:
    rows = db.list_sessions(limit=args.limit)
    if not rows:
        print("Сессий пока нет.")
        return 0
    print(f"{'ID':>4} | {'SHELL':<10} | {'EVENTS':>6} | {'STARTED (UTC)':<24} | {'EXIT':>4} | CWD")
    print("-" * 90)
    for r in rows:
        exit_str = str(r["exit_code"]) if r["exit_code"] is not None else "-"
        print(f"{r['id']:>4} | {r['shell']:<10} | {r['event_count']:>6} | {r['started_at_utc']:<24} | {exit_str:>4} | {r['cwd']}")
    return 0


def cmd_search(db: CustosDB, args) -> int:
    rows = db.search(args.query, date_filter=args.date, limit=args.limit)
    if not rows:
        print("Ничего не найдено.")
        return 0
    for r in rows:
        snippet = r["clean_data"].replace("\n", " ").strip()
        if len(snippet) > 160:
            snippet = snippet[:157] + "..."
        print(f"[S{r['session_id']} | {r['timestamp_utc']} | {r['direction'].upper()}] {snippet}")
    return 0


def cmd_export(db: CustosDB, args) -> int:
    blocks = []
    if args.date:
        sessions = db.get_sessions_by_date(args.date)
        for s in sessions:
            evs = db.get_session_events(s["id"], grep=args.grep)
            if evs:
                blocks.append(_format_session_markdown(s, evs))
    else:
        sid: Optional[int] = args.session if args.session else db.get_last_session_id()
        if sid is None:
            print("Нет сессий для экспорта.", file=sys.stderr)
            return 1
        s = db.get_session(sid)
        if not s:
            print(f"Сессия #{sid} не найдена.", file=sys.stderr)
            return 1
        evs = db.get_session_events(sid, grep=args.grep)
        blocks.append(_format_session_markdown(s, evs))

    output = "\n\n---\n\n".join(blocks)
    if args.clip:
        _copy_to_clipboard(output)
        print(f"Скопировано в буфер обмена ({len(output)} симв.).")
    else:
        print(output)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="custos", description="Custos — локальный логгер PowerShell/CMD с экспортом для AI.")
    p.add_argument("--db", type=Path, default=None, help="Путь к SQLite БД (по умолчанию %%LOCALAPPDATA%%\\Custos\\custos.db)")
    sub = p.add_subparsers(dest="command", required=True)

    sp_ps = sub.add_parser("ps", help="Запустить записываемую сессию PowerShell")
    sp_ps.add_argument("--cwd", default=None, help="Рабочая папка")
    sp_ps.set_defaults(func=cmd_ps)

    sp_cmd = sub.add_parser("cmd", help="Запустить записываемую сессию CMD")
    sp_cmd.add_argument("--cwd", default=None, help="Рабочая папка")
    sp_cmd.set_defaults(func=cmd_cmd)

    sp_s = sub.add_parser("sessions", help="Показать последние сессии")
    sp_s.add_argument("--limit", type=int, default=20)
    sp_s.set_defaults(func=cmd_sessions)

    sp_q = sub.add_parser("search", help="Поиск по событиям (FTS5)")
    sp_q.add_argument("query", help="Поисковый запрос")
    sp_q.add_argument("--date", default=None, help="Фильтр по дате YYYY-MM-DD")
    sp_q.add_argument("--limit", type=int, default=50)
    sp_q.set_defaults(func=cmd_search)

    sp_e = sub.add_parser("export", help="Экспорт в чистый Markdown")
    grp = sp_e.add_mutually_exclusive_group()
    grp.add_argument("--last", action="store_true", help="Последняя сессия (по умолчанию)")
    grp.add_argument("--session", type=int, default=None, help="ID конкретной сессии")
    grp.add_argument("--date", default=None, help="Все сессии за дату YYYY-MM-DD")
    sp_e.add_argument("--grep", default=None, help="Подстрока для фильтрации событий")
    sp_e.add_argument("--clip", action="store_true", help="Скопировать результат в буфер обмена Windows")
    sp_e.set_defaults(func=cmd_export)

    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    db = CustosDB(args.db)
    try:
        return args.func(db, args)
    finally:
        db.close()
