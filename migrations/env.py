import os

from alembic import context
from sqlalchemy import create_engine

import app.models.booking  # noqa: F401
from app.db.base import Base

url = os.environ["DATABASE_URL"]
if context.is_offline_mode():
    context.configure(url=url, literal_binds=True, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_engine(url).connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            version_table_schema=os.getenv("ALEMBIC_SCHEMA"),
        )
        with context.begin_transaction():
            context.run_migrations()
