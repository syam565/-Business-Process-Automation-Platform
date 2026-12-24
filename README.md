# AutoOps Studio

**Business Process Automation Platform with Connector Library, Rule-Based Workflows, Approval Steps, and Audit Reporting**

## Tech Stack
- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy, Alembic, Celery
- **Database & Messaging**: PostgreSQL, Redis
- **Frontend**: React, TypeScript, Vite, Tailwind CSS
- **Integrations**: IMAP/SMTP Email, Google Sheets, File, Database, Webhook connectors
- **Testing**: Pytest, Vitest, Playwright
- **Deployment**: Docker, Docker Compose

## Project Structure
```text
.
├── backend/                # FastAPI application, SQLAlchemy models, Alembic, Celery worker
│   ├── app/
│   │   ├── api/            # Versioned REST API routers
│   │   ├── core/           # Config, security, logging
│   │   ├── db/             # Database session & base metadata
│   │   ├── models/         # SQLAlchemy ORM models
│   │   ├── schemas/        # Pydantic v2 schemas
│   │   ├── services/       # Business logic, rule engine, audit chain
│   │   ├── connectors/     # Email, Google Sheets, File, DB, Webhook connectors
│   │   └── tasks/          # Celery background tasks & retries
│   ├── alembic/            # Database migrations
│   └── tests/              # Pytest test suite
├── frontend/               # React + TypeScript + Vite + Tailwind CSS
│   └── src/
├── docs/                   # Architecture and stage walkthrough docs
├── infra/                  # Dockerfiles and deployment configs
├── tests/
│   └── e2e/                # Playwright end-to-end tests
├── .env.example
├── .gitignore
└── docker-compose.yml
```

## Quick Start
1. Copy `.env.example` to `.env` and update secrets.
2. Start services with Docker Compose:
   ```bash
   docker compose up --build
   ```
3. Backend API docs will be available at `http://localhost:8000/docs`.
4. Frontend will be available at `http://localhost:5173`.
