from pathlib import Path
import shutil

ROOT = Path.cwd()
APP = ROOT / "app"
if not APP.is_dir():
    raise SystemExit("Run this script from the Tomato-Live project root (the folder containing app/).")

(APP / "api").mkdir(parents=True, exist_ok=True)
(APP / "core").mkdir(parents=True, exist_ok=True)
(APP / "models").mkdir(parents=True, exist_ok=True)
(APP / "schemas").mkdir(parents=True, exist_ok=True)

files = {
"app/models/user.py": '''from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func
from app.database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(150), unique=True, nullable=False, index=True)
    phone = Column(String(15), unique=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default="customer")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
''',
"app/models/order.py": '''from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.sql import func
from app.database import Base

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    customer_name = Column(String(100), nullable=False)
    customer_phone = Column(String(15), nullable=False)
    delivery_address = Column(String(255), nullable=False)
    total_amount = Column(Float, nullable=False)
    status = Column(String(30), nullable=False, default="pending")
    rider_id = Column(Integer, ForeignKey("delivery_partners.id"), nullable=True)
    idempotency_key = Column(String(100), unique=True, nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
''',
"app/models/delivery_partner.py": '''from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey, DateTime
from sqlalchemy.sql import func
from app.database import Base

class DeliveryPartner(Base):
    __tablename__ = "delivery_partners"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    vehicle_type = Column(String(50), nullable=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
''',
"app/models/offer.py": '''from sqlalchemy import Column, Integer, String, ForeignKey, DateTime
from sqlalchemy.sql import func
from app.database import Base

class Offer(Base):
    __tablename__ = "rider_offers"
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    rider_id = Column(Integer, ForeignKey("delivery_partners.id"), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
''',
"app/core/security.py": '''import os
from datetime import datetime, timedelta, timezone
from jose import jwt
from passlib.context import CryptContext

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "local-dev-only-change-before-deployment-please")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict) -> str:
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
''',
"app/core/dependencies.py": '''from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from app.database import get_db
from app.models.user import User
from app.core.security import SECRET_KEY, ALGORITHM

bearer = HTTPBearer()

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer),
                      db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub", 0))
    except (JWTError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user

def require_roles(*roles):
    def checker(user: User = Depends(get_current_user)):
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return checker
''',
"app/schemas/user.py": '''from pydantic import BaseModel, EmailStr, Field, ConfigDict

class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    phone: str = Field(min_length=10, max_length=15)
    password: str = Field(min_length=6)

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: EmailStr
    phone: str
    role: str
''',
"app/schemas/order.py": '''from pydantic import BaseModel, Field, ConfigDict

class OrderCreate(BaseModel):
    customer_name: str = Field(min_length=2, max_length=100)
    customer_phone: str = Field(min_length=10, max_length=15)
    delivery_address: str = Field(min_length=5, max_length=255)
    total_amount: float = Field(gt=0)

class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int | None
    customer_name: str
    customer_phone: str
    delivery_address: str
    total_amount: float
    status: str
    rider_id: int | None = None
''',
"app/api/auth.py": '''from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.schemas.user import UserRegister, UserLogin, UserResponse
from app.core.security import hash_password, verify_password, create_access_token
from app.core.dependencies import get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/register", response_model=UserResponse)
def register_user(data: UserRegister, db: Session = Depends(get_db)):
    if db.query(User).filter((User.email == data.email) | (User.phone == data.phone)).first():
        raise HTTPException(status_code=409, detail="Email or phone already registered")
    user = User(name=data.name, email=data.email, phone=data.phone,
                hashed_password=hash_password(data.password), role="customer")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@router.post("/login")
def login_user(data: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email).first()
    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    token = create_access_token({"sub": str(user.id), "role": user.role})
    return {"message": "Login successful", "access_token": token, "token_type": "bearer",
            "user_id": user.id, "email": user.email, "role": user.role}

@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return user
''',
"app/api/orders.py": '''from fastapi import APIRouter, Depends, HTTPException, Header, BackgroundTasks
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.order import Order
from app.models.user import User
from app.models.delivery_partner import DeliveryPartner
from app.models.offer import Offer
from app.schemas.order import OrderCreate, OrderResponse
from app.core.dependencies import get_current_user, require_roles

router = APIRouter(prefix="/orders", tags=["Orders"])
VALID_STATUSES = {"pending", "confirmed", "preparing", "dispatched", "delivered", "cancelled"}

def dispatch_order(order_id: int):
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order or order.rider_id:
            return
        rider = db.query(DeliveryPartner).filter(DeliveryPartner.is_available == True).first()
        if rider:
            db.add(Offer(order_id=order.id, rider_id=rider.id, status="pending"))
            order.status = "confirmed"
            db.commit()
    finally:
        db.close()

@router.post("/", response_model=OrderResponse)
def create_order(data: OrderCreate, background_tasks: BackgroundTasks,
                 idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if idempotency_key:
        old = db.query(Order).filter(Order.idempotency_key == idempotency_key).first()
        if old:
            if old.user_id != user.id:
                raise HTTPException(status_code=409, detail="Idempotency key already used")
            return old
    order = Order(**data.model_dump(), user_id=user.id, idempotency_key=idempotency_key)
    db.add(order)
    db.commit()
    db.refresh(order)
    background_tasks.add_task(dispatch_order, order.id)
    return order

@router.get("/", response_model=list[OrderResponse])
def list_orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(Order)
    if user.role == "customer":
        query = query.filter(Order.user_id == user.id)
    return query.order_by(Order.id.desc()).all()

@router.get("/{order_id}", response_model=OrderResponse)
def get_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order or (user.role == "customer" and order.user_id != user.id):
        raise HTTPException(status_code=404, detail="Order not found")
    return order

@router.patch("/{order_id}/status")
def update_status(order_id: int, status: str, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("admin", "rider"))):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    order.status = status
    db.commit()
    return {"message": "Status updated", "order_id": order.id, "status": order.status}
''',
"app/api/riders.py": '''from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.models.delivery_partner import DeliveryPartner
from app.models.offer import Offer
from app.models.order import Order
from app.core.dependencies import get_current_user

router = APIRouter(prefix="/riders", tags=["Riders"])

class RiderCreate(BaseModel):
    vehicle_type: str = "bike"

class LocationUpdate(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

@router.post("/register")
def register_rider(data: RiderCreate, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    if user.role != "rider":
        raise HTTPException(status_code=403, detail="User account must have rider role")
    rider = db.query(DeliveryPartner).filter(DeliveryPartner.user_id == user.id).first()
    if not rider:
        rider = DeliveryPartner(user_id=user.id, vehicle_type=data.vehicle_type)
        db.add(rider)
    else:
        rider.vehicle_type = data.vehicle_type
    db.commit()
    db.refresh(rider)
    return {"rider_id": rider.id, "vehicle_type": rider.vehicle_type}

@router.post("/{rider_id}/location")
def update_location(rider_id: int, data: LocationUpdate, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    rider = db.query(DeliveryPartner).filter(DeliveryPartner.id == rider_id).first()
    if not rider:
        raise HTTPException(status_code=404, detail="Rider not found")
    if user.role != "admin" and rider.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not your rider account")
    rider.latitude, rider.longitude = data.latitude, data.longitude
    rider.is_available = True
    db.commit()
    return {"message": "Location updated", "rider_id": rider.id}

@router.post("/{rider_id}/offers/{offer_id}/accept")
def accept_offer(rider_id: int, offer_id: int, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    rider = db.query(DeliveryPartner).filter(DeliveryPartner.id == rider_id).first()
    if not rider or rider.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not your rider account")
    offer = db.query(Offer).filter(Offer.id == offer_id, Offer.rider_id == rider_id).first()
    if not offer or offer.status != "pending":
        raise HTTPException(status_code=404, detail="Offer not available")
    offer.status = "accepted"
    order = db.query(Order).filter(Order.id == offer.order_id).first()
    order.rider_id = rider_id
    order.status = "dispatched"
    rider.is_available = False
    db.commit()
    return {"message": "Offer accepted", "order_id": order.id}
''',
"app/api/tracking.py": '''import asyncio, json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.database import get_db, SessionLocal
from app.models.order import Order
from app.models.user import User
from app.models.delivery_partner import DeliveryPartner
from app.core.dependencies import get_current_user

router = APIRouter(prefix="/orders", tags=["Live Tracking"])

@router.get("/{order_id}/track")
async def track_order(order_id: int, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order or (user.role == "customer" and order.user_id != user.id):
        raise HTTPException(status_code=404, detail="Order not found")
    db.close()
    async def events():
        for _ in range(60):
            session = SessionLocal()
            current = session.query(Order).filter(Order.id == order_id).first()
            payload = {"order_id": order_id, "status": current.status if current else "unknown"}
            if current and current.rider_id:
                rider = session.query(DeliveryPartner).filter(DeliveryPartner.id == current.rider_id).first()
                if rider:
                    payload.update({"latitude": rider.latitude, "longitude": rider.longitude})
            session.close()
            yield f"data: {json.dumps(payload)}\\n\\n"
            await asyncio.sleep(5)
    return StreamingResponse(events(), media_type="text/event-stream")
''',
"app/main.py": '''from fastapi import FastAPI
from app.database import Base, engine
from app.models import user, order, delivery_partner, offer
from app.api.auth import router as auth_router
from app.api.orders import router as orders_router
from app.api.riders import router as riders_router
from app.api.tracking import router as tracking_router

app = FastAPI(title="Tomato Live API", version="1.0.0",
              description="Order dispatch and live tracking backend")

@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE orders ADD COLUMN IF NOT EXISTS rider_id INTEGER REFERENCES delivery_partners(id)")
        conn.exec_driver_sql("ALTER TABLE orders ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id)")
conn.exec_driver_sql("UPDATE orders AS o SET user_id = u.id FROM users AS u WHERE o.user_id IS NULL AND o.customer_phone = u.phone")
        conn.exec_driver_sql("ALTER TABLE orders ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(100)")
        conn.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_orders_idempotency_key ON orders(idempotency_key) WHERE idempotency_key IS NOT NULL")

@app.get("/")
def root():
    return {"message": "Tomato Live API is running", "docs": "/docs"}

@app.get("/health")
def health():
    return {"status": "healthy"}

app.include_router(auth_router, prefix="/api")
app.include_router(orders_router, prefix="/api")
app.include_router(riders_router, prefix="/api")
app.include_router(tracking_router, prefix="/api")
'''
}

backup = ROOT / "tomato_live_backup_before_setup"
for rel, content in files.items():
    target = ROOT / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        saved = backup / rel
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, saved)
    target.write_text(content, encoding="utf-8")

for folder in ["app", "app/api", "app/core", "app/models", "app/schemas"]:
    (ROOT / folder / "__init__.py").touch(exist_ok=True)

print("Tomato Live files updated.")
print("app/.env and existing PostgreSQL data were not overwritten.")
print("Backups of replaced files are in tomato_live_backup_before_setup/")
print("NEXT: python -m uvicorn app.main:app --reload")
print("This version uses FastAPI BackgroundTasks for dispatch (not Celery).")
print("SSE tracking is a basic implementation. Test before deployment.")
