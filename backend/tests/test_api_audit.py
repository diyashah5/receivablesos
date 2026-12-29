from datetime import datetime, timezone

from fastapi.testclient import TestClient

from receivablesos.api.dependencies import get_db
from receivablesos.main import app
from receivablesos.models import MatchSuggestion
from test_review_service import create_suggestion


def test_review_events_returns_complete_audit_data(db):
    suggestion_id = create_suggestion(db, suffix="audit")

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            client.post(
                f"/suggestions/{suggestion_id}/notes",
                json={"note": "Checked bank narration."},
            )
            response = client.get("/review-events")

        assert response.status_code == 200
        events = response.json()
        assert len(events) == 1

        event = events[0]
        assert event["event_type"] == "note"
        assert event["actor"] == "local_reviewer"
        assert event["note"] == "Checked bank narration."
        assert event["suggestion_id"] == suggestion_id
        assert event["bank_transaction"]["amount"] == "3000.00"
        assert event["bank_transaction"]["narration"] == (
            "Customer audit CHQaudit"
        )
        assert event["receipt"]["voucher_type"] == "Receipt"
        assert event["receipt"]["voucher_no"] == "4"
        assert event["receipt"]["customer"] == "Customer audit"
    finally:
        app.dependency_overrides.clear()


def test_review_events_filter_and_newest_first(db):
    first = create_suggestion(db, suffix="auditfirst", voucher_no="41")
    second = create_suggestion(db, suffix="auditsecond", voucher_no="42")

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            client.post(
                f"/suggestions/{first}/notes",
                json={"note": "First note."},
            )
            client.post(
                f"/suggestions/{second}/reject",
                json={"reason": "wrong_amount"},
            )

            response = client.get("/review-events")
            filtered = client.get(
                "/review-events",
                params={"event_type": "rejected"},
            )

        assert response.status_code == 200
        assert [event["event_type"] for event in response.json()] == [
            "rejected",
            "note",
        ]
        assert filtered.status_code == 200
        assert len(filtered.json()) == 1
        assert filtered.json()[0]["suggestion_id"] == second
    finally:
        app.dependency_overrides.clear()


def test_review_events_include_superseded_suggestions(db):
    suggestion_id = create_suggestion(db, suffix="auditsuperseded")

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            client.post(
                f"/suggestions/{suggestion_id}/notes",
                json={"note": "Recorded before superseding."},
            )

            suggestion = db.get(MatchSuggestion, suggestion_id)
            suggestion.superseded_at = datetime.now(timezone.utc)
            db.commit()

            response = client.get("/review-events")

        assert response.status_code == 200
        events = response.json()
        assert len(events) == 1
        assert events[0]["suggestion_id"] == suggestion_id
        assert events[0]["note"] == "Recorded before superseding."
    finally:
        app.dependency_overrides.clear()


def test_review_events_reject_invalid_event_type(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            response = client.get(
                "/review-events",
                params={"event_type": "invalid"},
            )

        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
