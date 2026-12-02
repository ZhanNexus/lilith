# Project Rules

- Always commit after making changes: once a change is complete and verified, stage only the files you changed (never `src/`, `uv.lock`, `.env`, db files, `__pycache__`) and create a git commit with a clear conventional-commit message (e.g. `feat(scope): ...`, `fix(scope): ...`, `perf(scope): ...`). Do not push unless the user asks.
- User-facing bot replies must be cute English with kaomoji (use helpers in `bot/lib/texts.py`).
