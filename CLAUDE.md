# CLAUDE.md

Follow the shared rules in [AGENTS.md](AGENTS.md); they apply in full.

Claude Code specifics:
- Run commands through uv: `uv run pytest`, `uv run ruff check .`, `uv run mypy`.
- On Windows, if `uv` is not on PATH, use `py -3.12 -m uv ...`.
- Inspect existing code and tests before changing interfaces; preserve public schemas unless a
  versioned migration is documented (bump `SCHEMA_VERSION` in `core/schemas.py`).
- Prefer small, tested increments; run the relevant tests after each module.
- The final report of any task must list files changed, commands run, test outcomes, unresolved
  issues and next steps, using only results actually observed.
