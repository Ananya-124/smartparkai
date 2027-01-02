from alembic import context
from sqlalchemy import create_engine, pool
from app.db.base import Base
from app.db import models  # noqa: F401
from app.db import recordings  # noqa: F401
from app.db import my_parking  # noqa: F401
from app.db.session import postgres_url

config = context.config
target_metadata = Base.metadata
MIGRATION_STATEMENT_TIMEOUT_MS = 300_000


def set_migration_statement_timeout(connection):
    """Set a five-minute timeout on this Alembic connection only."""
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql(
            f"SET statement_timeout = {MIGRATION_STATEMENT_TIMEOUT_MS}"
        )
        # SET is session-scoped. Commit it before Alembic starts its migration
        # transaction; the setting disappears when this NullPool connection closes.
        connection.commit()


def run_migrations_offline():
    context.configure(url=postgres_url(), target_metadata=target_metadata,
                      literal_binds=True, dialect_opts={"paramstyle": "named"},
                      compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    # Tests explicitly supply a SQLite connection. Normal runs use Supabase.
    supplied = config.attributes.get("connection")
    if supplied is not None:
        context.configure(connection=supplied, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = create_engine(postgres_url(), poolclass=pool.NullPool, hide_parameters=True,
                           connect_args={"connect_timeout": 5, "prepare_threshold": None})
    try:
        with engine.connect() as connection:
            set_migration_statement_timeout(connection)
            context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
