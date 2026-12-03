# AgentShield Backend

Modular FastAPI monolith and background worker for AgentShield, managed with `uv` and backed by PostgreSQL (`asyncpg` + SQLAlchemy 2 + Alembic).

## Quick Start

```powershell
# 1. Start PostgreSQL
docker-compose up -d postgres

# 2. Install dependencies & run migrations
cd backend
uv sync
uv run alembic upgrade head

# 3. Provision an initial operator account
uv run python -m app.cli create-user --username hassan --display-name "M. Hassan" --password "ChangeMeStrong!2026"

# 4. Run API & test suite
uv run pytest
uv run uvicorn app.main:app --reload --port 8000
```
