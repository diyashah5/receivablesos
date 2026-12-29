from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from receivablesos.importers.tally_xml import ParsedTallyFile
from receivablesos.importers.investigation_service import (
    list_investigation_queue,
)
from receivablesos.models import Customer, ImportFile, TallyReceipt



class DuplicateTallyImportError(ValueError):
    """Raised when the same Tally file has already been imported."""


class TallyPersistenceError(ValueError):
    """Raised when imported Tally data conflicts with existing database records."""


@dataclass(frozen=True)
class TallyImportResult:
    import_file_id: int
    receipts_imported: int
    receipts_updated: int
    receipts_unchanged: int
    customers_created: int


def import_tally_daybook(
    db: Session,
    parsed: ParsedTallyFile,
) -> TallyImportResult:
    try:
        with db.begin():
            existing_file_id = db.scalar(
                select(ImportFile.id).where(
                    ImportFile.sha256 == parsed.sha256
                )
            )

            if existing_file_id is not None:
                raise DuplicateTallyImportError(
                    f"This file has already been imported "
                    f"(import ID {existing_file_id})."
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
            receipts_imported = 0
            receipts_updated = 0
            receipts_unchanged = 0
            bank_receipt_imported = False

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

                existing_receipt = db.scalar(
                    select(TallyReceipt).where(
                        TallyReceipt.tally_guid == receipt.tally_guid
                    )
                )

                if existing_receipt is None:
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
                    receipts_imported += 1
                    if receipt.is_bank:
                        bank_receipt_imported = True
                    continue

                # Financial and party details must not silently change.
                unchanged_facts = (
                    existing_receipt.customer_id == customer.id
                    and existing_receipt.fy == receipt.fy
                    and existing_receipt.voucher_type == receipt.voucher_type
                    and existing_receipt.voucher_date == receipt.voucher_date
                    and existing_receipt.amount == receipt.amount
                    and existing_receipt.instrument_number == receipt.instrument_number
                    and existing_receipt.counter_ledger_name
                    == receipt.counter_ledger_name
                    and existing_receipt.is_bank == receipt.is_bank
                )

                if not unchanged_facts:
                    raise TallyPersistenceError(
                        f"Tally GUID {receipt.tally_guid!r} already exists "
                        "with different financial or party details. "
                        "No records were imported."
                    )

                if existing_receipt.voucher_no != receipt.voucher_no:
                    existing_receipt.voucher_no = receipt.voucher_no
                    existing_receipt.import_file_id = import_file.id
                    existing_receipt.source_row_no = receipt.source_row_no
                    receipts_updated += 1
                else:
                    receipts_unchanged += 1

            db.flush()

            if bank_receipt_imported:
                queue = list_investigation_queue(db)

                for item in queue:
                    transaction = item["transaction"]

                    if (
                        item["status"] == "unmatched"
                        and transaction.parse_status == "ok"
                        and transaction.last_matched_at is not None
                    ):
                        transaction.last_matched_at = None

            return TallyImportResult(
                import_file_id=import_file.id,
                receipts_imported=receipts_imported,
                receipts_updated=receipts_updated,
                receipts_unchanged=receipts_unchanged,
                customers_created=customers_created,
            )

    except IntegrityError as exc:
        raise TallyPersistenceError(
            "Tally import failed because one or more records conflict "
            "with existing database data. No records were imported."
        ) from exc
