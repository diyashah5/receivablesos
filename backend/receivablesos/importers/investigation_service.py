from sqlalchemy import select
from sqlalchemy.orm import Session

from receivablesos.models.bank_transaction import BankTransaction
from receivablesos.models.customer import Customer
from receivablesos.models.match_suggestion import MatchSuggestion
from receivablesos.models.review_event import ReviewEvent
from receivablesos.models.tally_receipt import TallyReceipt


def list_investigation_queue(
    db: Session,
    include_resolved: bool = False,
) -> list[dict]:
    """Return bank-credit investigation items without modifying records."""

    transactions = db.scalars(
        select(BankTransaction)
        .where(BankTransaction.direction == "credit")
        .order_by(BankTransaction.txn_date, BankTransaction.id)
    ).all()

    if not transactions:
        return []

    transaction_ids = [transaction.id for transaction in transactions]

    suggestions = db.scalars(
        select(MatchSuggestion)
        .where(MatchSuggestion.bank_transaction_id.in_(transaction_ids))
        .order_by(MatchSuggestion.id)
    ).all()

    suggestion_ids = [suggestion.id for suggestion in suggestions]

    decisions = []
    if suggestion_ids:
        decisions = db.scalars(
            select(ReviewEvent)
            .where(
                ReviewEvent.match_suggestion_id.in_(suggestion_ids),
                ReviewEvent.event_type.in_(("approved", "rejected")),
            )
            .order_by(ReviewEvent.id)
        ).all()

    latest_decision = {}
    for event in decisions:
        latest_decision[event.match_suggestion_id] = event

    receipt_ids = list({
        suggestion.tally_receipt_id for suggestion in suggestions
    })

    receipts = {}
    customers = {}

    if receipt_ids:
        receipt_rows = db.execute(
            select(TallyReceipt, Customer)
            .join(Customer, Customer.id == TallyReceipt.customer_id)
            .where(TallyReceipt.id.in_(receipt_ids))
        ).all()

        for receipt, customer in receipt_rows:
            receipts[receipt.id] = receipt
            customers[customer.id] = customer

    suggestions_by_transaction = {}
    for suggestion in suggestions:
        suggestions_by_transaction.setdefault(
            suggestion.bank_transaction_id, []
        ).append(suggestion)

    results = []

    for transaction in transactions:
        if transaction.parse_status == "unparsed":
            status = "unparsed"
            candidates = []

        elif transaction.last_matched_at is None:
            status = "not_evaluated"
            candidates = []

        else:
            current = [
                suggestion
                for suggestion in suggestions_by_transaction.get(
                    transaction.id, []
                )
                if suggestion.superseded_at is None
            ]

            candidates = []
            for suggestion in current:
                decision = latest_decision.get(suggestion.id)

                if decision and decision.event_type == "rejected":
                    continue

                receipt = receipts[suggestion.tally_receipt_id]
                customer = customers[receipt.customer_id]

                candidates.append({
                    "suggestion": suggestion,
                    "receipt": receipt,
                    "customer": customer,
                    "latest_decision": decision,
                })

            if any(
                item["latest_decision"]
                and item["latest_decision"].event_type == "approved"
                for item in candidates
            ):
                status = "approved"
            elif not candidates:
                status = "unmatched"
            elif (
                len(candidates) > 1
                or any(
                    item["suggestion"].status == "needs_review"
                    for item in candidates
                )
            ):
                status = "needs_review"
            else:
                status = "suggested"

        if include_resolved or status != "approved":
            results.append({
                "transaction": transaction,
                "status": status,
                "candidates": candidates,
            })

    return results
