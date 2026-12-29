from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from receivablesos.models.import_file import ImportFile

from receivablesos.api.dependencies import get_db
from receivablesos.importers.tally_xml import (
    TallyImportError,
    parse_tally_daybook,
)
from receivablesos.importers.tally_service import (
    DuplicateTallyImportError,
    TallyPersistenceError,
    import_tally_daybook,
)

router = APIRouter(prefix="/imports", tags=["imports"])


@router.post("/tally")
def upload_tally(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    filename = (file.filename or "upload.xml").replace("\\", "/").rsplit("/", 1)[-1]

    if not filename.lower().endswith(".xml"):
        raise HTTPException(
            status_code=422,
            detail="Please upload a Tally XML file.",
        )

    try:
        with TemporaryDirectory(prefix="receivablesos-") as temp_dir:
            temp_path = Path(temp_dir) / filename
            temp_path.write_bytes(file.file.read())

            parsed = parse_tally_daybook(temp_path)
            result = import_tally_daybook(db, parsed)

    except TallyImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DuplicateTallyImportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except TallyPersistenceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return {
        "import_file_id": result.import_file_id,
        "receipts_imported": result.receipts_imported,
        "receipts_updated": result.receipts_updated,
        "receipts_unchanged": result.receipts_unchanged,
        "customers_created": result.customers_created,
    }


from receivablesos.importers.bank_csv import (
    BankCsvConfig,
    BankCsvImportError,
    parse_bank_csv,
)
from receivablesos.importers.bank_service import (
    BankPersistenceError,
    DuplicateBankImportError,
    import_bank_csv,
)


DEMO_BANK_CONFIG = BankCsvConfig(
    date_column="Date",
    amount_column="Amount",
    narration_column="Narration",
    date_format="%d-%m-%Y",
    reference_column="Reference",
    balance_column="Balance",
)


@router.post("/bank")
def upload_bank_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    filename = (file.filename or "upload.csv").replace("\\", "/").rsplit("/", 1)[-1]

    if not filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=422,
            detail="Please upload a bank CSV file.",
        )

    try:
        with TemporaryDirectory(prefix="receivablesos-") as temp_dir:
            temp_path = Path(temp_dir) / filename
            temp_path.write_bytes(file.file.read())

            parsed = parse_bank_csv(temp_path, DEMO_BANK_CONFIG)
            result = import_bank_csv(db, parsed)

    except BankCsvImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DuplicateBankImportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except BankPersistenceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return {
        "import_file_id": result.import_file_id,
        "transactions_imported": result.transactions_imported,
        "transactions_skipped": result.transactions_skipped,
    }


@router.get("")
def list_imports(db: Session = Depends(get_db)):
    imports = db.scalars(
        select(ImportFile).order_by(
            ImportFile.imported_at.desc(),
            ImportFile.id.desc(),
        )
    ).all()

    return [
        {
            "id": item.id,
            "file_kind": item.file_kind,
            "original_name": item.original_name,
            "imported_at": item.imported_at,
            "row_count": item.row_count,
        }
        for item in imports
    ]
