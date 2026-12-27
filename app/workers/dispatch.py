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
            DeliveryPartner.is_available == True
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

