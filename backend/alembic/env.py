from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import get_settings
import app.models  # noqa: F401  # Ensures all ORM models register on Base.metadata
from app.models.base import Base

# Alembic Config object providing access to values within alembic.ini.
config = context.config

# Configure Python logging from alembic.ini.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Target metadata for Alembic 'autogenerate' support.
target_metadata = Base.metadata


def _resolve_database_url() -> str:
    """Resolve the database URL without passing URL-encoded '%' characters through configparser."""
    attribute_url = config.attributes.get("database_url")
    if isinstance(attribute_url, str) and attribute_url:
        return attribute_url

    configured_url = config.get_main_option("sqlalchemy.url")
    if configured_url:
        return configured_url

    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set it in your environment or .env file before running Alembic."
        )
    return settings.database_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    context.configure(
        url=_resolve_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connectable = create_engine(
        _resolve_database_url(),
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
