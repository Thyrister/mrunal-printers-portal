from datetime import datetime
from pydantic import BaseModel


class NotificationOut(BaseModel):
    id: int
    title: str
    message: str
    type: str
    is_read: bool
    link: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True
