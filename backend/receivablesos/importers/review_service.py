from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from receivablesos.models import MatchSuggestion, ReviewEvent


VALID_REJECTION_REASONS = {
    "wrong_amount",
    "wrong_customer",
    "wrong_receipt",
    "duplicate",
    "other",
}


class ReviewError(ValueError):
    """Base error for invalid review actions."""


class ReviewNotFoundError(ReviewError):
    """Raised when a match suggestion does not exist."""


class InvalidReviewActionError(ReviewError):
    """Raised when a review action is not allowed."""


def _get_current_suggestion(db: Session, suggestion_id: int):
    suggestion = db.get(MatchSuggestion, suggestion_id)

    if suggestion is None:
        raise ReviewNotFoundError(
            f"Match suggestion {suggestion_id} was not found."
        )

    if suggestion.superseded_at is not None:
        raise InvalidReviewActionError(
            "This suggestion has been superseded and cannot be reviewed."
        )

    return suggestion


def _latest_decision(db: Session, suggestion_id: int):
    return db.scalar(
        select(ReviewEvent)
        .where(
            ReviewEvent.match_suggestion_id == suggestion_id,
            ReviewEvent.event_type.in_(("approved", "rejected")),
        )
        .order_by(ReviewEvent.id.desc())
        .limit(1)
    )


def _record_event(
    db: Session,
    suggestion_id: int,
    actor: str,
    event_type: str,
    reason: str | None = None,
    note: str | None = None,
    bank_transaction_id: int | None = None,
    tally_receipt_id: int | None = None,
) -> int:
    actor = actor.strip()
    if not actor:
        raise InvalidReviewActionError("Actor is required.")

    event = ReviewEvent(
        match_suggestion_id=suggestion_id,
        event_type=event_type,
        actor=actor,
        reason=reason,
        note=note.strip() if note else None,
        bank_transaction_id=bank_transaction_id,
        tally_receipt_id=tally_receipt_id,
    )
    db.add(event)
    db.flush()
    return event.id


def add_review_note(
    db: Session,
    suggestion_id: int,
    actor: str,
    note: str,
) -> int:
    if not note or not note.strip():
        raise InvalidReviewActionError("A non-empty note is required.")

    with db.begin():
        _get_current_suggestion(db, suggestion_id)

        return _record_event(
            db,
            suggestion_id,
            actor,
            "note",
            note=note,
        )


def approve_match(
    db: Session,
    suggestion_id: int,
    actor: str,
) -> int:
    with db.begin():
        suggestion = _get_current_suggestion(db, suggestion_id)

        previous_decision = _latest_decision(db, suggestion_id)
        if previous_decision is not None:
            raise InvalidReviewActionError(
                f"This suggestion already has a "
                f"{previous_decision.event_type} decision."
            )

        conflicting_events = db.execute(
            select(ReviewEvent, MatchSuggestion)
            .join(
                MatchSuggestion,
                ReviewEvent.match_suggestion_id == MatchSuggestion.id,
            )
            .where(
                ReviewEvent.event_type.in_(("approved", "rejected")),
                or_(
                    MatchSuggestion.bank_transaction_id
                    == suggestion.bank_transaction_id,
                    MatchSuggestion.tally_receipt_id
                    == suggestion.tally_receipt_id,
                ),
            )
            .order_by(ReviewEvent.id.desc())
        ).all()

        latest_decisions = {}
        for event, other_suggestion in conflicting_events:
            latest_decisions.setdefault(other_suggestion.id, event)

        for other_id, event in latest_decisions.items():
            if other_id != suggestion_id and event.event_type == "approved":
                raise InvalidReviewActionError(
                    "This bank credit or Tally receipt is already "
                    "part of another approved match."
                )

        return _record_event(
            db,
            suggestion_id,
            actor,
            "approved",
            bank_transaction_id=suggestion.bank_transaction_id,
            tally_receipt_id=suggestion.tally_receipt_id,
        )


def reject_match(
    db: Session,
    suggestion_id: int,
    actor: str,
    reason: str,
    note: str | None = None,
) -> int:
    if reason not in VALID_REJECTION_REASONS:
        raise InvalidReviewActionError("Invalid rejection reason.")

    if reason == "other" and (not note or not note.strip()):
        raise InvalidReviewActionError(
            "A note is required when the rejection reason is 'other'."
        )

    with db.begin():
        _get_current_suggestion(db, suggestion_id)

        previous_decision = _latest_decision(db, suggestion_id)
        if previous_decision is not None:
            raise InvalidReviewActionError(
                f"This suggestion already has a "
                f"{previous_decision.event_type} decision."
            )

        return _record_event(
            db,
            suggestion_id,
            actor,
            "rejected",
            reason=reason,
            note=note,
        )


def list_review_queue(db: Session, include_decided: bool = False):
    """Return suggestions with statuses derived from review events."""
    suggestions = list(
        db.scalars(
            select(MatchSuggestion).order_by(MatchSuggestion.id)
        )
    )

    if not suggestions:
        return []

    events = db.scalars(
        select(ReviewEvent)
        .where(
            ReviewEvent.match_suggestion_id.in_(
                [item.id for item in suggestions]
            ),
            ReviewEvent.event_type.in_(("approved", "rejected")),
        )
        .order_by(ReviewEvent.id.desc())
    )

    latest_decisions = {}
    for event in events:
        latest_decisions.setdefault(event.match_suggestion_id, event)

    queue = []

    for suggestion in suggestions:
        decision = latest_decisions.get(suggestion.id)

        if suggestion.superseded_at is not None:
            status = "superseded"
        elif decision is not None:
            status = decision.event_type
        else:
            status = suggestion.status

        if not include_decided and status not in (
                "suggested",
                "needs_review",
        ):
            continue

        queue.append({
            "suggestion": suggestion,
            "status": status,
            "latest_decision": decision,
        })

    return queue


def get_review_history(db: Session, suggestion_id: int):
    """Return all review events for a suggestion in chronological order."""
    if db.get(MatchSuggestion, suggestion_id) is None:
        raise ReviewNotFoundError(
            f"Match suggestion {suggestion_id} was not found."
        )

    return list(
        db.scalars(
            select(ReviewEvent)
            .where(ReviewEvent.match_suggestion_id == suggestion_id)
            .order_by(ReviewEvent.id)
        )
    )
