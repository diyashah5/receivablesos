from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from decimal import Decimal


RULE_VERSION = "v1"


@dataclass(frozen=True)
class CandidateEvaluation:
    tally_receipt_id: int
    status: str
    band: str
    evidence: dict


def _normalise_reference(value: str | None) -> str | None:
    if value is None:
        return None

    normalised = value.strip().upper()
    return normalised or None

def calculate_evidence_hash(evidence: dict) -> str:
    financial_facts = {
        key: value
        for key, value in evidence.items()
        if key != "date_window_days"
    }

    payload = {
        "rule_version": RULE_VERSION,
        "evidence": financial_facts,
    }
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

def evaluate_candidates(
    bank_transaction,
    receipts,
    date_window_days: int = 3,
) -> list[CandidateEvaluation]:
    """Evaluate eligible Tally receipts for one bank transaction.

    Only exact-amount matches within the date window are considered.
    A unique strong candidate is suggested, never approved.
    """

    if date_window_days < 0:
        raise ValueError("date_window_days cannot be negative")

    if (
        bank_transaction.direction != "credit"
        or bank_transaction.parse_status != "ok"
    ):
        return []

    candidates = []

    bank_reference = _normalise_reference(
        bank_transaction.bank_ref
    )

    for receipt in receipts:
        if not receipt.is_bank:
            continue

        if receipt.amount != bank_transaction.amount:
            continue

        date_difference = abs(
            (bank_transaction.txn_date - receipt.voucher_date).days
        )

        if date_difference > date_window_days:
            continue

        instrument_reference = _normalise_reference(
            receipt.instrument_number
        )

        if bank_reference and instrument_reference:
            reference_matches = (
                bank_reference == instrument_reference
            )
        else:
            reference_matches = None

        if reference_matches is True:
            band = "strong"
        elif reference_matches is False:
            band = "low"
        else:
            band = "medium"

        evidence = {
            "rule_version": RULE_VERSION,
            "amount_match": True,
            "amount": format(bank_transaction.amount, ".2f"),
            "bank_date": bank_transaction.txn_date.isoformat(),
            "receipt_date": receipt.voucher_date.isoformat(),
            "date_difference_days": date_difference,
            "date_window_days": date_window_days,
            "bank_reference": bank_transaction.bank_ref,
            "instrument_number": receipt.instrument_number,
            "reference_match": reference_matches,
        }

        candidates.append(
            CandidateEvaluation(
                tally_receipt_id=receipt.id,
                status="needs_review",
                band=band,
                evidence=evidence,
            )
        )

    # A candidate is suggested only when it is the sole strong candidate.
    if len(candidates) == 1 and candidates[0].band == "strong":
        candidate = candidates[0]
        candidates[0] = CandidateEvaluation(
            tally_receipt_id=candidate.tally_receipt_id,
            status="suggested",
            band=candidate.band,
            evidence=candidate.evidence,
        )

    return candidates
