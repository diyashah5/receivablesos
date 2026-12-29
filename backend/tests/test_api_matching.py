from fastapi.testclient import TestClient
from sqlalchemy import select

from receivablesos.api.dependencies import get_db
from receivablesos.main import app
from receivablesos.models import MatchSuggestion
from test_matching_service import setup_match_data


def test_matching_run_succeeds(db):
    setup_match_data(db)
    db.commit()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.post("/matching/run", json={})

        assert response.status_code == 200
        assert response.json() == {
            "transactions_evaluated": 1,
            "suggestions_created": 1,
        }

        suggestions = list(db.scalars(select(MatchSuggestion)))
        assert len(suggestions) == 1
        assert suggestions[0].status == "suggested"
    finally:
        app.dependency_overrides.clear()


def test_matching_run_rejects_negative_date_window(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.post(
                "/matching/run",
                json={"date_window_days": -1},
            )

        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
