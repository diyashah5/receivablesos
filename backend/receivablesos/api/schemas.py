from typing import Literal

from pydantic import BaseModel, Field


class MatchingRunRequest(BaseModel):
    date_window_days: int = Field(default=3, ge=0)
    force: bool = False


class RejectRequest(BaseModel):
    reason: Literal[
        "wrong_amount",
        "wrong_customer",
        "wrong_receipt",
        "duplicate",
        "other",
    ]
    note: str | None = None


class NoteRequest(BaseModel):
    note: str = Field(min_length=1)
