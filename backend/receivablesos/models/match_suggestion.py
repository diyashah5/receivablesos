
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from receivablesos.db.base import Base


class MatchSuggestion(Base):
    __tablename__ = "match_suggestion"

    __table_args__ = (
        UniqueConstraint(
            "bank_transaction_id",
            "tally_receipt_id",
            "evidence_hash",
            name="uq_match_suggestion_evidence",
        ),
        CheckConstraint(
            "status IN ('suggested', 'needs_review')",
            name="ck_match_suggestion_status",
        ),
        CheckConstraint(
            "band IN ('strong', 'medium', 'low')",
            name="ck_match_suggestion_band",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bank_transaction_id: Mapped[int] = mapped_column(
        ForeignKey("bank_transaction.id"),
        nullable=False,
    )
    tally_receipt_id: Mapped[int] = mapped_column(
        ForeignKey("tally_receipt.id"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    band: Mapped[str] = mapped_column(String(10), nullable=False)
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False)
    rule_version: Mapped[str] = mapped_column(String(50), nullable=False)
    evidence_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    superseded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )
