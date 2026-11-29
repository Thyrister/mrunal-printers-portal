from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.engine import make_url
from app.config import settings

import logging
logger = logging.getLogger(__name__)

try:
    db_url = make_url(settings.DATABASE_URL)
    logger.info(f"Connecting to DB at {db_url.host}:{db_url.port}/{db_url.database} as {db_url.username}")
except Exception as e:
    logger.error(f"Invalid DATABASE_URL: {e}")
    raise

engine = create_async_engine(
    db_url,
    echo=False,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=3600,
)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()
