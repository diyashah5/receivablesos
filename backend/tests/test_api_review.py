from fastapi.testclient import TestClient
from sqlalchemy import select

from receivablesos.api.dependencies import get_db
from receivablesos.main import app
from receivablesos.models import ReviewEvent
from test_review_service import create_suggestion


def test_approve_suggestion_api(db):
    suggestion_id = create_suggestion(db)

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.post(
                f"/suggestions/{suggestion_id}/approve"
            )

        assert response.status_code == 200
        assert response.json()["status"] == "approved"

        event = db.scalar(
            select(ReviewEvent).where(
                ReviewEvent.match_suggestion_id == suggestion_id
            )
        )
        assert event is not None
        assert event.event_type == "approved"
        assert event.actor == "local_reviewer"
    finally:
        app.dependency_overrides.clear()


def test_reject_suggestion_api(db):
    suggestion_id = create_suggestion(db, suffix="reject")

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.post(
                f"/suggestions/{suggestion_id}/reject",
                json={
                    "reason": "wrong_amount",
                    "note": "Amount does not match.",
                },
            )

        assert response.status_code == 200
        assert response.json()["status"] == "rejected"
        assert response.json()["reason"] == "wrong_amount"

        event = db.scalar(
            select(ReviewEvent).where(
                ReviewEvent.match_suggestion_id == suggestion_id
            )
        )
        assert event.event_type == "rejected"
        assert event.reason == "wrong_amount"
        assert event.note == "Amount does not match."
    finally:
        app.dependency_overrides.clear()


def test_add_suggestion_note_api(db):
    suggestion_id = create_suggestion(db, suffix="note")

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.post(
                f"/suggestions/{suggestion_id}/notes",
                json={"note": "Verified the bank reference."},
            )

        assert response.status_code == 200
        assert response.json()["status"] == "note_added"

        event = db.scalar(
            select(ReviewEvent).where(
                ReviewEvent.match_suggestion_id == suggestion_id
            )
        )
        assert event.event_type == "note"
        assert event.note == "Verified the bank reference."
        assert event.actor == "local_reviewer"
    finally:
        app.dependency_overrides.clear()


def test_suggestion_history_api(db):
    suggestion_id = create_suggestion(db, suffix="history")

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            client.post(
                f"/suggestions/{suggestion_id}/notes",
                json={"note": "Checked the reference."},
            )
            client.post(
                f"/suggestions/{suggestion_id}/approve"
            )
            response = client.get(
                f"/suggestions/{suggestion_id}/history"
            )

        assert response.status_code == 200
        history = response.json()
        assert [event["event_type"] for event in history] == [
            "note",
            "approved",
        ]
        assert history[0]["note"] == "Checked the reference."
        assert history[1]["actor"] == "local_reviewer"
        assert history[0]["created_at"]
    finally:
        app.dependency_overrides.clear()
