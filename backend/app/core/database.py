from collections.abc import Generator
from functools import lru_cache
import logging

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings

logger = logging.getLogger("resolvemate.database")


def create_db_engine(
    database_url: str,
    *,
    echo: bool = False,
    pool_size: int = 5,
    max_overflow: int = 10,
    pool_timeout: int = 30,
    pool_recycle: int = 1800,
) -> Engine:
    """Create a configured SQLAlchemy 2.0 Engine with connection pooling."""
    return create_engine(
        database_url,
        echo=echo,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_recycle=pool_recycle,
    )


@lru_cache(maxsize=4)
def get_cached_engine(
    database_url: str,
    echo: bool,
    pool_size: int,
    max_overflow: int,
    pool_timeout: int,
    pool_recycle: int,
) -> Engine:
    """Return a cached Engine per configuration tuple to reuse the connection pool."""
    return create_db_engine(
        database_url,
        echo=echo,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_recycle=pool_recycle,
    )


def get_engine(settings: Settings | None = None) -> Engine:
    """Return the application SQLAlchemy Engine, raising if DATABASE_URL is unset."""
    active_settings = settings or get_settings()
    if not active_settings.database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set it in your environment or .env file."
        )
    return get_cached_engine(
        active_settings.database_url,
        active_settings.db_echo,
        active_settings.db_pool_size,
        active_settings.db_max_overflow,
        active_settings.db_pool_timeout,
        active_settings.db_pool_recycle,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a SQLAlchemy 2.0 Session factory bound to the given Engine."""
    return sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """Yield a database Session per request and close it cleanly afterward."""
    session_factory = create_session_factory(get_engine())
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def check_database_connection(engine: Engine) -> bool:
    """Verify database connectivity by executing a lightweight SELECT 1 query."""
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1")).scalar_one()
        return result == 1
    except SQLAlchemyError as exc:
        logger.warning("Database connectivity check failed: %s", exc)
        return False
