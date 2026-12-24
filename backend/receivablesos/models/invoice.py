
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from receivablesos.db.base import Base


class Invoice(Base):
    __tablename__ = "invoice"

    __table_args__ = (
        UniqueConstraint(
            "fy",
            "voucher_type",
            "voucher_no",
            name="uq_invoice_voucher_identity",
        ),
        CheckConstraint("amount > 0", name="ck_invoice_amount_positive"),
        CheckConstraint("fy >= 2000", name="ck_invoice_fy_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customer.id"),
        nullable=False,
    )
    fy: Mapped[int] = mapped_column(Integer, nullable=False)
    voucher_type: Mapped[str] = mapped_column(String(50), nullable=False)
    voucher_no: Mapped[str] = mapped_column(String(100), nullable=False)
    voucher_date: Mapped[date] = mapped_column(Date, nullable=False)
    bill_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    import_file_id: Mapped[int] = mapped_column(
        ForeignKey("import_file.id"),
        nullable=False,
    )
