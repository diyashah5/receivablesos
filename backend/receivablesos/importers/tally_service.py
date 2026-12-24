from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from receivablesos.importers.tally_xml import ParsedTallyFile
from receivablesos.models import Customer, ImportFile, TallyReceipt


class DuplicateTallyImportError(ValueError):
    """Raised when the same Tally file has already been imported."""


class TallyPersistenceError(ValueError):
    """Raised when imported Tally data conflicts with existing database records."""


@dataclass(frozen=True)
class TallyImportResult:
    import_file_id: int
    receipts_imported: int
    customers_created: int


def import_tally_daybook(
    db: Session,
    parsed: ParsedTallyFile,
) -> TallyImportResult:
    try:
        # This service expects a fresh Session with no active transaction.
        with db.begin():
            existing = db.scalar(
                select(ImportFile.id).where(
                    ImportFile.sha256 == parsed.sha256
                )
            )

            if existing is not None:
                raise DuplicateTallyImportError(
                    f"This file has already been imported (import ID {existing})."
                )

            import_file = ImportFile(
                file_kind="tally_daybook",
                original_name=parsed.original_name,
                sha256=parsed.sha256,
                row_count=len(parsed.receipts),
            )
            db.add(import_file)
            db.flush()

            customer_cache: dict[str, Customer] = {}
            customers_created = 0

            for receipt in parsed.receipts:
                ledger_name = receipt.customer_ledger_name
                customer = customer_cache.get(ledger_name)

                if customer is None:
                    customer = db.scalar(
                        select(Customer).where(
                            Customer.ledger_name == ledger_name
                        )
                    )

                    if customer is None:
                        customer = Customer(ledger_name=ledger_name)
                        db.add(customer)
                        db.flush()
                        customers_created += 1

                    customer_cache[ledger_name] = customer

                db.add(
                    TallyReceipt(
                        customer_id=customer.id,
                        fy=receipt.fy,
                        voucher_type=receipt.voucher_type,
                        voucher_no=receipt.voucher_no,
                        voucher_date=receipt.voucher_date,
                        amount=receipt.amount,
                        instrument_number=receipt.instrument_number,
                        tally_guid=receipt.tally_guid,
                        counter_ledger_name=receipt.counter_ledger_name,
                        is_bank=receipt.is_bank,
                        import_file_id=import_file.id,
                        source_row_no=receipt.source_row_no,
                    )
                )

            db.flush()

            return TallyImportResult(
                import_file_id=import_file.id,
                receipts_imported=len(parsed.receipts),
                customers_created=customers_created,
            )

    except IntegrityError as exc:
        raise TallyPersistenceError(
            "Tally import failed because one or more records conflict "
            "with existing database data. No records were imported."
        ) from exc
