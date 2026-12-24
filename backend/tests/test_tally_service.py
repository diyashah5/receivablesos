import os
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from receivablesos.db.base import Base
from receivablesos.importers.tally_xml import ParsedReceipt, ParsedTallyFile
from receivablesos.importers.tally_service import (
    DuplicateTallyImportError,
    TallyPersistenceError,
    import_tally_daybook,
)
from receivablesos.models import Customer, ImportFile, TallyReceipt


@pytest.fixture
def db():
    url = os.environ["TEST_DATABASE_URL"]
    from sqlalchemy.engine import make_url

    assert make_url(url).database == "receivables_test", (
        "Refusing to run persistence tests outside receivables_test"
    )

    engine = create_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    try:
        with Session(engine) as session:
            yield session
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def make_parsed_file(sha256: str, voucher_no: str = "1"):
    receipts = (
        ParsedReceipt(
            source_row_no=1,
            fy=2026,
            voucher_type="Receipt",
            voucher_no=voucher_no,
            voucher_date=date(2026, 7, 10),
            customer_ledger_name="Customer A",
            amount=Decimal("5000.00"),
            tally_guid=f"guid-{voucher_no}",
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
            tally_guid=f"guid-{int(voucher_no) + 1}",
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


def test_duplicate_voucher_rolls_back_entire_import(db):
    first = make_parsed_file("c" * 64, "1")
    conflicting = make_parsed_file("d" * 64, "1")

    import_tally_daybook(db, first)

    with pytest.raises(TallyPersistenceError):
        import_tally_daybook(db, conflicting)

    assert count(db, ImportFile) == 1
    assert count(db, Customer) == 1
    assert count(db, TallyReceipt) == 2
