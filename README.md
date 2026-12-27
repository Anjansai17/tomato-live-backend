# Tomato Live — Order Dispatch & Live Tracking API

Backend project using FastAPI, PostgreSQL, SQLAlchemy, Celery/Redis, and Server-Sent Events (SSE).

## Features
- JWT authentication and role-based access.
- Order creation and retrieval.
- Idempotency support through the `Idempotency-Key` header (verify in the route).
- Rider location updates and dispatch-offer acceptance.
- Celery background dispatch worker using Redis.
- SSE endpoint for live order tracking.
- Interactive API documentation at `/docs`.

## Local setup (Windows PowerShell)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Configure `app/.env` with your own values:
```env
DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DATABASE
JWT_SECRET_KEY=use-a-long-random-secret
REDIS_URL=redis://localhost:6379/0
```
Never commit `.env`, passwords, JWT secrets, or tokens.

Start the API:
```powershell
python -m uvicorn app.main:app --reload
```
Start the worker in a second terminal (Redis must be running):
```powershell
celery -A app.celery_app.celery_app worker --loglevel=INFO --pool=solo
```
Open `http://127.0.0.1:8000/docs`.

## Expected assignment operations
Check `/docs` for the exact paths and methods exposed by this codebase:
- Create order with `Idempotency-Key`.
- Update order status.
- Rider location ping (target interval: 5 seconds).
- Rider accepts an offer.
- Retrieve order details.
- Stream live order tracking.

If status update currently uses PATCH, add a POST route alias if the assignment explicitly requires POST.

## Architecture
See [ARCHITECTURE.md](ARCHITECTURE.md).

## Deployment
`render.yaml` is a starting blueprint. Create PostgreSQL and Redis services in your hosting provider, then configure `DATABASE_URL`, `REDIS_URL`, and `JWT_SECRET_KEY` for both the API and worker. Verify `/health`, `/docs`, authentication, order creation, dispatch, and tracking after deployment.

## AI usage
AI assistance was used for planning, code scaffolding, debugging, and documentation. The author must review, test, and understand all submitted code.\n