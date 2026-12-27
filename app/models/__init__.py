
from app.database import engine, Base

# Import all database models
from app.models.order import Order
from app.models.user import User
from app.models.delivery_partner import DeliveryPartner

print("Creating database tables...")

Base.metadata.create_all(bind=engine)

print("Database tables created successfully!")
