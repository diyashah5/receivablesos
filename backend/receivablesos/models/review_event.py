from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from receivablesos.db.base import Base


class ReviewEvent(Base):
    __tablename__ = "review_event"

    __table_args__ = (
        CheckConstraint(
            "event_type IN ('note', 'approved', 'rejected')",
            name="ck_review_event_type",
        ),
        CheckConstraint(
            "reason IS NULL OR reason IN "
            "('wrong_amount', 'wrong_customer', 'wrong_receipt', "
            "'duplicate', 'other')",
            name="ck_review_event_reason",
        ),
        CheckConstraint(
            "(event_type = 'rejected' AND reason IS NOT NULL) "
            "OR (event_type != 'rejected' AND reason IS NULL)",
            name="ck_review_event_rejection_reason",
        ),
        CheckConstraint(
            "reason != 'other' OR "
            "(note IS NOT NULL AND length(trim(note)) > 0)",
            name="ck_review_event_other_note",
        ),
        CheckConstraint(
            "event_type != 'note' OR "
            "(note IS NOT NULL AND length(trim(note)) > 0)",
            name="ck_review_event_note_required",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    match_suggestion_id: Mapped[int] = mapped_column(
        ForeignKey("match_suggestion.id"),
        nullable=False,
    )

    bank_transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("bank_transaction.id"),
    )
    tally_receipt_id: Mapped[int | None] = mapped_column(
        ForeignKey("tally_receipt.id"),
    )
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    actor: Mapped[str] = mapped_column(String(255), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(30))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
