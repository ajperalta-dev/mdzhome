from alembic import context
from sqlalchemy import create_engine, pool, text

from app.config import settings
from app.db import Base
from app import models


if context.is_offline_mode():
    context.configure(url=settings().migration_db_url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    connectable = create_engine(settings().migration_db_url, poolclass=pool.NullPool,
                                connect_args={'connect_timeout': 10, 'prepare_threshold': None})
    with connectable.connect() as connection:
        # No aplicar dos migraciones a la vez durante un rollout. URL directa.
        connection.execute(text('SELECT pg_advisory_lock(72104)'))
        connection.commit()
        try:
            context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
        finally:
            if connection.in_transaction():
                connection.rollback()
            connection.execute(text('SELECT pg_advisory_unlock(72104)'))
            connection.commit()
