from fastapi.testclient import TestClient

from receivablesos.api.dependencies import get_db
from receivablesos.main import app
from receivablesos.models import ImportFile, TallyReceipt
from sqlalchemy import select

from test_tally_xml import receipt_voucher, write_xml


def test_tally_upload_succeeds(db, tmp_path):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        xml_path = write_xml(tmp_path, receipt_voucher())

        with TestClient(app) as client:
            response = client.post(
                "/imports/tally",
                files={
                    "file": (
                        "demo-daybook.xml",
                        xml_path.read_bytes(),
                        "application/xml",
                    )
                },
            )

        assert response.status_code == 200
        assert response.json()["receipts_imported"] == 1
        assert response.json()["customers_created"] == 1

        imported_file = db.scalar(select(ImportFile))
        assert imported_file.original_name == "demo-daybook.xml"
        assert len(db.scalars(select(TallyReceipt)).all()) == 1
    finally:
        app.dependency_overrides.clear()


def test_duplicate_tally_upload_returns_409(db, tmp_path):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        xml_path = write_xml(tmp_path, receipt_voucher())
        upload = {
            "file": (
                "demo-daybook.xml",
                xml_path.read_bytes(),
                "application/xml",
            )
        }

        with TestClient(app) as client:
            first = client.post("/imports/tally", files=upload)
            second = client.post("/imports/tally", files=upload)

        assert first.status_code == 200
        assert second.status_code == 409
    finally:
        app.dependency_overrides.clear()


def test_invalid_tally_xml_returns_422(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.post(
                "/imports/tally",
                files={
                    "file": (
                        "broken.xml",
                        b"not valid Tally XML",
                        "application/xml",
                    )
                },
            )

        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_list_imports_returns_newest_first_without_hash(db):
    from datetime import datetime, timezone

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    older = ImportFile(
        file_kind="tally_daybook",
        original_name="older.xml",
        sha256="a" * 64,
        row_count=4,
        imported_at=datetime(2026, 12, 28, tzinfo=timezone.utc),
    )
    newer = ImportFile(
        file_kind="bank_csv",
        original_name="newer.csv",
        sha256="b" * 64,
        row_count=10,
        imported_at=datetime(2026, 12, 29, tzinfo=timezone.utc),
    )
    db.add_all([older, newer])
    db.commit()

    try:
        with TestClient(app) as client:
            response = client.get("/imports")

        assert response.status_code == 200
        data = response.json()

        assert [item["original_name"] for item in data] == [
            "newer.csv",
            "older.xml",
        ]
        assert data[0]["file_kind"] == "bank_csv"
        assert data[0]["row_count"] == 10
        assert "sha256" not in data[0]
    finally:
        app.dependency_overrides.clear()
