from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


class TallyImportError(ValueError):
    """Raised when a Tally export cannot be safely interpreted."""


@dataclass(frozen=True)
class ParsedReceipt:
    source_row_no: int
    fy: int
    voucher_type: str
    voucher_no: str
    voucher_date: date
    customer_ledger_name: str
    amount: Decimal
    tally_guid: str
    counter_ledger_name: str
    is_bank: bool
    instrument_number: str | None


@dataclass(frozen=True)
class ParsedTallyFile:
    sha256: str
    original_name: str
    receipts: tuple[ParsedReceipt, ...]
    voucher_count: int


def _tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _direct_text(element: ET.Element, name: str) -> str | None:
    for child in element:
        if _tag(child) == name:
            return child.text.strip() if child.text else None
    return None


def _required_text(element: ET.Element, name: str) -> str:
    value = _direct_text(element, name)
    if not value:
        raise TallyImportError(f"Missing required field: {name}")
    return value


def _decimal(value: str, field: str) -> Decimal:
    try:
        result = Decimal(value.strip())
    except (InvalidOperation, ValueError):
        raise TallyImportError(f"Invalid decimal in {field}: {value!r}")

    if not result.is_finite():
        raise TallyImportError(f"Non-finite decimal in {field}")

    return result


def _voucher_date(value: str) -> date:
    if not re.fullmatch(r"\d{8}", value):
        raise TallyImportError(f"Invalid Tally date: {value!r}")

    try:
        return date(int(value[:4]), int(value[4:6]), int(value[6:8]))
    except ValueError as exc:
        raise TallyImportError(f"Invalid Tally date: {value!r}") from exc


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in element if _tag(child) == name]


def _parse_receipt(voucher: ET.Element, source_row_no: int) -> ParsedReceipt:
    customer = _required_text(voucher, "PARTYLEDGERNAME")
    voucher_no = _required_text(voucher, "VOUCHERNUMBER")
    tally_guid = _required_text(voucher, "GUID")
    voucher_date = _voucher_date(_required_text(voucher, "DATE"))

    ledger_entries = [
        entry
        for entry in voucher
        if _tag(entry) in ("ALLLEDGERENTRIES.LIST", "LEDGERENTRIES.LIST")
    ]

    party_entries = [
        entry for entry in ledger_entries
        if _direct_text(entry, "LEDGERNAME") == customer
    ]

    if len(party_entries) != 1:
        raise TallyImportError(
            f"Receipt {voucher_no}: expected exactly one customer ledger entry; "
            f"found {len(party_entries)}"
        )

    party_amount = _direct_text(party_entries[0], "AMOUNT")
    if party_amount is None:
        raise TallyImportError(f"Receipt {voucher_no}: missing party amount")

    amount = _decimal(party_amount, "party ledger amount")
    if amount <= 0:
        raise TallyImportError(
            f"Receipt {voucher_no}: party ledger amount must be positive"
        )

    counter_entries = [
        entry for entry in ledger_entries
        if entry is not party_entries[0]
    ]

    if len(counter_entries) != 1:
        raise TallyImportError(
            f"Receipt {voucher_no}: expected exactly one counter ledger; "
            f"found {len(counter_entries)}"
        )

    counter_ledger = _required_text(counter_entries[0], "LEDGERNAME")
    counter_amount_text = _direct_text(counter_entries[0], "AMOUNT")

    if counter_amount_text is None:
        raise TallyImportError(
            f"Receipt {voucher_no}: missing counter ledger amount"
        )

    counter_amount = _decimal(counter_amount_text, "counter ledger amount")

    if counter_amount != -amount:
        raise TallyImportError(
            f"Receipt {voucher_no}: party and counter ledger amounts do not balance"
        )

    bank_allocations = [
        allocation
        for allocation in counter_entries[0]
        if _tag(allocation) == "BANKALLOCATIONS.LIST"
        and any(child.text and child.text.strip() for child in allocation)
    ]

    is_bank = False
    instrument_number = None

    if bank_allocations:
        if len(bank_allocations) != 1:
            raise TallyImportError(
                f"Receipt {voucher_no}: multiple bank allocations are not supported"
            )

        bank_amount_text = _direct_text(bank_allocations[0], "AMOUNT")
        if bank_amount_text is None:
            raise TallyImportError(
                f"Receipt {voucher_no}: bank allocation has no amount"
            )

        bank_amount = _decimal(bank_amount_text, "bank allocation amount")

        if abs(bank_amount) != amount:
            raise TallyImportError(
                f"Receipt {voucher_no}: bank allocation amount does not "
                "agree with receipt amount"
            )

        is_bank = True
        instrument_number = _direct_text(
            bank_allocations[0], "INSTRUMENTNUMBER"
        )

    fy = voucher_date.year if voucher_date.month >= 4 else voucher_date.year - 1

    return ParsedReceipt(
        source_row_no=source_row_no,
        fy=fy,
        voucher_type="Receipt",
        voucher_no=voucher_no,
        voucher_date=voucher_date,
        customer_ledger_name=customer,
        amount=amount,
        tally_guid=tally_guid,
        counter_ledger_name=counter_ledger,
        is_bank=is_bank,
        instrument_number=instrument_number,
    )


def parse_tally_daybook(path: str | Path) -> ParsedTallyFile:
    path = Path(path)
    raw = path.read_bytes()

    if not raw:
        raise TallyImportError("The Tally export is empty")

    sha256 = hashlib.sha256(raw).hexdigest()

    try:
        xml_text = raw.decode("utf-16")
    except UnicodeDecodeError as exc:
        raise TallyImportError("Expected a UTF-16 Tally XML export") from exc

    # Tally emits this marker in the export. Remove only this exact
    # reference in memory; the original bytes and hash remain unchanged.
    xml_text = xml_text.replace("&#4;", "")

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise TallyImportError(f"Invalid Tally XML: {exc}") from exc

    vouchers = [
        element for element in root.iter()
        if _tag(element) == "VOUCHER"
    ]

    receipts = []
    seen_identities = set()
    seen_guids = set()

    for source_row_no, voucher in enumerate(vouchers, start=1):
        voucher_type = _direct_text(voucher, "VOUCHERTYPENAME")

        if voucher_type != "Receipt":
            continue
        is_cancelled = _direct_text(voucher, "ISCANCELLED")
        is_optional = _direct_text(voucher, "ISOPTIONAL")

        if is_cancelled and is_cancelled.casefold() == "yes":
            continue

        if is_optional and is_optional.casefold() == "yes":
            continue

        receipt = _parse_receipt(voucher, source_row_no)
        identity = (receipt.fy, receipt.voucher_type, receipt.voucher_no)

        if identity in seen_identities:
            raise TallyImportError(f"Duplicate receipt identity: {identity}")

        if receipt.tally_guid in seen_guids:
            raise TallyImportError(f"Duplicate receipt GUID: {receipt.tally_guid}")

        seen_identities.add(identity)
        seen_guids.add(receipt.tally_guid)
        receipts.append(receipt)

    return ParsedTallyFile(
        sha256=sha256,
        original_name=path.name,
        receipts=tuple(receipts),
        voucher_count=len(vouchers),
    )
