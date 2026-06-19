"""
Funcionário cadastrado no sistema.

LGPD: o registro carrega os campos de consentimento (expresso, com data e
versão da política) e a finalidade é fixa (controle de jornada). A imagem
capturada NUNCA é armazenada — apenas os encodings (tabela separada).
"""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class Funcionario(Base):
    __tablename__ = "funcionarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    cpf: Mapped[str] = mapped_column(String(11), unique=True, index=True, nullable=False)
    matricula: Mapped[str | None] = mapped_column(String(30), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(255))
    cargo: Mapped[str | None] = mapped_column(String(120))

    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    data_admissao: Mapped[date | None] = mapped_column(Date)
    data_desligamento: Mapped[date | None] = mapped_column(Date)

    # --- Consentimento LGPD (obrigatório no cadastro) ---
    consentimento_lgpd: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consentimento_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Versão/identificador do texto da política aceito (rastreabilidade).
    consentimento_versao: Mapped[str | None] = mapped_column(String(50))
    finalidade: Mapped[str] = mapped_column(
        Text, default="Controle de jornada de trabalho (ponto eletrônico).",
        nullable=False,
    )

    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
        nullable=False,
    )

    # Um funcionário pode ter vários encodings (fotos/ângulos diferentes).
    encodings: Mapped[list["EncodingFacial"]] = relationship(  # noqa: F821
        back_populates="funcionario", cascade="all, delete-orphan"
    )
    registros: Mapped[list["RegistroPonto"]] = relationship(  # noqa: F821
        back_populates="funcionario"
    )
