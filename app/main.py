
from fastapi import FastAPI

from app.database import Base, engine
from app.models import user, order, delivery_partner, offer

from app.api.auth import router as auth_router
from app.api.orders import router as orders_router
from app.api.riders import router as riders_router
from app.api.tracking import router as tracking_router

app = FastAPI(
    title="Tomato Live API",
    version="1.0.0",
    description="Order dispatch and live tracking backend"
)


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        conn.exec_driver_sql(
            "ALTER TABLE orders ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id)"
        )
        conn.exec_driver_sql(
            "UPDATE orders AS o SET user_id = u.id FROM users AS u "
            "WHERE o.user_id IS NULL AND o.customer_phone = u.phone"
        )
        conn.exec_driver_sql(
            "ALTER TABLE orders ADD COLUMN IF NOT EXISTS rider_id INTEGER REFERENCES delivery_partners(id)"
        )
        conn.exec_driver_sql(
            "ALTER TABLE orders ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(100)"
        )
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_orders_idempotency_key "
            "ON orders(idempotency_key) WHERE idempotency_key IS NOT NULL"
        )


@app.get("/")
def root():
    return {
        "message": "Tomato Live API is running",
        "docs": "/docs"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


app.include_router(auth_router, prefix="/api")
app.include_router(orders_router, prefix="/api")
app.include_router(riders_router, prefix="/api")
app.include_router(tracking_router, prefix="/api")
