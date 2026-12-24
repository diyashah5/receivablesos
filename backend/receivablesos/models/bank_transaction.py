
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from receivablesos.db.base import Base


class BankTransaction(Base):
    __tablename__ = "bank_transaction"

    __table_args__ = (
        UniqueConstraint(
            "import_file_id",
            "source_row_no",
            name="uq_bank_transaction_source_row",
        ),
        CheckConstraint(
            "amount > 0",
            name="ck_bank_transaction_amount_positive",
        ),
        CheckConstraint(
            "direction IN ('credit', 'debit')",
            name="ck_bank_transaction_direction",
        ),
        CheckConstraint(
            "parse_status IN ('ok', 'unparsed')",
            name="ck_bank_transaction_parse_status",
        ),
        CheckConstraint(
            "source_row_no > 0",
            name="ck_bank_transaction_source_row",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    import_file_id: Mapped[int] = mapped_column(
        ForeignKey("import_file.id"),
        nullable=False,
    )
    source_row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    txn_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    direction: Mapped[str] = mapped_column(String(10), nullable=False)
    narration_raw: Mapped[str] = mapped_column(Text, nullable=False)
    bank_ref: Mapped[str | None] = mapped_column(String(255))
    balance: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    parse_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ok",
    )
    last_matched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )
