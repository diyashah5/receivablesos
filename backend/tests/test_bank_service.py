from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from receivablesos.importers.bank_csv import (
    ParsedBankFile,
    ParsedBankTransaction,
)
from receivablesos.importers.bank_service import (
    BankPersistenceError,
    DuplicateBankImportError,
    import_bank_csv,
)
from receivablesos.models import BankTransaction, ImportFile


def make_parsed_file(
    sha256: str,
    source_row_no: int = 1,
) -> ParsedBankFile:
    transactions = (
        ParsedBankTransaction(
            source_row_no=source_row_no,
            txn_date=date(2026, 12, 24),
            amount=Decimal("3000.00"),
            direction="credit",
            narration_raw="UPI/ABC/Customer payment",
            bank_ref="UTR123",
            balance=Decimal("13000.00"),
        ),
        ParsedBankTransaction(
            source_row_no=source_row_no + 1,
            txn_date=date(2026, 12, 24),
            amount=Decimal("500.00"),
            direction="debit",
            narration_raw="Bank charges",
            bank_ref=None,
            balance=Decimal("12500.00"),
        ),
    )

    return ParsedBankFile(
        sha256=sha256,
        original_name="test-bank.csv",
        transactions=transactions,
    )


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_successful_import_saves_credits_and_debits(db):
    result = import_bank_csv(db, make_parsed_file("a" * 64))

    assert result.transactions_imported == 2
    assert count(db, ImportFile) == 1
    assert count(db, BankTransaction) == 2

    transactions = db.scalars(
        select(BankTransaction).order_by(BankTransaction.source_row_no)
    ).all()

    assert transactions[0].direction == "credit"
    assert transactions[0].amount == Decimal("3000.00")
    assert transactions[0].bank_ref == "UTR123"
    assert transactions[0].parse_status == "ok"

    assert transactions[1].direction == "debit"
    assert transactions[1].amount == Decimal("500.00")
    assert transactions[1].narration_raw == "Bank charges"


def test_duplicate_file_is_rejected_without_changes(db):
    parsed = make_parsed_file("b" * 64)

    import_bank_csv(db, parsed)

    with pytest.raises(DuplicateBankImportError):
        import_bank_csv(db, parsed)

    assert count(db, ImportFile) == 1
    assert count(db, BankTransaction) == 2


def test_duplicate_source_row_rolls_back_entire_import(db):
    from dataclasses import replace

    parsed = make_parsed_file("d" * 64)
    duplicate_row = replace(
        parsed.transactions[1],
        source_row_no=parsed.transactions[0].source_row_no,
    )
    conflicting = replace(
        parsed,
        transactions=(parsed.transactions[0], duplicate_row),
    )

    with pytest.raises(BankPersistenceError):
        import_bank_csv(db, conflicting)

    assert count(db, ImportFile) == 0
    assert count(db, BankTransaction) == 0

def test_overlapping_statement_skips_duplicate_transaction(db):
    from dataclasses import replace

    first_file = make_parsed_file("a" * 64)
    import_bank_csv(db, first_file)

    duplicate_credit = first_file.transactions[0]

    second_file = ParsedBankFile(
        sha256="c" * 64,
        original_name="overlapping-bank.csv",
        transactions=(replace(duplicate_credit, source_row_no=1),),
    )

    result = import_bank_csv(db, second_file)

    assert result.transactions_imported == 0
    assert result.transactions_skipped == 1
    assert count(db, ImportFile) == 2
    assert count(db, BankTransaction) == 2

def test_same_amount_and_date_with_different_references_are_preserved(db):
    from dataclasses import replace

    first_file = make_parsed_file("e" * 64)
    import_bank_csv(db, first_file)

    second_transaction = replace(
        first_file.transactions[0],
        source_row_no=1,
        bank_ref="UTR999",
    )

    second_file = ParsedBankFile(
        sha256="f" * 64,
        original_name="second-bank.csv",
        transactions=(second_transaction,),
    )

    result = import_bank_csv(db, second_file)

    assert result.transactions_imported == 1
    assert result.transactions_skipped == 0
    assert count(db, BankTransaction) == 3

def test_same_amount_and_date_without_references_are_preserved(db):
    from dataclasses import replace

    first_file = make_parsed_file("1" * 64)
    transaction_without_ref = replace(
        first_file.transactions[0],
        bank_ref=None,
    )
    first_file = replace(
        first_file,
        transactions=(transaction_without_ref,),
    )

    import_bank_csv(db, first_file)

    second_file = ParsedBankFile(
        sha256="2" * 64,
        original_name="second-bank.csv",
        transactions=(
            replace(transaction_without_ref, source_row_no=1),
        ),
    )

    result = import_bank_csv(db, second_file)

    assert result.transactions_imported == 1
    assert result.transactions_skipped == 0
    assert count(db, BankTransaction) == 2

def test_duplicate_transactions_within_same_file_are_skipped(db):
    from dataclasses import replace

    first_file = make_parsed_file("3" * 64)
    duplicate_credit = first_file.transactions[0]

    parsed_file = replace(
        first_file,
        transactions=(
            duplicate_credit,
            replace(duplicate_credit, source_row_no=3),
        ),
    )

    result = import_bank_csv(db, parsed_file)

    assert result.transactions_imported == 1
    assert result.transactions_skipped == 1
    assert count(db, BankTransaction) == 1
    assert count(db, ImportFile) == 1