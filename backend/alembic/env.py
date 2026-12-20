from alembic import context
from sqlalchemy import create_engine, URL
from app.config import settings

with create_engine(URL.create("sqlite", database=settings.database_path)).connect() as conn:
    context.configure(connection=conn)
    with context.begin_transaction():
        context.run_migrations()
