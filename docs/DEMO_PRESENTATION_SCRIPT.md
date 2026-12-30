# AutoOps Studio — 10-Minute Demo Presentation Script

## 1. Introduction (1 minute)
> "Good morning/afternoon. My project is **AutoOps Studio**, a full-stack Business Process Automation Platform built with Python, FastAPI, PostgreSQL, Redis, Celery, React, TypeScript, and Docker."

## 2. Problem & Solution (1 minute)
> "In many organizations, approvals like employee expenses are still handled manually through emails and spreadsheets, causing delays and weak audit trails. AutoOps Studio solves this with rule-based workflows, human-in-the-loop approvals, reusable connectors, and tamper-evident audit logs."

## 3. Architecture & Tech Stack (1.5 minutes)
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Recharts (served via Nginx on port `5173`).
- **Backend:** FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (port `8000`, Swagger at `/docs`).
- **Background Jobs:** Celery worker + Redis broker with exponential backoff retries and a Dead-Letter Queue.
- **Database:** PostgreSQL 16 with 11 normalized tables and Alembic migrations up to `0004_immutable_audit_actor_id`.

## 4. Live Demo — ₹15,000 Expense Approval (4 minutes)
1. **Login as Employee** (`employee.demo@example.com` / `DemoPassword!123`) on `http://localhost:5173`.
2. Open **Workflows** and show `Employee Expense Approval Workflow` (`amount > 10000` → Manager Approval → Mark Reimbursed).
3. Show that submitting `₹15,000` pauses execution in **`WAITING_APPROVAL`**.
4. **Login as Manager** (`manager.demo@example.com` / `DemoPassword!123`).
5. Open **Approvals**, review the pending request, add comment `"Approved during manual testing"`, and click **Approve**.
6. Show **Executions** — status moved from `WAITING_APPROVAL` → **`COMPLETED`**.
7. Show **Connectors** (secrets masked as `***`).

## 5. Security, Audit & Reliability (1.5 minutes)
- **Login as Admin** (`admin.demo@example.com` / `DemoPassword!123`).
- Open **Audit & DLQ**:
  - Click **Verify Integrity** to verify the SHA-256 hash chain.
  - Mention **Export CSV** for compliance reporting.
  - Show the **Dead-Letter Queue** with retry/discard controls.
- Open **Users & Roles** to demonstrate RBAC management.

## 6. Testing & Conclusion (1 minute)
> "All 34 automated tests (31 backend Pytest + 3 frontend Vitest) pass, the frontend production build succeeds with zero errors, and all 5 services run in Docker Compose. Thank you — I'm happy to take questions."
