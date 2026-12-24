from __future__ import annotations

import csv
import hashlib
from io import StringIO
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path


class BankCsvImportError(ValueError):
    """Raised when a bank CSV cannot be safely interpreted."""


@dataclass(frozen=True)
class BankCsvConfig:
    date_column: str
    narration_column: str
    date_format: str

    amount_column: str | None = None
    debit_column: str | None = None
    credit_column: str | None = None
    reference_column: str | None = None
    balance_column: str | None = None
    delimiter: str = ","

    def __post_init__(self) -> None:
        signed_amount = self.amount_column is not None
        split_amount = (
            self.debit_column is not None and self.credit_column is not None
        )

        if signed_amount == split_amount:
            raise ValueError(
                "Configure either amount_column or both debit_column "
                "and credit_column."
            )

        if (self.debit_column is None) != (self.credit_column is None):
            raise ValueError(
                "debit_column and credit_column must be configured together."
            )

        if len(self.delimiter) != 1:
            raise ValueError("delimiter must be exactly one character.")


@dataclass(frozen=True)
class ParsedBankTransaction:
    source_row_no: int
    txn_date: datetime.date
    amount: Decimal
    direction: str
    narration_raw: str
    bank_ref: str | None
    balance: Decimal | None


@dataclass(frozen=True)
class ParsedBankFile:
    sha256: str
    original_name: str
    transactions: tuple[ParsedBankTransaction, ...]


def _decimal(value: str, field: str, row_no: int) -> Decimal:
    raw = value.strip()

    # Accept standard thousands grouping, e.g. 1,234.50.
    if "," in raw:
        if not re.fullmatch(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?", raw):
            raise BankCsvImportError(
                f"Row {row_no}: invalid number in {field}: {value!r}"
            )
        raw = raw.replace(",", "")

    try:
        result = Decimal(raw)
    except (InvalidOperation, ValueError):
        raise BankCsvImportError(
            f"Row {row_no}: invalid number in {field}: {value!r}"
        )

    if not result.is_finite():
        raise BankCsvImportError(
            f"Row {row_no}: non-finite number in {field}"
        )

    return result


def _optional_decimal(
    value: str | None,
    field: str,
    row_no: int,
) -> Decimal | None:
    if value is None or not value.strip():
        return None

    result = _decimal(value, field, row_no)
    return result


def _transaction_date(value: str, date_format: str, row_no: int):
    try:
        return datetime.strptime(value.strip(), date_format).date()
    except ValueError as exc:
        raise BankCsvImportError(
            f"Row {row_no}: invalid date {value!r}; "
            f"expected format {date_format!r}"
        ) from exc


def _parse_transaction(
    row: dict[str, str | None],
    config: BankCsvConfig,
    row_no: int,
) -> ParsedBankTransaction:
    txn_date_raw = row.get(config.date_column)
    narration = row.get(config.narration_column)

    if txn_date_raw is None or not txn_date_raw.strip():
        raise BankCsvImportError(f"Row {row_no}: missing transaction date")

    if narration is None or not narration.strip():
        raise BankCsvImportError(f"Row {row_no}: missing narration")

    txn_date = _transaction_date(
        txn_date_raw,
        config.date_format,
        row_no,
    )

    if config.amount_column is not None:
        raw_amount = row.get(config.amount_column)

        if raw_amount is None or not raw_amount.strip():
            raise BankCsvImportError(f"Row {row_no}: missing amount")

        signed_amount = _decimal(
            raw_amount,
            config.amount_column,
            row_no,
        )

        if signed_amount == 0:
            raise BankCsvImportError(f"Row {row_no}: amount cannot be zero")

        direction = "credit" if signed_amount > 0 else "debit"
        amount = abs(signed_amount)

    else:
        debit = _optional_decimal(
            row.get(config.debit_column),
            config.debit_column,
            row_no,
        )
        credit = _optional_decimal(
            row.get(config.credit_column),
            config.credit_column,
            row_no,
        )

        if (debit is None) == (credit is None):
            raise BankCsvImportError(
                f"Row {row_no}: exactly one of debit or credit "
                "must contain an amount"
            )

        if debit is not None:
            if debit <= 0:
                raise BankCsvImportError(
                    f"Row {row_no}: debit amount must be positive"
                )
            amount = debit
            direction = "debit"
        else:
            if credit is None or credit <= 0:
                raise BankCsvImportError(
                    f"Row {row_no}: credit amount must be positive"
                )
            amount = credit
            direction = "credit"

    balance = _optional_decimal(
        row.get(config.balance_column) if config.balance_column else None,
        config.balance_column or "balance",
        row_no,
    )

    bank_ref = (
        row.get(config.reference_column)
        if config.reference_column
        else None
    )
    bank_ref = bank_ref.strip() if bank_ref and bank_ref.strip() else None

    return ParsedBankTransaction(
        source_row_no=row_no,
        txn_date=txn_date,
        amount=amount,
        direction=direction,
        narration_raw=narration,
        bank_ref=bank_ref,
        balance=balance,
    )


def parse_bank_csv(
    path: str | Path,
    config: BankCsvConfig,
) -> ParsedBankFile:
    file_path = Path(path)
    raw_bytes = file_path.read_bytes()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise BankCsvImportError(
            "Bank CSV must use UTF-8 encoding."
        ) from exc

    try:
        reader = csv.DictReader(
            StringIO(text),
            delimiter=config.delimiter,
            strict=True,
        )

        headers = reader.fieldnames
        if not headers:
            raise BankCsvImportError("CSV is empty or has no header row.")

        if len(headers) != len(set(headers)):
            raise BankCsvImportError("CSV contains duplicate column headers.")

        required_columns = {
            config.date_column,
            config.narration_column,
        }

        if config.amount_column:
            required_columns.add(config.amount_column)
        else:
            required_columns.update(
                {config.debit_column, config.credit_column}
            )

        if config.reference_column:
            required_columns.add(config.reference_column)
        if config.balance_column:
            required_columns.add(config.balance_column)

        missing = required_columns - set(headers)
        if missing:
            raise BankCsvImportError(
                f"CSV is missing configured columns: {sorted(missing)}"
            )

        transactions = []

        for row_no, row in enumerate(reader, start=2):
            if row is None or all(
                value is None or not value.strip()
                for value in row.values()
            ):
                continue

            if None in row:
                raise BankCsvImportError(
                    f"Row {row_no}: more values than the CSV header."
                )

            if any(value is None for value in row.values()):
                raise BankCsvImportError(
                    f"Row {row_no}: missing values; "
                    "the row has fewer fields than the CSV header."
                )

            transactions.append(
                _parse_transaction(row, config, row_no)
            )

    except csv.Error as exc:
        raise BankCsvImportError(f"Malformed CSV: {exc}") from exc

    if not transactions:
        raise BankCsvImportError("CSV contains no transaction rows.")

    return ParsedBankFile(
        sha256=sha256,
        original_name=file_path.name,
        transactions=tuple(transactions),
    )
