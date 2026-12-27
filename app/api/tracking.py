import asyncio, json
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
            yield f"data: {json.dumps(payload)}\n\n"
            await asyncio.sleep(5)
    return StreamingResponse(events(), media_type="text/event-stream")
