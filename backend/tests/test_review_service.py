from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from receivablesos.importers.matching_service import run_matching
from receivablesos.importers.review_service import (
    InvalidReviewActionError,
    ReviewNotFoundError,
    add_review_note,
    approve_match,
    get_review_history,
    list_review_queue,
    reject_match,
)
from receivablesos.models import (
    BankTransaction,
    Customer,
    ImportFile,
    MatchSuggestion,
    ReviewEvent,
    TallyReceipt,
)


def make_import(db, kind, suffix):
    item = ImportFile(
        file_kind=kind,
        original_name=f"{suffix}.csv",
        sha256=suffix.ljust(64, "0")[:64],
        row_count=1,
    )
    db.add(item)
    db.flush()
    return item


def create_suggestion(db, suffix="a", voucher_no="4"):
    tally_file = make_import(db, "tally_daybook", f"tally{suffix}")
    bank_file = make_import(db, "bank_csv", f"bank{suffix}")

    customer = Customer(ledger_name=f"Customer {suffix}")
    db.add(customer)
    db.flush()

    receipt = TallyReceipt(
        customer_id=customer.id,
        fy=2026,
        voucher_type="Receipt",
        voucher_no=voucher_no,
        voucher_date=date(2026, 7, 10),
        amount=Decimal("3000.00"),
        instrument_number=f"CHQ{suffix}",
        tally_guid=f"GUID-{suffix}",
        counter_ledger_name="Demo Bank",
        is_bank=True,
        import_file_id=tally_file.id,
        source_row_no=4,
    )
    transaction = BankTransaction(
        import_file_id=bank_file.id,
        source_row_no=2,
        txn_date=date(2026, 7, 10),
        amount=Decimal("3000.00"),
        direction="credit",
        narration_raw=f"Customer {suffix} CHQ{suffix}",
        bank_ref=f"CHQ{suffix}",
        parse_status="ok",
    )
    db.add_all([receipt, transaction])
    db.commit()

    run_matching(db)

    suggestion = db.scalar(
        select(MatchSuggestion).where(
            MatchSuggestion.bank_transaction_id == transaction.id
        )
    )
    suggestion_id = suggestion.id
    db.rollback()
    return suggestion_id


def get_events(db, suggestion_id):
    return list(
        db.scalars(
            select(ReviewEvent)
            .where(ReviewEvent.match_suggestion_id == suggestion_id)
            .order_by(ReviewEvent.id)
        )
    )


def test_approve_match_records_event(db):
    suggestion = create_suggestion(db)

    event_id = approve_match(db, suggestion, "reviewer@example.com")

    events = get_events(db, suggestion)
    assert len(events) == 1
    assert events[0].id == event_id
    assert events[0].event_type == "approved"
    assert events[0].actor == "reviewer@example.com"
    assert events[0].reason is None
    assert events[0].bank_transaction_id is not None
    assert events[0].tally_receipt_id is not None


def test_reject_match_records_reason_and_note(db):
    suggestion = create_suggestion(db)

    event_id = reject_match(
        db, suggestion, "reviewer", "wrong_amount", "Amount differs"
    )

    event = get_events(db, suggestion)[0]
    assert event.id == event_id
    assert event.event_type == "rejected"
    assert event.reason == "wrong_amount"
    assert event.note == "Amount differs"


def test_reject_other_requires_note(db):
    suggestion = create_suggestion(db)

    with pytest.raises(InvalidReviewActionError):
        reject_match(db, suggestion, "reviewer", "other")

    assert get_events(db, suggestion) == []


def test_invalid_rejection_reason_is_rejected(db):
    suggestion = create_suggestion(db)

    with pytest.raises(InvalidReviewActionError):
        reject_match(db, suggestion, "reviewer", "not_a_reason")

    assert get_events(db, suggestion) == []


def test_add_review_note_records_separate_event(db):
    suggestion = create_suggestion(db)

    add_review_note(db, suggestion, "reviewer", "Checked bank narration.")

    events = get_events(db, suggestion)
    assert len(events) == 1
    assert events[0].event_type == "note"
    assert events[0].note == "Checked bank narration."


