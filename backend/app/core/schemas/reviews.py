from pydantic import BaseModel


class ReviewRequest(BaseModel):
    status: str  # "approved" | "rejected" | "skipped"
    notes: str | None = None
    reviewer: str = "user"
