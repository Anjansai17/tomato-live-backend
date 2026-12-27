
# Tomato Live final setup helper.
# Run from the project root: python tomato_live_finish.py
# Makes backups before edits. Never overwrites app/.env or database contents.

from pathlib import Path
import shutil, sys, compileall
from datetime import datetime

ROOT = Path.cwd()
APP = ROOT / "app"
if not APP.exists() or not (APP / "main.py").exists():
    print("ERROR: Run this script from the Tomato-Live project root.")
    sys.exit(1)

BACKUP = ROOT / ("tomato_live_finish_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
BACKUP.mkdir(exist_ok=True)

def backup(path):
    if path.exists():
        dest = BACKUP / path.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)

def write_file(rel, content):
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    backup(path)
    path.write_text(content.strip() + "\\n", encoding="utf-8")
    print("Wrote:", rel)

write_file("app/celery_app.py", r'''
import os
from celery import Celery

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
celery_app = Celery(
    "tomato_live",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["app.workers.dispatch"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_track_started=True,
    broker_connection_retry_on_startup=True,
)
''')

write_file("app/workers/dispatch.py", r'''
from app.celery_app import celery_app

@celery_app.task(name="tomato_live.dispatch_order")
def dispatch_order_task(order_id: int):
    # Run database work inside the worker, not inside the HTTP request.
    from app.database import SessionLocal
    from app.models.order import Order
    from app.models.offer import Offer
    from app.models.delivery_partner import DeliveryPartner

    db = SessionLocal()
    try:
        order = db.query(Order).filter(Order.id == order_id).first()
        if order is None:
            return {"ok": False, "reason": "order_not_found", "order_id": order_id}

        existing = db.query(Offer).filter(
            Offer.order_id == order_id, Offer.status == "pending"
        ).first()
        if existing:
            return {"ok": True, "reason": "offer_already_exists", "order_id": order_id}

        rider = db.query(DeliveryPartner).filter(
            DeliveryPartner.availability == "available"
        ).order_by(DeliveryPartner.id.asc()).first()

        if rider is None:
            order.status = "pending"
            db.commit()
            return {"ok": True, "reason": "no_available_rider", "order_id": order_id}

        offer = Offer(order_id=order_id, rider_id=rider.id, status="pending")
        db.add(offer)
        order.rider_id = rider.id
        order.status = "confirmed"
        db.commit()
        return {"ok": True, "order_id": order_id, "rider_id": rider.id, "offer_id": offer.id}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
''')

req = ROOT / "requirements.txt"
req_text = req.read_text(encoding="utf-8") if req.exists() else ""
additions = []
if "celery" not in req_text.lower():
    additions.append("celery[redis]>=5.3,<6")
if "redis" not in req_text.lower():
    additions.append("redis>=5,<7")
if additions:
    backup(req)
    req.write_text(req_text.rstrip() + ("\\n" if req_text.strip() else "") +
                   "\\n".join(additions) + "\\n", encoding="utf-8")
    print("Updated: requirements.txt")

write_file("render.yaml", r'''
services:
  - type: web
    name: tomato-live-api
    runtime: python
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT
    healthCheckPath: /health
    envVars:
      - key: DATABASE_URL
        sync: false
      - key: JWT_SECRET_KEY
        generateValue: true
      - key: REDIS_URL
        sync: false
  - type: worker
    name: tomato-live-worker
    runtime: python
    buildCommand: pip install -r requirements.txt
    startCommand: celery -A app.celery_app.celery_app worker --loglevel=INFO
    envVars:
      - key: DATABASE_URL
        sync: false
      - key: REDIS_URL
        sync: false
''')

write_file("README.md", r'''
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
AI assistance was used for planning, code scaffolding, debugging, and documentation. The author must review, test, and understand all submitted code.
''')

write_file("ARCHITECTURE.md", r'''
# Architecture — Tomato Live

```text
Customer
   |
   v
FastAPI Order API -----> PostgreSQL
   |                         ^
   | enqueue order id        | worker reads/writes orders and offers
   v                         |
Redis broker ---> Celery Dispatch Worker
                         |
                         v
                  Rider Offer / Assignment

Rider client ---> Location API ---> PostgreSQL
Customer client <--- SSE Tracking API <--- order + latest rider location
```

## Components
- FastAPI: authentication, order, rider, tracking endpoints, and OpenAPI docs.
- PostgreSQL: users, orders, delivery partners, and rider offers.
- Redis: Celery broker and result backend.
- Celery worker: dispatches orders outside the HTTP request lifecycle.
- SSE: streams server-to-client tracking updates.

## Data model
- `users`: identities, contact details, password hashes, roles.
- `orders`: customer/order details, status, optional rider assignment, idempotency key.
- `delivery_partners`: rider profile, availability, latest coordinates.
- `rider_offers`: offers connecting a rider to an order.

## Design decisions
1. Idempotency keys prevent duplicate order creation on client retries.
2. Dispatch work is queued so the HTTP request does not wait for rider selection.
3. Rider clients should send location updates every five seconds.
4. SSE is suitable for one-way live tracking; WebSockets are an option for bidirectional messaging.
5. Role checks protect rider/admin operations; public registration should default to customer.

## Trade-offs
Celery/Redis improves separation and retry capability but requires a broker and worker process. SSE is simpler than WebSockets for server-to-client updates, but clients need reconnect handling. Production needs persistent PostgreSQL, Redis, HTTPS, secret environment variables, and monitoring.
''')

gitignore = ROOT / ".gitignore"
gi = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
rules = ["app/.env", ".env", ".venv/", "__pycache__/", "*.py[cod]", ".pytest_cache/"]
new_rules = [x for x in rules if x not in gi.splitlines()]
if new_rules:
    backup(gitignore)
    gitignore.write_text(gi.rstrip() + ("\\n" if gi.strip() else "") +
                         "\\n".join(new_rules) + "\\n", encoding="utf-8")
    print("Updated: .gitignore")

# Conservative patch: only replace the known BackgroundTasks call if exact text matches.
orders_file = APP / "api" / "orders.py"
celery_wired = False
if orders_file.exists():
    src = orders_file.read_text(encoding="utf-8")
    old = "background_tasks.add_task(dispatch_order, order.id)"
    if old in src:
        patched = src.replace(
            old,
            "from app.workers.dispatch import dispatch_order_task\\n    dispatch_order_task.delay(order.id)"
        )
        backup(orders_file)
        orders_file.write_text(patched, encoding="utf-8")
        celery_wired = True
        print("Patched orders.py to enqueue Celery task.")
    elif "dispatch_order_task.delay" in src:
        celery_wired = True

syntax_ok = compileall.compile_dir(str(APP), quiet=1)
print("\\n=== FINISH HELPER REPORT ===")
print("Backup:", BACKUP.name)
print("app/.env preserved:", (APP / ".env").exists())
print("Python syntax check:", "PASSED" if syntax_ok else "FAILED")
print("Celery dispatch connected to order route:", "YES" if celery_wired else "NOT AUTO-CONNECTED")
if not celery_wired:
    print("Inspect app/api/orders.py; its dispatch call did not match the safe auto-patch.")
print("\\nNEXT COMMANDS:")
print("pip install -r requirements.txt")
print("python -m uvicorn app.main:app --reload")
print("In another terminal, after Redis is running:")
print("celery -A app.celery_app.celery_app worker --loglevel=INFO --pool=solo")
print("This helper does NOT deploy or push to GitHub. Test every endpoint in /docs.")
