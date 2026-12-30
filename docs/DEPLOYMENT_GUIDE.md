# AutoOps Studio — Deployment Guide

## 1. System Requirements
- **OS:** Windows 10/11, macOS, or Linux
- **Docker Desktop** (with Docker Compose v2)
- **Git**
- **Recommended resources:** 4 GB RAM, 10 GB free disk space
- **Ports:** `5173` (Frontend), `8000` (Backend API), `5432` (PostgreSQL), `6379` (Redis)

## 2. Environment Configuration
1. Copy the example environment file:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Update `.env` with strong secrets (`POSTGRES_PASSWORD`, `SECRET_KEY`, `AUDIT_SIGNING_KEY`).
   Never commit `.env` to Git.

## 3. Build & Start Services
```powershell
docker compose up --build -d
```
Verify all 5 containers are running:
```powershell
docker compose ps
```
Expected services: `autoops_frontend`, `autoops_backend`, `autoops_celery_worker`, `autoops_postgres` (healthy), `autoops_redis` (healthy).

## 4. Database Migrations (Alembic)
Migrations run automatically on `autoops_backend` startup. To run or inspect manually:
```powershell
docker compose exec backend alembic current
docker compose exec backend alembic upgrade head
```

## 5. Health Verification
- Frontend: http://localhost:5173
- Backend Swagger Docs: http://localhost:8000/docs
- API Health: http://localhost:8000/api/v1/health
- Database Health: http://localhost:8000/api/v1/health/database
- Redis Health: http://localhost:8000/api/v1/health/redis

## 6. Stop & Restart Commands
```powershell
docker compose stop
docker compose start
docker compose restart backend frontend
docker compose down          # stops containers, preserves DB/Redis volumes
```

## 7. Backup & Restore (PostgreSQL)
**Backup:**
```powershell
docker compose exec -T postgres pg_dump -U autoops autoops_studio > backup.sql
```
**Restore:**
```powershell
Get-Content backup.sql | docker compose exec -T postgres psql -U autoops autoops_studio
```

## 8. Troubleshooting
- **Port 8000 already in use:** Stop the conflicting local service or update the port mapping in `docker-compose.yml`.
- **Docker daemon unavailable:** Open Docker Desktop and wait until it shows *Engine running*.
- **View logs:** `docker compose logs -f backend` or `docker compose logs -f celery_worker`.
- **Nginx 404 on frontend routes:** Handled by `infra/nginx.conf` SPA fallback (`try_files $uri $uri/ /index.html;`).
