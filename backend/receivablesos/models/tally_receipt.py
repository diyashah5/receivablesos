from decimal import Decimal
from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Numeric,
)
from sqlalchemy.orm import Mapped, mapped_column

from receivablesos.db.base import Base


class TallyReceipt(Base):
    __tablename__ = "tally_receipt"

    __table_args__ = (
        UniqueConstraint(
            "fy",
            "voucher_type",
            "voucher_no",
            name="uq_tally_receipt_voucher_identity",
        ),
        UniqueConstraint(
            "tally_guid",
            name="uq_tally_receipt_tally_guid",
        ),
        CheckConstraint("amount > 0", name="ck_tally_receipt_amount_positive"),
        CheckConstraint("fy >= 2000", name="ck_tally_receipt_fy_valid"),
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
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    instrument_number: Mapped[str | None] = mapped_column(String(100))
    tally_guid: Mapped[str] = mapped_column(String(100), nullable=False)
    counter_ledger_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_bank: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    import_file_id: Mapped[int] = mapped_column(
        ForeignKey("import_file.id"),
        nullable=False,
    )
    source_row_no: Mapped[int] = mapped_column(Integer, nullable=False)
