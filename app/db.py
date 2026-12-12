from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session
from sqlalchemy.pool import NullPool

from .config import settings


class Base(DeclarativeBase):
    pass


@lru_cache
def engine():
    config = settings()
    options = {'poolclass': NullPool} if config.db_pool_mode == 'null' else {
        'pool_size': config.db_pool_size, 'max_overflow': 1, 'pool_timeout': 10}
    return create_engine(config.db_url, pool_pre_ping=True, **options,
                         connect_args={'connect_timeout': 10, 'prepare_threshold': None})


@lru_cache
def worker_engine():
    # El lock de sesión requiere URL directa o pool en modo sesión, no transacción.
    return create_engine(settings().worker_db_url, poolclass=NullPool, pool_pre_ping=True,
                         connect_args={'connect_timeout': 10, 'prepare_threshold': None})


def get_db():
    with Session(engine()) as db:
        yield db