def test_note_does_not_block_later_approval(db):
    suggestion = create_suggestion(db)

    add_review_note(db, suggestion, "reviewer", "Investigated.")
    approve_match(db, suggestion, "reviewer")

    events = get_events(db, suggestion)
    assert [event.event_type for event in events] == ["note", "approved"]


def test_second_decision_is_rejected(db):
    suggestion = create_suggestion(db)
    approve_match(db, suggestion, "reviewer")

    with pytest.raises(InvalidReviewActionError):
        reject_match(db, suggestion, "reviewer", "duplicate")

    assert [event.event_type for event in get_events(db, suggestion)] == [
        "approved"
    ]


def test_approved_bank_credit_cannot_approve_another_receipt(db):
    first = create_suggestion(db, "a", "4")
    second = create_suggestion(db, "b", "5")

    # Make the second suggestion use the first bank credit.
    first_row = db.get(MatchSuggestion, first)
    second_row = db.get(MatchSuggestion, second)
    second_row.bank_transaction_id = first_row.bank_transaction_id
    db.commit()
    db.rollback()

    approve_match(db, first, "reviewer")

    with pytest.raises(InvalidReviewActionError):
        approve_match(db, second, "reviewer")


def test_approved_receipt_cannot_approve_another_bank_credit(db):
    first = create_suggestion(db, "a", "4")
    second = create_suggestion(db, "b", "5")

    # Make the second suggestion use the first receipt.
    first_row = db.get(MatchSuggestion, first)
    second_row = db.get(MatchSuggestion, second)
    second_row.tally_receipt_id = first_row.tally_receipt_id
    db.commit()
    db.rollback()

    approve_match(db, first, "reviewer")

    with pytest.raises(InvalidReviewActionError):
        approve_match(db, second, "reviewer")


def test_superseded_suggestion_cannot_be_reviewed(db):
    suggestion_id = create_suggestion(db)
    suggestion = db.get(MatchSuggestion, suggestion_id)
    suggestion.superseded_at = suggestion.created_at
    db.commit()
    db.rollback()

    with pytest.raises(InvalidReviewActionError):
        approve_match(db, suggestion_id, "reviewer")


def test_missing_suggestion_raises_error(db):
    with pytest.raises(ReviewNotFoundError):
        approve_match(db, 999999, "reviewer")



def test_review_queue_includes_undecided_suggestion(db):
    suggestion_id = create_suggestion(db)

    queue = list_review_queue(db)

    assert len(queue) == 1
    assert queue[0]["suggestion"].id == suggestion_id
    assert queue[0]["status"] == "suggested"
    assert queue[0]["latest_decision"] is None


def test_review_queue_excludes_approved_by_default(db):
    suggestion_id = create_suggestion(db)
    approve_match(db, suggestion_id, "reviewer")

    assert list_review_queue(db) == []

    queue = list_review_queue(db, include_decided=True)
    assert len(queue) == 1
    assert queue[0]["status"] == "approved"


def test_review_queue_excludes_rejected_by_default(db):
    suggestion_id = create_suggestion(db)
    reject_match(db, suggestion_id, "reviewer", "wrong_amount")

    assert list_review_queue(db) == []

    queue = list_review_queue(db, include_decided=True)
    assert len(queue) == 1
    assert queue[0]["status"] == "rejected"


def test_review_queue_excludes_superseded_by_default(db):
    suggestion_id = create_suggestion(db)
    suggestion = db.get(MatchSuggestion, suggestion_id)
    suggestion.superseded_at = suggestion.created_at
    db.commit()
    db.rollback()

    assert list_review_queue(db) == []

    queue = list_review_queue(db, include_decided=True)
    assert len(queue) == 1
    assert queue[0]["status"] == "superseded"


def test_review_history_returns_notes_and_decisions_in_order(db):
    suggestion_id = create_suggestion(db)

    note_id = add_review_note(db, suggestion_id, "reviewer", "Checked bank reference.")
    approval_id = approve_match(db, suggestion_id, "reviewer")

    history = get_review_history(db, suggestion_id)

    assert [event.id for event in history] == [note_id, approval_id]
    assert [event.event_type for event in history] == ["note", "approved"]


def test_review_history_missing_suggestion_raises_error(db):
    with pytest.raises(ReviewNotFoundError):
        get_review_history(db, 999999)
