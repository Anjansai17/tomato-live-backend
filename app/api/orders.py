from fastapi import APIRouter, Depends, HTTPException, Header, BackgroundTasks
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
    from app.workers.dispatch import dispatch_order_task
    dispatch_order_task.delay(order.id)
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

@router.post("/{order_id}/status")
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

