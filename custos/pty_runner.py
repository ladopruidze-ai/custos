import msvcrt
import os
import queue
import re
import shutil
import sys
import threading
import time
from typing import Optional

from winpty import PtyProcess

from .db import CustosDB, utc_now_iso

# Служебные ответы терминала (DA1/DA2/CPR), которые не должны попадать в shell stdin
_TERM_REPLY_RE = re.compile(r"\x1b\[\??[0-9;]*[cnR]")


def _resolve_shell(shell_name: str) -> str:
    if shell_name == "ps":
        return shutil.which("pwsh") or shutil.which("powershell") or "powershell.exe"
    if shell_name == "cmd":
        return shutil.which("cmd") or "cmd.exe"
    return shell_name


def _drain_pending_input() -> str:
    """Читает всё, что прямо сейчас лежит в буфере клавиатуры (включая вставку и escape-ответы)."""
    buf = []
    while msvcrt.kbhit():
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            if msvcrt.kbhit():
                second = msvcrt.getwch()
                buf.append(ch + second)
            continue
        buf.append(ch)
    return "".join(buf)


def run_pty_session(db: CustosDB, shell_name: str, cwd: Optional[str] = None) -> int:
    shell_exe = _resolve_shell(shell_name)
    work_dir = cwd or os.getcwd()
    cols, rows = shutil.get_terminal_size(fallback=(120, 30))

    session_id = db.start_session(shell_name, work_dir)
    print(f"[Custos] Session #{session_id} started ({shell_name} -> {shell_exe}). Exit shell to stop.")

    proc = PtyProcess.spawn(shell_exe, cwd=work_dir, dimensions=(rows, cols))
    stop_event = threading.Event()
    log_queue: "queue.Queue[tuple[str, str, str] | None]" = queue.Queue()

    def db_writer() -> None:
        writer_db = CustosDB(db.db_path)
        try:
            while True:
                item = log_queue.get()
                if item is None:
                    break
                ts, direction, data = item
                writer_db.add_event(session_id, direction, data, timestamp_utc=ts)
        finally:
            writer_db.close()

    def pty_reader() -> None:
        try:
            while proc.isalive() and not stop_event.is_set():
                try:
                    data = proc.read(4096)
                except EOFError:
                    break
                if data:
                    sys.stdout.write(data)
                    sys.stdout.flush()
                    log_queue.put((utc_now_iso(), "out", data))
        finally:
            stop_event.set()

    def pty_writer() -> None:
        in_line: list[str] = []
        startup_until = time.monotonic() + 0.6

        def flush_line() -> None:
            if in_line:
                line = "".join(in_line).strip()
                in_line.clear()
                if line:
                    log_queue.put((utc_now_iso(), "in", line))

        try:
            while proc.isalive() and not stop_event.is_set():
                if msvcrt.kbhit():
                    chunk = _drain_pending_input()
                    if not chunk:
                        continue

                    # На старте Windows Terminal часто шлёт DA1-ответ (\x1b[?61;...c) без ESC или с ним
                    if time.monotonic() < startup_until and ("?61;" in chunk or "?62;" in chunk or chunk.startswith("\x1b[?")):
                        continue

                    # Вырезаем любые служебные escape-ответы терминала
                    filtered = _TERM_REPLY_RE.sub("", chunk)
                    if not filtered:
                        continue

                    try:
                        proc.write(filtered)
                    except OSError:
                        break

                    for ch in filtered:
                        if ch in ("\r", "\n"):
                            flush_line()
                        elif ch == "\x08":  # Backspace
                            if in_line:
                                in_line.pop()
                        elif ch >= " ":
                            in_line.append(ch)
                else:
                    time.sleep(0.01)
        finally:
            flush_line()

    t_db = threading.Thread(target=db_writer, daemon=True)
    t_read = threading.Thread(target=pty_reader, daemon=True)
    t_write = threading.Thread(target=pty_writer, daemon=True)

    t_db.start()
    t_read.start()
    t_write.start()

    try:
        while proc.isalive() and not stop_event.is_set():
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        t_read.join(timeout=1.0)
        log_queue.put(None)
        t_db.join(timeout=2.0)
        exit_code = proc.exitstatus if proc.exitstatus is not None else -1
        db.end_session(session_id, exit_code=exit_code)
        print(f"\n[Custos] Session #{session_id} ended (exit={exit_code}).")

    return exit_code if exit_code >= 0 else 0
