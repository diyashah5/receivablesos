from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from receivablesos.api.dependencies import get_db
from receivablesos.api.schemas import NoteRequest, RejectRequest
from receivablesos.importers.review_service import (
    InvalidReviewActionError,
    ReviewNotFoundError,
    add_review_note,
    approve_match,
    get_review_history,
    reject_match,
)

router = APIRouter(prefix="/suggestions", tags=["review"])

REVIEWER = "local_reviewer"


@router.post("/{suggestion_id}/approve")
def approve_suggestion(
    suggestion_id: int,
    db: Session = Depends(get_db),
):
    try:
        event_id = approve_match(db, suggestion_id, REVIEWER)
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidReviewActionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return {"event_id": event_id, "status": "approved"}


@router.post("/{suggestion_id}/reject")
def reject_suggestion(
    suggestion_id: int,
    request: RejectRequest,
    db: Session = Depends(get_db),
):
    try:
        event_id = reject_match(
            db,
            suggestion_id,
            REVIEWER,
            request.reason,
            request.note,
        )
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidReviewActionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return {
        "event_id": event_id,
        "status": "rejected",
        "reason": request.reason,
    }


@router.post("/{suggestion_id}/notes")
def add_suggestion_note(
    suggestion_id: int,
    request: NoteRequest,
    db: Session = Depends(get_db),
):
    try:
        event_id = add_review_note(
            db,
            suggestion_id,
            REVIEWER,
            request.note,
        )
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidReviewActionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return {"event_id": event_id, "status": "note_added"}


@router.get("/{suggestion_id}/history")
def suggestion_history(
    suggestion_id: int,
    db: Session = Depends(get_db),
):
    try:
        events = get_review_history(db, suggestion_id)
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return [
        {
            "id": event.id,
            "event_type": event.event_type,
            "actor": event.actor,
            "reason": event.reason,
            "note": event.note,
            "created_at": event.created_at.isoformat(),
        }
        for event in events
    ]
