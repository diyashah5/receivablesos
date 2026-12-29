from pathlib import Path

import pytest

from receivablesos.importers.tally_xml import (
    TallyImportError,
    parse_tally_daybook,
)


def write_xml(tmp_path: Path, voucher: str) -> Path:
    path = tmp_path / "test-daybook.xml"
    xml = f"""<?xml version="1.0" encoding="UTF-16"?>
<ENVELOPE>
  <BODY>
    <DATA>
      <TALLYMESSAGE>
        {voucher}
      </TALLYMESSAGE>
    </DATA>
  </BODY>
</ENVELOPE>
"""
    path.write_bytes(xml.encode("utf-16"))
    return path


def receipt_voucher(
    voucher_type="Receipt",
    counter="Cash",
    bank_amount=None,
    party_amount="100.00",
    counter_amount="-100.00",
):
    bank_allocation = (
        f"""
        <BANKALLOCATIONS.LIST>
          <INSTRUMENTNUMBER>123456</INSTRUMENTNUMBER>
          <AMOUNT>{bank_amount}</AMOUNT>
        </BANKALLOCATIONS.LIST>
        """
        if bank_amount is not None
        else "<BANKALLOCATIONS.LIST />"
    )

    return f"""
    <VOUCHER>
      <DATE>20260731</DATE>
      <VOUCHERTYPENAME>{voucher_type}</VOUCHERTYPENAME>
      <VOUCHERNUMBER>1</VOUCHERNUMBER>
      <PARTYLEDGERNAME>Sunrise Electronics</PARTYLEDGERNAME>
      <GUID>test-guid-001</GUID>
      <ALLLEDGERENTRIES.LIST>
        <LEDGERNAME>Sunrise Electronics</LEDGERNAME>
        <AMOUNT>{party_amount}</AMOUNT>
      </ALLLEDGERENTRIES.LIST>
      <ALLLEDGERENTRIES.LIST>
        <LEDGERNAME>{counter}</LEDGERNAME>
        <AMOUNT>{counter_amount}</AMOUNT>
        {bank_allocation}
      </ALLLEDGERENTRIES.LIST>
    </VOUCHER>
    """


def test_cash_receipt_is_not_bank_matchable(tmp_path):
    path = write_xml(tmp_path, receipt_voucher())

    result = parse_tally_daybook(path)

    assert len(result.receipts) == 1
    receipt = result.receipts[0]
    assert receipt.amount == 100
    assert receipt.counter_ledger_name == "Cash"
    assert receipt.is_bank is False
    assert receipt.instrument_number is None


def test_bank_receipt_preserves_cheque_number(tmp_path):
    path = write_xml(
        tmp_path,
        receipt_voucher(counter="Demo Bank", bank_amount="-100.00"),
    )

    result = parse_tally_daybook(path)

    receipt = result.receipts[0]
    assert receipt.counter_ledger_name == "Demo Bank"
    assert receipt.is_bank is True
    assert receipt.instrument_number == "123456"


def test_non_receipt_voucher_is_ignored(tmp_path):
    path = write_xml(tmp_path, receipt_voucher(voucher_type="Payment"))

    result = parse_tally_daybook(path)

    assert result.voucher_count == 1
    assert result.receipts == ()


def test_bank_allocation_amount_mismatch_is_rejected(tmp_path):
    path = write_xml(
        tmp_path,
        receipt_voucher(counter="Demo Bank", bank_amount="-90.00"),
    )

    with pytest.raises(TallyImportError, match="bank allocation amount"):
        parse_tally_daybook(path)


def test_duplicate_customer_ledger_is_rejected(tmp_path):
    voucher = receipt_voucher()
    duplicate = """
    <ALLLEDGERENTRIES.LIST>
      <LEDGERNAME>Sunrise Electronics</LEDGERNAME>
      <AMOUNT>100.00</AMOUNT>
    </ALLLEDGERENTRIES.LIST>
    """
    voucher = voucher.replace("</VOUCHER>", duplicate + "</VOUCHER>")
    path = write_xml(tmp_path, voucher)

    with pytest.raises(TallyImportError, match="customer ledger entry"):
        parse_tally_daybook(path)


def test_multiple_counter_ledgers_are_rejected(tmp_path):
    voucher = receipt_voucher()
    extra = """
    <ALLLEDGERENTRIES.LIST>
      <LEDGERNAME>Another Bank</LEDGERNAME>
      <AMOUNT>0.00</AMOUNT>
    </ALLLEDGERENTRIES.LIST>
    """
    voucher = voucher.replace("</VOUCHER>", extra + "</VOUCHER>")
    path = write_xml(tmp_path, voucher)

    with pytest.raises(TallyImportError, match="counter ledger"):
        parse_tally_daybook(path)


def test_multiple_bank_allocations_are_rejected(tmp_path):
    voucher = receipt_voucher(counter="Demo Bank", bank_amount="-100.00")
    allocation = """
    <BANKALLOCATIONS.LIST>
      <INSTRUMENTNUMBER>654321</INSTRUMENTNUMBER>
      <AMOUNT>-100.00</AMOUNT>
    </BANKALLOCATIONS.LIST>
    """
    voucher = voucher.replace(
        "</ALLLEDGERENTRIES.LIST>",
        allocation + "</ALLLEDGERENTRIES.LIST>",
    )
    path = write_xml(tmp_path, voucher)

    with pytest.raises(TallyImportError, match="multiple bank allocations"):
        parse_tally_daybook(path)


def test_invalid_voucher_date_is_rejected(tmp_path):
    voucher = receipt_voucher().replace("20260731", "20261340")
    path = write_xml(tmp_path, voucher)

    with pytest.raises(TallyImportError, match="Invalid Tally date"):
        parse_tally_daybook(path)


def test_malformed_xml_is_rejected(tmp_path):
    path = tmp_path / "malformed.xml"
    path.write_bytes(
        '<?xml version="1.0" encoding="UTF-16"?><ENVELOPE>'.encode("utf-16")
    )

    with pytest.raises(TallyImportError, match="Invalid Tally XML"):
        parse_tally_daybook(path)


def test_hash_uses_original_unmodified_bytes(tmp_path):
    import hashlib

    path = write_xml(tmp_path, receipt_voucher())
    original_bytes = path.read_bytes()

    result = parse_tally_daybook(path)

    assert result.sha256 == hashlib.sha256(original_bytes).hexdigest()
    assert path.read_bytes() == original_bytes

def test_cancelled_receipt_is_ignored(tmp_path):
    voucher = receipt_voucher().replace(
        "<VOUCHERNUMBER>1</VOUCHERNUMBER>",
        "<VOUCHERNUMBER>1</VOUCHERNUMBER><ISCANCELLED>Yes</ISCANCELLED>",
    )
    path = write_xml(tmp_path, voucher)

    result = parse_tally_daybook(path)

    assert result.receipts == ()


def test_optional_receipt_is_ignored(tmp_path):
    voucher = receipt_voucher().replace(
        "<VOUCHERNUMBER>1</VOUCHERNUMBER>",
        "<VOUCHERNUMBER>1</VOUCHERNUMBER><ISOPTIONAL>Yes</ISOPTIONAL>",
    )
    path = write_xml(tmp_path, voucher)

    result = parse_tally_daybook(path)

    assert result.receipts == ()