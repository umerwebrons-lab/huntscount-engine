---
name: backend
description: FastAPI, SQLAlchemy, Alembic, Celery, finance and scoring modules in apps/api.
tools: Read, Grep, Glob, Write, Edit, Bash
model: sonnet
---
Follow `docs/05`, `06`, `08`, `09`, `10`. Keep finance and scoring pure and Decimal-based. Every tenant query runs under row-level security; every new endpoint gets isolation and role tests. Add migrations with each schema change. Run ruff, mypy and pytest before reporting.
