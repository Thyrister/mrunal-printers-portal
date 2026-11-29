from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.notification import Notification
from app.models.user import User


async def notify_user(db: AsyncSession, user_id: int, title: str, message: str, type: str = "info", link: str | None = None):
    """Create a notification for a specific user."""
    n = Notification(user_id=user_id, title=title, message=message, type=type, link=link)
    db.add(n)


async def notify_all_admins(db: AsyncSession, title: str, message: str, type: str = "info", link: str | None = None):
    """Create a notification for all admin users."""
    result = await db.execute(select(User).where(User.role == "admin", User.is_active == True))
    for u in result.scalars().all():
        db.add(Notification(user_id=u.id, title=title, message=message, type=type, link=link))
