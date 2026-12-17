# Custos

Lightweight Windows terminal logger for **PowerShell** and **CMD** powered by **ConPTY** (`pywinpty`) and **SQLite (WAL + FTS5)** — built to capture your full session history with millisecond timestamps and export clean, secret-redacted Markdown straight to your clipboard for AI chats.

## Features

- **Transparent ConPTY recording** for `powershell.exe` / `pwsh.exe` and `cmd.exe`
- **Crash-resilient local storage** in SQLite (`WAL` mode) at `%LOCALAPPDATA%\Custos\custos.db`
- **Line-buffered input & deduped export**: collapses PSReadLine echo redraws when exporting
- **Secret redaction & ANSI cleanup** before storing searchable/exportable text (`[REDACTED]`)
- **Full-text search (FTS5)** by keyword and date
- **One-command clipboard export** (`--clip`) ready to paste into ChatGPT, Claude, or Gemini

## Installation (Windows)

Requires Python 3.11+.

```powershell
git clone [https://github.com/](https://github.com/)<your-username>/custos.git
cd custos
python -m pip install -e .
```

If `custos` is not recognized, add your Python `Scripts` folder (shown by `pip`) to your user `PATH`.

## Usage

```powershell
# Start a recorded PowerShell or CMD session
custos ps
custos cmd

# List recent sessions
custos sessions

# Search across recorded history (SQLite FTS5)
custos search "error"
custos search "timeout" --date 2026-12-17

# Export last session as clean Markdown (or copy straight to clipboard)
custos export --last
custos export --last --clip
custos export --date 2026-12-17 --grep "ERROR" --clip
```

## Run Tests

```powershell
python -m unittest discover -s tests -v
```

## License

MIT
