"""Usuário do painel do RH (autenticação JWT)."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, String, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.enums import PapelUsuario


class UsuarioRH(Base):
    __tablename__ = "usuarios_rh"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)

    # Guardamos APENAS o hash bcrypt da senha, nunca a senha em texto.
    senha_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    papel: Mapped[PapelUsuario] = mapped_column(
        # values_callable: grava o VALOR do enum ("admin"/"rh"), não o nome,
        # para casar com o tipo criado no Postgres pela migration.
        Enum(PapelUsuario, name="papel_usuario",
             values_callable=lambda e: [m.value for m in e]),
        default=PapelUsuario.RH,
        nullable=False,
    )
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
