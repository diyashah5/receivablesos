from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from receivablesos.api.dependencies import get_db
from receivablesos.api.schemas import MatchingRunRequest
from receivablesos.importers.matching_service import run_matching

router = APIRouter(prefix="/matching", tags=["matching"])


@router.post("/run")
def run_matching_endpoint(
    request: MatchingRunRequest,
    db: Session = Depends(get_db),
):
    result = run_matching(
        db,
        date_window_days=request.date_window_days,
        force=request.force,
    )

    return {
        "transactions_evaluated": result.transactions_evaluated,
        "suggestions_created": result.suggestions_created,
    }
