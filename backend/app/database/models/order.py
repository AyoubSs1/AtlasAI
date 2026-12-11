from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Order(Base):
    __tablename__ = "orders"

    order_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    customer_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("customers.customer_id")
    )
    order_status: Mapped[str | None] = mapped_column(String(30))
    order_purchase_timestamp: Mapped[datetime | None]
    order_approved_at: Mapped[datetime | None]
    order_delivered_carrier_date: Mapped[datetime | None]
    order_delivered_customer_date: Mapped[datetime | None]
    order_estimated_delivery_date: Mapped[datetime | None]
