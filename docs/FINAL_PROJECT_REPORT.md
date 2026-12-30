# AutoOps Studio — Final Internship Project Report

**Title:** AutoOps Studio: Business Process Automation Platform with Connector Library, Rule-Based Workflows, Approval Steps, and Audit Reporting  
**Repository:** https://github.com/syam565/-Business-Process-Automation-Platform.git  
**Branch:** `main`

---

## 1. Abstract
AutoOps Studio is a full-stack business process automation platform designed to replace manual, error-prone operational approvals and repetitive tasks with rule-based workflows, human-in-the-loop approvals, reusable connectors, background task processing, and tamper-evident audit reporting.

## 2. Problem Statement
Organizations rely on emails and spreadsheets to process approvals such as employee expenses. This causes delays, poor visibility, lack of access control, and no verifiable audit trail.

## 3. Objectives
- Provide secure JWT authentication with Role-Based Access Control (`ADMIN`, `MANAGER`, `EMPLOYEE`).
- Build a structured workflow engine with nested `AND`/`OR` rules and `IF`/`ELSE` branching without `eval()`/`exec()`.
- Support reusable connectors (Email SMTP/IMAP, File CSV/XLSX, Google Sheets, Database, Webhook).
- Implement human-in-the-loop approval pause/resume and rejection handling.
- Ensure reliability with Celery + Redis background processing, exponential backoff retries, and a Dead-Letter Queue (DLQ).
- Maintain immutable, SHA-256 hash-chained audit logs with CSV/JSON export.

## 4. Technology Stack
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Celery
- **Database & Messaging:** PostgreSQL 16, Redis 7
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Axios, React Router, Recharts, Lucide React
- **Security:** Argon2id (`argon2-cffi`), HS256 JWT (`PyJWT`), Fernet encryption (`cryptography`), HMAC-SHA256 webhooks
- **Testing & Deployment:** Pytest, Vitest, React Testing Library, Docker, Docker Compose, Nginx

## 5. System Architecture
```text
React + Nginx (5173)  ──►  FastAPI Backend (8000)  ──►  PostgreSQL 16 (5432)
                                   │
                                   ▼
                              Redis 7 (6379)  ◄──►  Celery Worker
```

## 6. Database Design (Alembic head: `0004_immutable_audit_actor_id`)
11 tables in PostgreSQL: `users`, `revoked_tokens`, `workflows`, `workflow_versions`, `workflow_executions`, `execution_steps`, `approvals`, `connectors`, `audit_logs`, `dead_letter_tasks`, and `alembic_version`.

## 7. Key Modules Implemented
1. **Authentication & RBAC:** `/api/v1/auth/*`, `/api/v1/users/*`, `UsersPage`, and frontend `RoleRoute` guards.
2. **Workflow Engine:** `/api/v1/workflows/*`, `/api/v1/executions/*`, safe rule evaluator (10 operators, nested `AND`/`OR`), idempotency keys, versioning.
3. **Connector Library:** `/api/v1/connectors/*` with Fernet encryption at rest, secret masking (`***`), SSRF blocking, path-traversal blocking, and parameterized SQL.
4. **Human Approvals:** `/api/v1/approvals/*` — pauses in `WAITING_APPROVAL`, resumes remaining actions on approve, fails execution on reject, blocks unauthorized/duplicate decisions.
5. **Audit & DLQ:** `/api/v1/audit-logs/*` (SHA-256 hash chain, PostgreSQL advisory lock, immutable `actor_id` snapshot, CSV/JSON export) and `/api/v1/dead-letters/*` (retry/discard).
6. **Frontend Dashboard:** Live KPI cards, Recharts execution distribution chart, visual workflow step builder, connector/approval/execution/audit/user management pages.

## 8. Actual Verified Test Results
- **Backend (`pytest -v` in Docker Python 3.12):** **31 passed, 0 failed**
  - Phase 2 Foundation & Health: 7 passed
  - Phase 3 Auth & RBAC: 5 passed
  - Phase 4 Workflow Engine & Rule Evaluator: 5 passed
  - Phase 5 Connectors & Approvals: 8 passed
  - Phase 6 + 8.1 Audit Hash-Chain & DLQ (incl. user-deletion immutability regression): 5 passed
  - End-to-End ₹15,000 Expense Approval & Rejection: 1 passed
- **Frontend (`vitest run` + `tsc -b && vite build`):** **3 passed, 0 failed**, production build succeeded with 0 errors.
- **Total:** **34 / 34 tests passed**.

## 9. Limitations & Future Enhancements
- External Gmail SMTP/IMAP and Google Sheets API integrations are verified with mocked tests (live credentials required for external calls).
- Cloud deployment is not yet performed; deployment instructions are provided in `docs/DEPLOYMENT_GUIDE.md`.
- Future work: drag-and-drop canvas builder, scheduled cron triggers, webhook signature UI, and Playwright browser CI tests.

## 10. Conclusion
AutoOps Studio is a complete, Dockerized, tested, and documented Business Process Automation Platform ready for internship demonstration and evaluation.
