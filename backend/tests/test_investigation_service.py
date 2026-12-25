from datetime import date, datetime, timezone
from decimal import Decimal

from receivablesos.importers.investigation_service import (
    list_investigation_queue,
)
from receivablesos.models.bank_transaction import BankTransaction
from receivablesos.models.customer import Customer
from receivablesos.models.import_file import ImportFile
from receivablesos.models.match_suggestion import MatchSuggestion
from receivablesos.models.review_event import ReviewEvent
from receivablesos.models.tally_receipt import TallyReceipt


def _setup(db):
    bank_file = ImportFile(
        file_kind="bank_csv",
        original_name="bank.csv",
        sha256="a" * 64,
        row_count=1,
    )
    tally_file = ImportFile(
        file_kind="tally_daybook",
        original_name="daybook.xml",
        sha256="b" * 64,
        row_count=1,
    )
    db.add_all([bank_file, tally_file])
    db.flush()

    customer = Customer(ledger_name="ABC Traders")
    db.add(customer)
    db.flush()

    transaction = BankTransaction(
        import_file_id=bank_file.id,
        source_row_no=2,
        txn_date=date(2026, 12, 20),
        amount=Decimal("1000.00"),
        direction="credit",
        narration_raw="UPI/ABC/123",
        bank_ref="123",
        balance=Decimal("5000.00"),
        parse_status="ok",
        last_matched_at=datetime.now(timezone.utc),
    )
    receipt = TallyReceipt(
        customer_id=customer.id,
        fy=2026,
        voucher_type="Receipt",
        voucher_no="R-001",
        voucher_date=date(2026, 12, 20),
        amount=Decimal("1000.00"),
        instrument_number="123",
        tally_guid="guid-001",
        counter_ledger_name="Demo Bank",
        is_bank=True,
        import_file_id=tally_file.id,
        source_row_no=1,
    )
    db.add_all([transaction, receipt])
    db.flush()

    return transaction, receipt


def _add_suggestion(db, transaction, receipt, status="suggested"):
    suggestion = MatchSuggestion(
        bank_transaction_id=transaction.id,
        tally_receipt_id=receipt.id,
        status=status,
        band="strong",
        evidence={"amount_match": True},
        rule_version="v1",
        evidence_hash="c" * 64,
    )
    db.add(suggestion)
    db.flush()
    return suggestion


def test_unmatched_credit_without_suggestions(db):
    transaction, _ = _setup(db)

    result = list_investigation_queue(db)

    assert len(result) == 1
    assert result[0]["status"] == "unmatched"
    assert result[0]["candidates"] == []
    assert result[0]["transaction"].id == transaction.id


def test_not_evaluated_credit(db):
    transaction, _ = _setup(db)
    transaction.last_matched_at = None
    db.flush()

    result = list_investigation_queue(db)

    assert result[0]["status"] == "not_evaluated"


def test_suggested_credit_includes_receipt_and_customer(db):
    transaction, receipt = _setup(db)
    _add_suggestion(db, transaction, receipt)

    result = list_investigation_queue(db)

    item = result[0]
    assert item["status"] == "suggested"
    assert len(item["candidates"]) == 1
    assert item["candidates"][0]["receipt"].voucher_no == "R-001"
    assert item["candidates"][0]["customer"].ledger_name == "ABC Traders"
    assert item["candidates"][0]["latest_decision"] is None


def test_rejected_only_candidate_returns_to_unmatched(db):
    transaction, receipt = _setup(db)
    suggestion = _add_suggestion(db, transaction, receipt)
    db.add(ReviewEvent(
        match_suggestion_id=suggestion.id,
        event_type="rejected",
        actor="reviewer",
        reason="wrong_customer",
    ))
    db.flush()

    result = list_investigation_queue(db)

    assert result[0]["status"] == "unmatched"
    assert result[0]["candidates"] == []


def test_approved_current_candidate_resolves_credit(db):
    transaction, receipt = _setup(db)
    suggestion = _add_suggestion(db, transaction, receipt)
    db.add(ReviewEvent(
        match_suggestion_id=suggestion.id,
        event_type="approved",
        actor="reviewer",
    ))
    db.flush()

    result = list_investigation_queue(db)

    assert result == []


def test_include_resolved_returns_approved_credit(db):
    transaction, receipt = _setup(db)
    suggestion = _add_suggestion(db, transaction, receipt)
    db.add(ReviewEvent(
        match_suggestion_id=suggestion.id,
        event_type="approved",
        actor="reviewer",
    ))
    db.flush()

    result = list_investigation_queue(db, include_resolved=True)

    assert len(result) == 1
    assert result[0]["status"] == "approved"


def test_superseded_suggestion_is_not_a_current_candidate(db):
    transaction, receipt = _setup(db)
    suggestion = _add_suggestion(db, transaction, receipt)
    suggestion.superseded_at = datetime.now(timezone.utc)
    db.flush()

    result = list_investigation_queue(db)

    assert result[0]["status"] == "unmatched"
    assert result[0]["candidates"] == []


def test_debit_transactions_are_excluded(db):
    transaction, _ = _setup(db)
    transaction.direction = "debit"
    db.flush()

    assert list_investigation_queue(db) == []


def test_unparsed_credit_has_separate_status(db):
    transaction, _ = _setup(db)
    transaction.parse_status = "unparsed"
    db.flush()

    result = list_investigation_queue(db)

    assert result[0]["status"] == "unparsed"
