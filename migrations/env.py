"""Alembic environment: tells Alembic which database and which tables to manage."""

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import get_settings
from app.database.database import sync_database_url
from app.database.models import Base

config = context.config
target_metadata = Base.metadata


def _url() -> str:
    # Tests and scripts can pass a URL explicitly; otherwise use the application's settings.
    return config.get_main_option("sqlalchemy.url") or sync_database_url(get_settings())


def run_migrations_offline() -> None:
    """Emit SQL to the console instead of touching a database."""
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,  # SQLite cannot alter tables in place; Alembic rebuilds them
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
