from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from receivablesos.api.dependencies import get_db
from receivablesos.importers.investigation_service import (
    list_investigation_queue,
)

router = APIRouter(prefix="/investigation", tags=["investigation"])


@router.get("")
def get_investigation_queue(
    include_resolved: bool = False,
    db: Session = Depends(get_db),
):
    items = list_investigation_queue(
        db,
        include_resolved=include_resolved,
    )

    results = []

    for item in items:
        transaction = item["transaction"]

        candidates = []
        for candidate in item["candidates"]:
            suggestion = candidate["suggestion"]
            receipt = candidate["receipt"]
            customer = candidate["customer"]
            decision = candidate["latest_decision"]

            candidates.append({
                "suggestion": {
                    "id": suggestion.id,
                    "status": suggestion.status,
                    "band": suggestion.band,
                    "evidence": suggestion.evidence,
                    "created_at": suggestion.created_at.isoformat(),
                },
                "receipt": {
                    "id": receipt.id,
                    "fy": receipt.fy,
                    "voucher_type": receipt.voucher_type,
                    "voucher_no": receipt.voucher_no,
                    "voucher_date": receipt.voucher_date.isoformat(),
                    "amount": str(receipt.amount),
                    "instrument_number": receipt.instrument_number,
                    "counter_ledger_name": receipt.counter_ledger_name,
                },
                "customer": {
                    "id": customer.id,
                    "ledger_name": customer.ledger_name,
                },
                "latest_decision": (
                    {
                        "event_type": decision.event_type,
                        "actor": decision.actor,
                        "reason": decision.reason,
                        "note": decision.note,
                        "created_at": decision.created_at.isoformat(),
                    }
                    if decision
                    else None
                ),
            })

        results.append({
            "transaction": {
                "id": transaction.id,
                "txn_date": transaction.txn_date.isoformat(),
                "amount": str(transaction.amount),
                "direction": transaction.direction,
                "narration": transaction.narration_raw,
                "bank_ref": transaction.bank_ref,
                "balance": (
                    str(transaction.balance)
                    if transaction.balance is not None
                    else None
                ),
                "parse_status": transaction.parse_status,
                "last_matched_at": (
                    transaction.last_matched_at.isoformat()
                    if transaction.last_matched_at
                    else None
                ),
            },
            "status": item["status"],
            "candidates": candidates,
        })

    return results
