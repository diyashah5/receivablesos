from fastapi.testclient import TestClient
from sqlalchemy import select

from receivablesos.api.dependencies import get_db
from receivablesos.main import app
from receivablesos.models import BankTransaction, ImportFile


def test_bank_upload_succeeds(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    csv_content = (
        "Date,Amount,Narration,Reference,Balance\n"
        "24-12-2026,1500.50,Customer payment,UTR123,8500.50\n"
        "25-12-2026,-250.00,ATM withdrawal,ATM456,8250.50\n"
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/imports/bank",
                files={
                    "file": (
                        "demo-bank.csv",
                        csv_content.encode(),
                        "text/csv",
                    )
                },
            )

        assert response.status_code == 200
        assert response.json()["transactions_imported"] == 2
        assert response.json()["transactions_skipped"] == 0

        imported_file = db.scalar(select(ImportFile))
        assert imported_file.original_name == "demo-bank.csv"

        transactions = db.scalars(select(BankTransaction)).all()
        assert len(transactions) == 2
        assert transactions[0].direction == "credit"
    finally:
        app.dependency_overrides.clear()


def test_duplicate_bank_upload_returns_409(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    csv_content = (
        "Date,Amount,Narration,Reference,Balance\n"
        "24-12-2026,1500.50,Customer payment,UTR123,8500.50\n"
    ).encode()

    try:
        with TestClient(app) as client:
            upload = {
                "file": ("demo-bank.csv", csv_content, "text/csv")
            }
            first = client.post("/imports/bank", files=upload)
            second = client.post("/imports/bank", files=upload)

        assert first.status_code == 200
        assert second.status_code == 409
    finally:
        app.dependency_overrides.clear()


def test_invalid_bank_csv_returns_422(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.post(
                "/imports/bank",
                files={
                    "file": (
                        "broken.csv",
                        b"Date,Amount\n24-12-2026,100\n",
                        "text/csv",
                    )
                },
            )

        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
