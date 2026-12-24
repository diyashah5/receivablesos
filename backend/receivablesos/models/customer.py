
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from receivablesos.db.base import Base


class Customer(Base):
    __tablename__ = "customer"

    id: Mapped[int] = mapped_column(primary_key=True)
    ledger_name: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
    )
