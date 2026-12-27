from pydantic import BaseModel, Field, ConfigDict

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
