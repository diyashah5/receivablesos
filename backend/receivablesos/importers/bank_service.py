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

            for transaction in parsed.transactions:
                db.add(
                    BankTransaction(
                        import_file_id=import_file.id,
                        source_row_no=transaction.source_row_no,
                        txn_date=transaction.txn_date,
                        amount=transaction.amount,
                        direction=transaction.direction,
                        narration_raw=transaction.narration_raw,
                        bank_ref=transaction.bank_ref,
                        balance=transaction.balance,
                        parse_status="ok",
                    )
                )

            db.flush()

            return BankImportResult(
                import_file_id=import_file.id,
                transactions_imported=len(parsed.transactions),
            )

    except IntegrityError as exc:
        raise BankPersistenceError(
            "Bank import failed because one or more records conflict "
            "with existing database data. No records were imported."
        ) from exc
