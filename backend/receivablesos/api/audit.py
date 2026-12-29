from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from receivablesos.api.dependencies import get_db
from receivablesos.models import (
    BankTransaction,
    Customer,
    MatchSuggestion,
    ReviewEvent,
    TallyReceipt,
)

router = APIRouter(prefix="/review-events", tags=["audit"])


@router.get("")
def list_review_events(
    event_type: Literal["note", "approved", "rejected"] | None = None,
    limit: int = Query(default=200, ge=1),
    db: Session = Depends(get_db),
):
    statement = (
        select(ReviewEvent, MatchSuggestion, BankTransaction,
               TallyReceipt, Customer)
        .join(
            MatchSuggestion,
            ReviewEvent.match_suggestion_id == MatchSuggestion.id,
        )
        .join(
            BankTransaction,
            MatchSuggestion.bank_transaction_id == BankTransaction.id,
        )
        .join(
            TallyReceipt,
            MatchSuggestion.tally_receipt_id == TallyReceipt.id,
        )
        .join(Customer, TallyReceipt.customer_id == Customer.id)
        .order_by(ReviewEvent.created_at.desc(), ReviewEvent.id.desc())
        .limit(limit)
    )

    if event_type is not None:
        statement = statement.where(ReviewEvent.event_type == event_type)

    rows = db.execute(statement).all()

    return [
        {
            "id": event.id,
            "event_type": event.event_type,
            "actor": event.actor,
            "reason": event.reason,
            "note": event.note,
            "created_at": event.created_at.isoformat(),
            "suggestion_id": event.match_suggestion_id,
            "bank_transaction": {
                "id": transaction.id,
                "txn_date": transaction.txn_date.isoformat(),
                "amount": str(transaction.amount),
                "narration": transaction.narration_raw,
            },
            "receipt": {
                "voucher_type": receipt.voucher_type,
                "voucher_no": receipt.voucher_no,
                "customer": customer.ledger_name,
            },
        }
        for event, suggestion, transaction, receipt, customer in rows
    ]
