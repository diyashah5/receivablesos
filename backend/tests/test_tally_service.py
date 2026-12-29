from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from receivablesos.importers.tally_xml import ParsedReceipt, ParsedTallyFile
from receivablesos.importers.tally_service import (
    DuplicateTallyImportError,
    TallyPersistenceError,
    import_tally_daybook,
)
from receivablesos.models import Customer, ImportFile, TallyReceipt


def make_parsed_file(
    sha256: str,
    voucher_no: str = "1",
    guid_overrides: dict[str, str] | None = None,
):
    guid_overrides = guid_overrides or {}

    receipts = (
        ParsedReceipt(
            source_row_no=1,
            fy=2026,
            voucher_type="Receipt",
            voucher_no=voucher_no,
            voucher_date=date(2026, 7, 10),
            customer_ledger_name="Customer A",
            amount=Decimal("5000.00"),
            tally_guid=guid_overrides.get(voucher_no, f"guid-{voucher_no}"),
            counter_ledger_name="Demo Bank",
            is_bank=True,
            instrument_number="100001",
        ),
        ParsedReceipt(
            source_row_no=2,
            fy=2026,
            voucher_type="Receipt",
            voucher_no=str(int(voucher_no) + 1),
            voucher_date=date(2026, 7, 11),
            customer_ledger_name="Customer A",
            amount=Decimal("1000.00"),
            tally_guid=guid_overrides.get(
                str(int(voucher_no) + 1),
                f"guid-{int(voucher_no) + 1}",
            ),
            counter_ledger_name="Cash",
            is_bank=False,
            instrument_number=None,
        ),
    )

    return ParsedTallyFile(
        sha256=sha256,
        original_name="test-daybook.xml",
        receipts=receipts,
        voucher_count=2,
    )


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_successful_import_reuses_customer(db):
    parsed = make_parsed_file("a" * 64)

    result = import_tally_daybook(db, parsed)

    assert result.receipts_imported == 2
    assert result.customers_created == 1
    assert count(db, ImportFile) == 1
    assert count(db, Customer) == 1
    assert count(db, TallyReceipt) == 2
    receipts = db.scalars(select(TallyReceipt).order_by(TallyReceipt.voucher_no)).all()
    assert receipts[0].is_bank is True
    assert receipts[0].instrument_number == "100001"
    assert receipts[1].is_bank is False


def test_duplicate_file_is_rejected_without_changes(db):
    parsed = make_parsed_file("b" * 64)

    import_tally_daybook(db, parsed)

    with pytest.raises(DuplicateTallyImportError):
        import_tally_daybook(db, parsed)

    assert count(db, ImportFile) == 1
    assert count(db, Customer) == 1
    assert count(db, TallyReceipt) == 2


def test_overlapping_import_skips_unchanged_receipts(db):
    first = make_parsed_file("c" * 64)
    overlapping = make_parsed_file("d" * 64)

    import_tally_daybook(db, first)
    result = import_tally_daybook(db, overlapping)

    assert result.receipts_imported == 0
    assert result.receipts_updated == 0
    assert result.receipts_unchanged == 2
    assert count(db, ImportFile) == 2
    assert count(db, TallyReceipt) == 2


def test_renumbered_voucher_updates_existing_receipt(db):
    first = make_parsed_file("e" * 64)
    original_receipt = first.receipts[0]

    import_tally_daybook(db, first)
    original_id = db.scalar(
        select(TallyReceipt.id).where(
            TallyReceipt.tally_guid == original_receipt.tally_guid
        )
    )

    db.commit()  # Commit to ensure the original receipt is persisted before the update

    renumbered_receipt = replace(
        original_receipt,
        voucher_no="10",
        source_row_no=5,
    )
    second = ParsedTallyFile(
        sha256="f" * 64,
        original_name="renumbered-daybook.xml",
        receipts=(renumbered_receipt, first.receipts[1]),
        voucher_count=2,
    )

    result = import_tally_daybook(db, second)

    updated = db.scalar(
        select(TallyReceipt).where(
            TallyReceipt.tally_guid == original_receipt.tally_guid
        )
    )

    assert result.receipts_imported == 0
    assert result.receipts_updated == 1
    assert result.receipts_unchanged == 1
    assert updated.id == original_id
    assert updated.voucher_no == "10"
    assert count(db, TallyReceipt) == 2


def test_same_voucher_number_with_different_guid_rolls_back(db):
    first = make_parsed_file("1" * 64)
    conflicting = make_parsed_file(
        "2" * 64,
        guid_overrides={"1": "different-guid"},
    )

    import_tally_daybook(db, first)

    with pytest.raises(TallyPersistenceError):
        import_tally_daybook(db, conflicting)

    assert count(db, ImportFile) == 1
    assert count(db, Customer) == 1
    assert count(db, TallyReceipt) == 2


def test_same_guid_with_changed_amount_rolls_back(db):
    first = make_parsed_file("3" * 64)
    import_tally_daybook(db, first)

    changed_receipt = replace(
        first.receipts[0],
        amount=Decimal("6000.00"),
    )
    conflicting = ParsedTallyFile(
        sha256="4" * 64,
        original_name="changed-amount.xml",
        receipts=(changed_receipt, first.receipts[1]),
        voucher_count=2,
    )

    with pytest.raises(TallyPersistenceError):
        import_tally_daybook(db, conflicting)

    assert count(db, ImportFile) == 1
    assert count(db, TallyReceipt) == 2

    
def test_new_bank_receipt_makes_unmatched_credit_eligible_again(db):
    from receivablesos.importers.matching_service import run_matching
    from receivablesos.models import BankTransaction, MatchSuggestion

    bank_file = ImportFile(
        file_kind="bank_csv",
        original_name="bank.csv",
        sha256="9" * 64,
        row_count=1,
    )
    db.add(bank_file)
    db.flush()
    db.commit()

    transaction = BankTransaction(
        import_file_id=bank_file.id,
        source_row_no=1,
        txn_date=date(2026, 7, 10),
        amount=Decimal("5000.00"),
        direction="credit",
        narration_raw="Customer A 100001",
        bank_ref="100001",
        parse_status="ok",
    )
    db.add(transaction)
    db.flush()
    db.commit()

    first_run = run_matching(db)
    assert first_run.transactions_evaluated == 1
    assert transaction.last_matched_at is not None
    db.commit()

    import_tally_daybook(db, make_parsed_file("7" * 64))

    assert transaction.last_matched_at is None
    db.commit()
    second_run = run_matching(db)

    assert second_run.transactions_evaluated == 1
    assert len(list(db.scalars(select(MatchSuggestion)))) == 1
