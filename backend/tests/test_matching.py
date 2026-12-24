from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from receivablesos.importers.matching import evaluate_candidates


def make_bank(
    *,
    amount="3000.00",
    txn_date=date(2026, 7, 10),
    direction="credit",
    bank_ref="CHQ100001",
    parse_status="ok",
):
    return SimpleNamespace(
        amount=Decimal(amount),
        txn_date=txn_date,
        direction=direction,
        bank_ref=bank_ref,
        parse_status=parse_status,
    )


def make_receipt(
    *,
    receipt_id=1,
    amount="3000.00",
    voucher_date=date(2026, 7, 10),
    instrument_number="CHQ100001",
    is_bank=True,
):
    return SimpleNamespace(
        id=receipt_id,
        amount=Decimal(amount),
        voucher_date=voucher_date,
        instrument_number=instrument_number,
        is_bank=is_bank,
    )


def test_exact_amount_date_and_reference_is_strong_suggestion():
    result = evaluate_candidates(
        make_bank(),
        [make_receipt()],
    )

    assert len(result) == 1
    assert result[0].band == "strong"
    assert result[0].status == "suggested"
    assert result[0].evidence["reference_match"] is True


def test_missing_reference_requires_review():
    result = evaluate_candidates(
        make_bank(bank_ref=None),
        [make_receipt(instrument_number=None)],
    )

    assert len(result) == 1
    assert result[0].band == "medium"
    assert result[0].status == "needs_review"


def test_different_references_require_review():
    result = evaluate_candidates(
        make_bank(bank_ref="UTR123"),
        [make_receipt(instrument_number="CHQ456")],
    )

    assert len(result) == 1
    assert result[0].band == "low"
    assert result[0].status == "needs_review"


def test_multiple_candidates_are_never_suggested():
    result = evaluate_candidates(
        make_bank(),
        [
            make_receipt(receipt_id=1),
            make_receipt(receipt_id=2, instrument_number="CHQ100001"),
        ],
    )

    assert len(result) == 2
    assert all(item.status == "needs_review" for item in result)


def test_date_window_includes_three_day_boundary():
    result = evaluate_candidates(
        make_bank(txn_date=date(2026, 7, 13)),
        [make_receipt(voucher_date=date(2026, 7, 10))],
    )

    assert len(result) == 1
    assert result[0].evidence["date_difference_days"] == 3


def test_receipt_outside_date_window_is_excluded():
    result = evaluate_candidates(
        make_bank(txn_date=date(2026, 7, 14)),
        [make_receipt(voucher_date=date(2026, 7, 10))],
    )

    assert result == []


def test_amount_mismatch_is_excluded():
    result = evaluate_candidates(
        make_bank(amount="3000.00"),
        [make_receipt(amount="3000.01")],
    )

    assert result == []


def test_cash_receipt_is_excluded():
    result = evaluate_candidates(
        make_bank(),
        [make_receipt(is_bank=False)],
    )

    assert result == []


def test_debit_transaction_is_excluded():
    result = evaluate_candidates(
        make_bank(direction="debit"),
        [make_receipt()],
    )

    assert result == []


def test_unparsed_transaction_is_excluded():
    result = evaluate_candidates(
        make_bank(parse_status="unparsed"),
        [make_receipt()],
    )

    assert result == []


def test_evidence_hash_is_deterministic():
    from receivablesos.importers.matching import calculate_evidence_hash

    evidence = {
        "amount": "3000.00",
        "bank_date": "2026-07-10",
        "reference_match": True,
    }

    first = calculate_evidence_hash(evidence)
    second = calculate_evidence_hash(
        {
            "reference_match": True,
            "bank_date": "2026-07-10",
            "amount": "3000.00",
        }
    )

    assert first == second
    assert len(first) == 64


def test_evidence_hash_changes_when_evidence_changes():
    from receivablesos.importers.matching import calculate_evidence_hash

    original = calculate_evidence_hash({"amount": "3000.00"})
    changed = calculate_evidence_hash({"amount": "3000.01"})

    assert original != changed
