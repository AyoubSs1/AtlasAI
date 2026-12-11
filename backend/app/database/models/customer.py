from sqlalchemy import String, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

class Customer(Base):
    __tablename__ = "customers"

    customer_id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True
    )
    customer_unique_id: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )
    customer_zip_code_prefix: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )
    customer_city: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )
    customer_state: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True
    )