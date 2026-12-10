import os

from alembic import context
from sqlalchemy import create_engine

# Migrations run as the schema owner, never as the application role.
url = os.environ["HS_MIGRATION_DATABASE_URL"]

with create_engine(url).connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
