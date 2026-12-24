import pytest
from decimal import Decimal

from receivablesos.importers.bank_csv import (
    BankCsvConfig,
    BankCsvImportError,
    parse_bank_csv,
)


def test_parses_signed_amount_csv(tmp_path):
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Amount,Narration,Reference,Balance\n"
        "24-12-2026,1500.50,UPI payment,UTR123,8500.50\n"
        "25-12-2026,-250.00,ATM withdrawal,ATM456,8250.50\n",
        encoding="utf-8",
    )

    config = BankCsvConfig(
        date_column="Date",
        amount_column="Amount",
        narration_column="Narration",
        reference_column="Reference",
        balance_column="Balance",
        date_format="%d-%m-%Y",
    )

    result = parse_bank_csv(path, config)

    assert len(result.transactions) == 2
    assert result.transactions[0].amount == Decimal("1500.50")
    assert result.transactions[0].direction == "credit"
    assert result.transactions[0].bank_ref == "UTR123"
    assert result.transactions[1].amount == Decimal("250.00")
    assert result.transactions[1].direction == "debit"


def test_parses_separate_debit_credit_columns(tmp_path):
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Debit,Credit,Details\n"
        "24-12-2026,,3000.00,Customer payment\n"
        "25-12-2026,500.00,,Bank charge\n",
        encoding="utf-8",
    )

    config = BankCsvConfig(
        date_column="Date",
        debit_column="Debit",
        credit_column="Credit",
        narration_column="Details",
        date_format="%d-%m-%Y",
    )

    result = parse_bank_csv(path, config)

    assert result.transactions[0].direction == "credit"
    assert result.transactions[0].amount == Decimal("3000.00")
    assert result.transactions[1].direction == "debit"
    assert result.transactions[1].amount == Decimal("500.00")


def test_preserves_narration_with_commas_and_utf8_bom(tmp_path):
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Amount,Narration\n"
        '24-12-2026,100,"UPI, customer, invoice 42"\n',
        encoding="utf-8-sig",
    )

    config = BankCsvConfig(
        date_column="Date",
        amount_column="Amount",
        narration_column="Narration",
        date_format="%d-%m-%Y",
    )

    result = parse_bank_csv(path, config)

    assert result.transactions[0].narration_raw == (
        "UPI, customer, invoice 42"
    )


def test_rejects_zero_amount(tmp_path):
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Amount,Narration\n"
        "24-12-2026,0,Zero transaction\n",
        encoding="utf-8",
    )

    config = BankCsvConfig(
        date_column="Date",
        amount_column="Amount",
        narration_column="Narration",
        date_format="%d-%m-%Y",
    )

    with pytest.raises(BankCsvImportError, match="cannot be zero"):
        parse_bank_csv(path, config)


def test_rejects_both_debit_and_credit_populated(tmp_path):
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Debit,Credit,Narration\n"
        "24-12-2026,100,200,Invalid row\n",
        encoding="utf-8",
    )

    config = BankCsvConfig(
        date_column="Date",
        debit_column="Debit",
        credit_column="Credit",
        narration_column="Narration",
        date_format="%d-%m-%Y",
    )

    with pytest.raises(BankCsvImportError, match="exactly one"):
        parse_bank_csv(path, config)


def test_rejects_invalid_date(tmp_path):
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Amount,Narration\n"
        "31-02-2026,100,Invalid date\n",
        encoding="utf-8",
    )

    config = BankCsvConfig(
        date_column="Date",
        amount_column="Amount",
        narration_column="Narration",
        date_format="%d-%m-%Y",
    )

    with pytest.raises(BankCsvImportError, match="invalid date"):
        parse_bank_csv(path, config)


def test_rejects_missing_configured_column(tmp_path):
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Amount\n"
        "24-12-2026,100\n",
        encoding="utf-8",
    )

    config = BankCsvConfig(
        date_column="Date",
        amount_column="Amount",
        narration_column="Narration",
        date_format="%d-%m-%Y",
    )

    with pytest.raises(BankCsvImportError, match="missing configured columns"):
        parse_bank_csv(path, config)


def test_rejects_empty_transaction_file(tmp_path):
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Amount,Narration\n",
        encoding="utf-8",
    )

    config = BankCsvConfig(
        date_column="Date",
        amount_column="Amount",
        narration_column="Narration",
        date_format="%d-%m-%Y",
    )

    with pytest.raises(BankCsvImportError, match="no transaction rows"):
        parse_bank_csv(path, config)


def test_multiline_narration_preserves_logical_source_row_numbers(tmp_path):
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Amount,Narration\n"
        '24-12-2026,100,"Payment from customer\n'
        'invoice reference 42"\n'
        "25-12-2026,200,Second payment\n",
        encoding="utf-8",
    )

    config = BankCsvConfig(
        date_column="Date",
        amount_column="Amount",
        narration_column="Narration",
        date_format="%d-%m-%Y",
    )

    result = parse_bank_csv(path, config)

    assert result.transactions[0].source_row_no == 2
    assert result.transactions[0].narration_raw == (
        "Payment from customer\ninvoice reference 42"
    )
    assert result.transactions[1].source_row_no == 3


def test_rejects_short_csv_row(tmp_path):
    path = tmp_path / "bank.csv"
    path.write_text(
        "Date,Amount,Narration,Reference\n"
        "24-12-2026,100,Payment\n",
        encoding="utf-8",
    )

    config = BankCsvConfig(
        date_column="Date",
        amount_column="Amount",
        narration_column="Narration",
        reference_column="Reference",
        date_format="%d-%m-%Y",
    )

    with pytest.raises(BankCsvImportError, match="missing values"):
        parse_bank_csv(path, config)
