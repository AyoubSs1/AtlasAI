from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class OrderPayment(Base):
    __tablename__ = "order_payments"

    order_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("orders.order_id"), primary_key=True
    )
    payment_sequential: Mapped[int] = mapped_column(primary_key=True)
    payment_type: Mapped[str | None] = mapped_column(String(30))
    payment_installments: Mapped[int | None]
    payment_value: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
