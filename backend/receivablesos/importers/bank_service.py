from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from receivablesos.importers.bank_csv import ParsedBankFile
from receivablesos.models import BankTransaction, ImportFile


class DuplicateBankImportError(ValueError):
    """Raised when the same bank CSV has already been imported."""


class BankPersistenceError(ValueError):
    """Raised when bank data conflicts with existing database records."""


@dataclass(frozen=True)
class BankImportResult:
    import_file_id: int
    transactions_imported: int
    transactions_skipped: int


def import_bank_csv(
    db: Session,
    parsed: ParsedBankFile,
) -> BankImportResult:
    try:
        # This service expects a fresh Session with no active transaction.
        with db.begin():
            existing = db.scalar(
                select(ImportFile.id).where(
                    ImportFile.sha256 == parsed.sha256
                )
            )

            if existing is not None:
                raise DuplicateBankImportError(
                    f"This file has already been imported "
                    f"(import ID {existing})."
                )

            import_file = ImportFile(
                file_kind="bank_csv",
                original_name=parsed.original_name,
                sha256=parsed.sha256,
                row_count=len(parsed.transactions),
            )
            db.add(import_file)
            db.flush()

            imported_count = 0
            skipped_count = 0
            seen_transaction_keys = set()

            for transaction in parsed.transactions:
                normalised_ref = (
                    transaction.bank_ref.strip().upper()
                    if transaction.bank_ref and transaction.bank_ref.strip()
                    else None
                )

                if normalised_ref:
                    transaction_key = (
                        transaction.txn_date,
                        transaction.amount,
                        transaction.direction,
                        normalised_ref,
                    )

                    if transaction_key in seen_transaction_keys:
                        skipped_count += 1
                        continue

                    seen_transaction_keys.add(transaction_key)

                is_duplicate = False

                if normalised_ref:
                    existing_transaction = db.scalar(
                        select(BankTransaction.id).where(
                            BankTransaction.txn_date == transaction.txn_date,
                            BankTransaction.amount == transaction.amount,
                            BankTransaction.direction == transaction.direction,
                            BankTransaction.bank_ref == normalised_ref,
                        )
                    )

                    if existing_transaction is not None:
                        is_duplicate = True

                if is_duplicate:
                    skipped_count += 1
                    continue

                db.add(
                    BankTransaction(
                        import_file_id=import_file.id,
                        source_row_no=transaction.source_row_no,
                        txn_date=transaction.txn_date,
                        amount=transaction.amount,
                        direction=transaction.direction,
                        narration_raw=transaction.narration_raw,
                        bank_ref=normalised_ref,
                        balance=transaction.balance,
                        parse_status="ok",
                    )
                )
                imported_count += 1

            db.flush()

            return BankImportResult(
                import_file_id=import_file.id,
                transactions_imported=imported_count,
                transactions_skipped=skipped_count,
            )

    except IntegrityError as exc:
        raise BankPersistenceError(
            "Bank import failed because one or more records conflict "
            "with existing database data. No records were imported."
        ) from exc
