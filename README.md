# ResolveMate

Consumer Problem Resolution Platform built with **FastAPI**, **PostgreSQL** (`SQLAlchemy 2.0` + `Alembic`), and **React + TypeScript** (upcoming).

> **Current Stage**: Milestone 2A — Database Foundation.

## Prerequisites

- Python `>= 3.12`
- [`uv`](https://docs.astral.sh/uv/) package manager
- PostgreSQL `>= 16` running locally (or in Docker)

## Installation

1. Navigate to the backend directory:
   ```powershell
   cd backend
   ```

2. Create the virtual environment and install dependencies from `pyproject.toml`:
   ```powershell
   uv sync
   ```

## Configuration

1. Copy `.env.example` to `.env` inside `backend/`:
   ```powershell
   Copy-Item .env.example .env
   ```

2. Create your local development and dedicated test databases in PostgreSQL:
   ```sql
   CREATE DATABASE resolvemate;
   CREATE DATABASE resolvemate_test;
   ```

3. Update `DATABASE_URL` and `TEST_DATABASE_URL` in `backend/.env` with your local PostgreSQL credentials:
   ```ini
   DATABASE_URL=postgresql+psycopg://<db_user>:<db_password>@localhost:5432/resolvemate
   TEST_DATABASE_URL=postgresql+psycopg://<db_user>:<db_password>@localhost:5432/resolvemate_test
   ```

4. Key environment variables:
   | Variable | Description | Default |
   | :--- | :--- | :--- |
   | `APP_NAME` | FastAPI application title | `ResolveMate API` |
   | `APP_VERSION` | Semantic version | `0.1.0` |
   | `ENVIRONMENT` | `development`, `test`, or `production` | `development` |
   | `DEBUG` | Enable FastAPI debug flag | `false` |
   | `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` | `INFO` |
   | `API_V1_PREFIX` | Versioned API route prefix | `/api/v1` |
   | `ALLOWED_ORIGINS` | Comma-separated CORS origins | `http://localhost:5173` |
   | `DATABASE_URL` | PostgreSQL SQLAlchemy connection URL | *(unset)* |
   | `TEST_DATABASE_URL` | Dedicated PostgreSQL test database URL | *(unset)* |
   | `DB_ECHO` | Log generated SQL statements | `false` |
   | `DB_POOL_SIZE` | Persistent SQLAlchemy pool connections | `5` |
   | `DB_MAX_OVERFLOW` | Temporary burst connections above pool size | `10` |
   | `DB_POOL_TIMEOUT` | Seconds to wait for a pooled connection | `30` |
   | `DB_POOL_RECYCLE` | Seconds before recycling idle connections | `1800` |

## Database Migrations (Alembic)

From `backend/` (with `DATABASE_URL` set in `.env`):

```powershell
# Inspect current migration revision
.\.venv\Scripts\alembic.exe current

# Apply migrations
.\.venv\Scripts\alembic.exe upgrade head
```

## Running the Backend

From `backend/`:

```powershell
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify the health endpoint (reports `"database": "connected"` when `DATABASE_URL` is configured):

```powershell
curl http://127.0.0.1:8000/api/v1/health
```

## Running Tests

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Data Lifecycle & Deletion Policy

- **Users (Deactivation, not hard deletion)**: User accounts are deactivated by setting `users.is_active = False` rather than deleting rows from `users`. This preserves dispute records and `case_status_history.changed_by_user_id` audit references without orphaning attribution.
- **Status History (Append-only)**: `case_status_history` rows cannot be updated or directly deleted (enforced by a PostgreSQL `BEFORE UPDATE OR DELETE` trigger). Deleting an entire parent `cases` row cascades cleanly to its child history, documents, and communications.
