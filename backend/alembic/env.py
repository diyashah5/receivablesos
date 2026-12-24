
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool

from receivablesos.db.base import Base
from receivablesos.db.session import engine, settings

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)
import receivablesos.models
# Alembic uses this metadata to detect model changes.
target_metadata = Base.metadata

# Load the database URL from .env, not alembic.ini.
config.set_main_option(
    "sqlalchemy.url",
    settings.database_url.replace("%", "%%"),
)


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            poolclass=pool.NullPool,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

