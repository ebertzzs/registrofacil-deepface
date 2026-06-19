"""
Conexão com o banco e infra do SQLAlchemy.

Expõe:
  - engine       : conexão com o PostgreSQL
  - SessionLocal : fábrica de sessões
  - Base         : classe base declarativa dos models
  - get_db()     : dependency do FastAPI (abre/fecha sessão por request)
"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from config import settings

# pool_pre_ping=True: testa a conexão antes de usar, evitando erros após o
# Postgres reciclar conexões ociosas (comum em produção).
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    """Base declarativa de todos os models (SQLAlchemy 2.x style)."""


def get_db() -> Generator:
    """Dependency: fornece uma sessão por request e garante o fechamento."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
