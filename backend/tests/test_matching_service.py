from datetime import date
from decimal import Decimal

from sqlalchemy import select

from receivablesos.importers.matching_service import run_matching
from receivablesos.models import (
    BankTransaction,
    Customer,
    ImportFile,
    MatchSuggestion,
    TallyReceipt,
    ReviewEvent,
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


def setup_match_data(db):
    tally_file = make_import(db, "tally_daybook", "a")
    bank_file = make_import(db, "bank_csv", "b")

    customer = Customer(ledger_name="ABC Traders")
    db.add(customer)
    db.flush()

    receipt = TallyReceipt(
        customer_id=customer.id,
        fy=2026,
        voucher_type="Receipt",
        voucher_no="4",
        voucher_date=date(2026, 7, 10),
        amount=Decimal("3000.00"),
        instrument_number="CHQ100001",
        tally_guid="TALLY-GUID-001",
        counter_ledger_name="Demo Bank",
        is_bank=True,
        import_file_id=tally_file.id,
        source_row_no=4,
    )
    db.add(receipt)

    transaction = BankTransaction(
        import_file_id=bank_file.id,
        source_row_no=2,
        txn_date=date(2026, 7, 10),
        amount=Decimal("3000.00"),
        direction="credit",
        narration_raw="ABC TRADERS CHQ100001",
        bank_ref="CHQ100001",
        parse_status="ok",
    )
    db.add(transaction)
    db.flush()

    return transaction, receipt


def test_matching_service_persists_strong_suggestion(db):
    transaction, receipt = setup_match_data(db)
    db.commit()

    result = run_matching(db)

    suggestions = list(db.scalars(select(MatchSuggestion)))

    assert result.transactions_evaluated == 1
    assert result.suggestions_created == 1
    assert len(suggestions) == 1
    assert suggestions[0].bank_transaction_id == transaction.id
    assert suggestions[0].tally_receipt_id == receipt.id
    assert suggestions[0].status == "suggested"
    assert suggestions[0].band == "strong"
    assert len(suggestions[0].evidence_hash) == 64
    assert transaction.last_matched_at is not None


def test_unmatched_credit_is_marked_evaluated(db):
    transaction, _ = setup_match_data(db)
    transaction.amount = Decimal("4500.00")
    db.commit()

    result = run_matching(db)

    assert result.transactions_evaluated == 1
    assert result.suggestions_created == 0
    assert transaction.last_matched_at is not None
    assert list(db.scalars(select(MatchSuggestion))) == []


def test_second_run_does_not_reprocess_or_duplicate(db):
    setup_match_data(db)
    db.commit()

    first = run_matching(db)
    second = run_matching(db)

    assert first.suggestions_created == 1
    assert second.transactions_evaluated == 0
    assert second.suggestions_created == 0
    assert len(list(db.scalars(select(MatchSuggestion)))) == 1


def test_multiple_receipt_candidates_require_review(db):
    transaction, receipt = setup_match_data(db)

    second_receipt = TallyReceipt(
        customer_id=receipt.customer_id,
        fy=2026,
        voucher_type="Receipt",
        voucher_no="5",
        voucher_date=date(2026, 7, 10),
        amount=Decimal("3000.00"),
        instrument_number="CHQ100001",
        tally_guid="TALLY-GUID-002",
        counter_ledger_name="Demo Bank",
        is_bank=True,
        import_file_id=receipt.import_file_id,
        source_row_no=5,
    )
    db.add(second_receipt)
    db.commit()

    result = run_matching(db)
    suggestions = list(db.scalars(select(MatchSuggestion)))

    assert result.suggestions_created == 2
    assert len(suggestions) == 2
    assert all(item.status == "needs_review" for item in suggestions)


def test_cash_receipt_is_not_matched(db):
    transaction, receipt = setup_match_data(db)
    receipt.is_bank = False
    db.commit()

    result = run_matching(db)

    assert result.suggestions_created == 0
    assert transaction.last_matched_at is not None


def test_forced_matching_with_same_evidence_does_not_duplicate(db):
    setup_match_data(db)
    db.commit()

    run_matching(db)
    result = run_matching(db, force=True)

    suggestions = list(db.scalars(select(MatchSuggestion)))

    assert result.transactions_evaluated == 1
    assert result.suggestions_created == 0
    assert len(suggestions) == 1
    assert suggestions[0].superseded_at is None


def test_forced_matching_with_changed_evidence_preserves_history(db):
    transaction, receipt = setup_match_data(db)
    db.commit()

    run_matching(db)
    original = db.scalar(select(MatchSuggestion))
    original_hash = original.evidence_hash

    receipt.voucher_date = date(2026, 7, 11)
    db.commit()

    result = run_matching(db, force=True)

    suggestions = list(
        db.scalars(
            select(MatchSuggestion).order_by(MatchSuggestion.id)
        )
    )

    assert result.transactions_evaluated == 1
    assert result.suggestions_created == 1
    assert len(suggestions) == 2
    assert suggestions[0].evidence_hash == original_hash
    assert suggestions[0].superseded_at is not None
    assert suggestions[1].superseded_at is None
    assert suggestions[1].evidence_hash != original_hash
    assert suggestions[1].tally_receipt_id == receipt.id
def test_forced_rerun_supersedes_changed_evidence(db):
    transaction, receipt = setup_match_data(db)
    db.commit()

    run_matching(db)

    old = db.scalar(select(MatchSuggestion))
    old_hash = old.evidence_hash

    transaction.txn_date = date(2026, 7, 11)
    db.commit()

    result = run_matching(db, force=True)

    suggestions = list(
        db.scalars(
            select(MatchSuggestion).order_by(MatchSuggestion.id)
        )
    )

    assert result.transactions_evaluated == 1
    assert result.suggestions_created == 1
    assert len(suggestions) == 2
    assert suggestions[0].evidence_hash == old_hash
    assert suggestions[0].superseded_at is not None
    assert suggestions[1].superseded_at is None
    assert suggestions[1].evidence_hash != old_hash


def test_forced_rerun_reuses_identical_evidence(db):
    setup_match_data(db)
    db.commit()

    run_matching(db)
    result = run_matching(db, force=True)

    suggestions = list(db.scalars(select(MatchSuggestion)))

    assert result.transactions_evaluated == 1
    assert result.suggestions_created == 0
    assert len(suggestions) == 1
    assert suggestions[0].superseded_at is None
def test_forced_rerun_supersedes_candidate_that_no_longer_matches(db):
    transaction, receipt = setup_match_data(db)
    db.commit()

    run_matching(db)

    receipt.amount = Decimal("4000.00")
    db.commit()

    result = run_matching(db, force=True)

    suggestions = list(db.scalars(select(MatchSuggestion)))

    assert result.transactions_evaluated == 1
    assert result.suggestions_created == 0
    assert len(suggestions) == 1
    assert suggestions[0].superseded_at is not None

def test_forced_matching_does_not_reactivate_rejected_suggestion(db):
    setup_match_data(db)
    db.commit()

    run_matching(db)
    suggestion = db.scalar(select(MatchSuggestion))

    db.add(
        ReviewEvent(
            match_suggestion_id=suggestion.id,
            event_type="rejected",
            actor="reviewer",
            reason="wrong_receipt",
        )
    )
    db.commit()

    result = run_matching(db, force=True)

    suggestions = list(db.scalars(select(MatchSuggestion)))

    assert result.suggestions_created == 0
    assert len(suggestions) == 1
    assert suggestions[0].superseded_at is None

    decision = db.scalar(select(ReviewEvent))
    assert decision.event_type == "rejected"


def test_changed_evidence_allows_new_suggestion_after_rejection(db):
    transaction, receipt = setup_match_data(db)
    db.commit()

    run_matching(db)
    original = db.scalar(select(MatchSuggestion))

    db.add(
        ReviewEvent(
            match_suggestion_id=original.id,
            event_type="rejected",
            actor="reviewer",
            reason="wrong_receipt",
        )
    )
    db.commit()

    receipt.voucher_date = date(2026, 7, 11)
    db.commit()

    result = run_matching(db, force=True)

    suggestions = list(
        db.scalars(
            select(MatchSuggestion).order_by(MatchSuggestion.id)
        )
    )

    assert result.suggestions_created == 1
    assert len(suggestions) == 2
    assert suggestions[0].superseded_at is not None
    assert suggestions[1].superseded_at is None
    assert suggestions[0].evidence_hash != suggestions[1].evidence_hash

def test_rejected_suggestion_is_not_reactivated_when_evidence_returns(db):
    transaction, receipt = setup_match_data(db)
    db.commit()

    run_matching(db)
    original = db.scalar(select(MatchSuggestion))
    original_hash = original.evidence_hash

    db.add(
        ReviewEvent(
            match_suggestion_id=original.id,
            event_type="rejected",
            actor="reviewer",
            reason="wrong_receipt",
        )
    )
    db.commit()

    receipt.voucher_date = date(2026, 7, 11)
    db.commit()
    run_matching(db, force=True)

    receipt.voucher_date = date(2026, 7, 10)
    db.commit()
    result = run_matching(db, force=True)

    suggestions = list(
        db.scalars(
            select(MatchSuggestion).order_by(MatchSuggestion.id)
        )
    )

    assert result.suggestions_created == 0
    assert len(suggestions) == 2
    assert suggestions[0].evidence_hash == original_hash
    assert suggestions[0].superseded_at is not None
    assert suggestions[1].superseded_at is not None

    rejection = db.scalar(select(ReviewEvent))
    assert rejection.event_type == "rejected"


def test_forced_rerun_with_changed_window_preserves_approval(db):
    transaction, receipt = setup_match_data(db)
    db.commit()

    run_matching(db, date_window_days=3)
    suggestion = db.scalar(select(MatchSuggestion))

    db.add(ReviewEvent(
        match_suggestion_id=suggestion.id,
        event_type="approved",
        actor="reviewer",
    ))
    db.commit()

    result = run_matching(db, date_window_days=5, force=True)

    suggestions = list(db.scalars(select(MatchSuggestion)))

    assert result.suggestions_created == 0
    assert len(suggestions) == 1
    assert suggestions[0].superseded_at is None
    assert db.scalar(select(ReviewEvent)).event_type == "approved"


def test_forced_rerun_with_changed_window_does_not_revive_rejected_pair(db):
    setup_match_data(db)
    db.commit()

    run_matching(db, date_window_days=3)
    suggestion = db.scalar(select(MatchSuggestion))

    db.add(ReviewEvent(
        match_suggestion_id=suggestion.id,
        event_type="rejected",
        actor="reviewer",
        reason="wrong_receipt",
    ))
    db.commit()

    result = run_matching(db, date_window_days=5, force=True)

    suggestions = list(db.scalars(select(MatchSuggestion)))

    assert result.suggestions_created == 0
    assert len(suggestions) == 1
    assert suggestions[0].superseded_at is None
    assert db.scalar(select(ReviewEvent)).event_type == "rejected"


def test_forced_rerun_with_changed_financial_evidence_preserves_approval(db):
    transaction, _ = setup_match_data(db)
    db.commit()

    run_matching(db)
    suggestion = db.scalar(select(MatchSuggestion))

    db.add(ReviewEvent(
        match_suggestion_id=suggestion.id,
        event_type="approved",
        actor="reviewer",
    ))
    db.commit()

    transaction.txn_date = date(2026, 7, 11)
    db.commit()

    result = run_matching(db, force=True)

    suggestions = list(db.scalars(select(MatchSuggestion)))

    assert result.suggestions_created == 0
    assert len(suggestions) == 1
    assert suggestions[0].superseded_at is None
    assert db.scalar(select(ReviewEvent)).event_type == "approved"


def test_legacy_rejected_suggestion_is_not_revived_after_hash_change(db):
    setup_match_data(db)
    db.commit()

    run_matching(db, date_window_days=3)
    suggestion = db.scalar(select(MatchSuggestion))

    db.add(ReviewEvent(
        match_suggestion_id=suggestion.id,
        event_type="rejected",
        actor="reviewer",
        reason="wrong_receipt",
    ))
    # Simulate a hash stored by the previous implementation.
    suggestion.evidence_hash = "legacy_hash_including_date_window"
    db.commit()

    result = run_matching(db, date_window_days=5, force=True)

    suggestions = list(db.scalars(select(MatchSuggestion)))

    assert result.suggestions_created == 0
    assert len(suggestions) == 1
    assert suggestions[0].superseded_at is None
    assert db.scalar(select(ReviewEvent)).event_type == "rejected"
