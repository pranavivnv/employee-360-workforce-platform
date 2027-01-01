from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from app.core.config import get_settings
from app.db.database import engine
from app.models import Base  # Imports and registers all eleven model tables.


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
if settings.database_url:
    # ConfigParser treats percent signs as interpolation markers.
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

target_metadata = Base.metadata
MIGRATION_SCHEMA = "employee360"


def include_name(name: str, type_: str, parent_names: dict[str, str | None]) -> bool:
    """Limit schema-aware autogeneration to the application schema."""
    if type_ == "schema":
        return name == MIGRATION_SCHEMA
    if type_ == "table":
        return parent_names.get("schema_name") == MIGRATION_SCHEMA
    return True


def run_migrations_offline() -> None:
    url = settings.database_url
    if not url:
        raise RuntimeError("DATABASE_URL must be configured for Alembic migrations.")

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=include_name,
        version_table_schema=MIGRATION_SCHEMA,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Reuse the application's engine (pool_pre_ping and configured URL); do not
    # create a second engine or connect merely by importing this module.
    if engine is None:
        raise RuntimeError("DATABASE_URL must be configured for Alembic migrations.")

    with engine.connect() as connection:
        _run_with_connection(connection)


def _run_with_connection(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=include_name,
        version_table_schema=MIGRATION_SCHEMA,
    )

    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
