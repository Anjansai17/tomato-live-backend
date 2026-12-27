from fastapi import APIRouter, Depends, HTTPException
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
