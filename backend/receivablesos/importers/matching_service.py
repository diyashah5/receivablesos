from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from receivablesos.importers.matching import (
    RULE_VERSION,
    calculate_evidence_hash,
    evaluate_candidates,
)
from receivablesos.models import (
    BankTransaction,
    MatchSuggestion,
    ReviewEvent,
    TallyReceipt,
)


@dataclass(frozen=True)
class MatchingResult:
    transactions_evaluated: int
    suggestions_created: int


def run_matching(
    db: Session,
    date_window_days: int = 3,
    force: bool = False,
) -> MatchingResult:
    """Evaluate pending bank credits and persist suggestions.

    Expects a fresh Session with no active transaction.
    Forced runs re-evaluate previously processed credits while
    retaining suggestion history.
    """

    if date_window_days < 0:
        raise ValueError("date_window_days cannot be negative")

    with db.begin():
        transaction_query = (
            select(BankTransaction)
            .where(
                BankTransaction.direction == "credit",
                BankTransaction.parse_status == "ok",
            )
            .order_by(BankTransaction.id)
        )

        if not force:
            transaction_query = transaction_query.where(
                BankTransaction.last_matched_at.is_(None)
            )

        transactions = list(db.scalars(transaction_query))

        receipts = list(
            db.scalars(
                select(TallyReceipt).where(
                    TallyReceipt.is_bank.is_(True)
                )
            )
        )

        evaluated_at = datetime.now(timezone.utc)
        suggestions_created = 0

        for transaction in transactions:
            candidates = evaluate_candidates(
                transaction,
                receipts,
                date_window_days=date_window_days,
            )

            candidate_by_receipt = {
                candidate.tally_receipt_id: candidate
                for candidate in candidates
            }

            existing = list(
                db.scalars(
                    select(MatchSuggestion).where(
                        MatchSuggestion.bank_transaction_id
                        == transaction.id
                    )
                )
            )

            latest_decisions = {}
            if existing:
                decision_events = db.scalars(
                    select(ReviewEvent)
                    .where(
                        ReviewEvent.match_suggestion_id.in_(
                            [item.id for item in existing]
                        ),
                        ReviewEvent.event_type.in_(("approved", "rejected")),
                    )
                    .order_by(ReviewEvent.id.desc())
                )
                for event in decision_events:
                    latest_decisions.setdefault(
                        event.match_suggestion_id,
                        event.event_type,
                    )

            rejected_suggestion_ids = {
                suggestion_id
                for suggestion_id, decision in latest_decisions.items()
                if decision == "rejected"
            }
            has_active_approval = any(
                item.superseded_at is None
                and latest_decisions.get(item.id) == "approved"
                for item in existing
            )

            if has_active_approval:
                continue

            existing_by_key = {}
            for item in existing:
                key = (
                    item.tally_receipt_id,
                    calculate_evidence_hash(item.evidence),
                )
                existing_by_key.setdefault(key, []).append(item)

            active_by_receipt = {
                item.tally_receipt_id: item
                for item in existing
                if item.superseded_at is None
            }

            # Supersede active suggestions whose evidence is no longer
            # current or whose candidate no longer qualifies.
            for item in active_by_receipt.values():
                candidate = candidate_by_receipt.get(
                    item.tally_receipt_id
                )

                if candidate is None:
                    item.superseded_at = evaluated_at
                    continue

                new_hash = calculate_evidence_hash(candidate.evidence)
                existing_hash = calculate_evidence_hash(item.evidence)

                if existing_hash != new_hash:
                    item.superseded_at = evaluated_at

            for candidate in candidates:
                evidence_hash = calculate_evidence_hash(
                    candidate.evidence
                )
                key = (candidate.tally_receipt_id, evidence_hash)

                existing_items = existing_by_key.get(key, [])

                if existing_items:
                    # Never reuse evidence if any historical version
                    # with this financial evidence was rejected.
                    if any(
                        item.id in rejected_suggestion_ids
                        for item in existing_items
                    ):
                        continue

                    existing_item = next(
                        (
                            item for item in existing_items
                            if item.superseded_at is None
                        ),
                        existing_items[0],
                    )

                    # Reuse identical historical evidence instead of
                    # violating the database uniqueness constraint.
                    existing_item.status = candidate.status
                    existing_item.band = candidate.band
                    existing_item.evidence = candidate.evidence
                    existing_item.rule_version = RULE_VERSION
                    existing_item.superseded_at = None
                    continue

                suggestion = MatchSuggestion(
                    bank_transaction_id=transaction.id,
                    tally_receipt_id=candidate.tally_receipt_id,
                    status=candidate.status,
                    band=candidate.band,
                    evidence=candidate.evidence,
                    rule_version=RULE_VERSION,
                    evidence_hash=evidence_hash,
                )
                db.add(suggestion)
                suggestions_created += 1

            transaction.last_matched_at = evaluated_at

        db.flush()

        return MatchingResult(
            transactions_evaluated=len(transactions),
            suggestions_created=suggestions_created,
        )
