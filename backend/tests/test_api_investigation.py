from fastapi.testclient import TestClient

from receivablesos.api.dependencies import get_db
from receivablesos.main import app
from test_investigation_service import _setup, _add_suggestion
from receivablesos.models.review_event import ReviewEvent


def test_investigation_queue_returns_suggested_credit(db):
    transaction, receipt = _setup(db)
    suggestion = _add_suggestion(db, transaction, receipt)
    db.commit()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.get("/investigation")

        assert response.status_code == 200
        data = response.json()

        assert len(data) == 1
        assert data[0]["status"] == "suggested"
        assert data[0]["transaction"]["amount"] == "1000.00"
        assert data[0]["candidates"][0]["suggestion"]["id"] == suggestion.id
        assert data[0]["candidates"][0]["receipt"]["voucher_no"] == "R-001"
        assert data[0]["candidates"][0]["customer"]["ledger_name"] == "ABC Traders"
        assert data[0]["candidates"][0]["latest_decision"] is None
    finally:
        app.dependency_overrides.clear()


def test_investigation_can_include_approved_credits(db):
    transaction, receipt = _setup(db)
    suggestion = _add_suggestion(db, transaction, receipt)


    db.add(ReviewEvent(
        match_suggestion_id=suggestion.id,
        bank_transaction_id=transaction.id,
        tally_receipt_id=receipt.id,
        event_type="approved",
        actor="reviewer",
    ))
    db.commit()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.get("/investigation?include_resolved=true")

        assert response.status_code == 200
        data = response.json()

        assert len(data) == 1
        assert data[0]["status"] == "approved"
    finally:
        app.dependency_overrides.clear()
