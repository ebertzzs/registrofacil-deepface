"""
Registro de ponto — LEDGER INALTERÁVEL (append-only).

Conformidade MTE 671/2021:
  - Inalterabilidade garantida em DUAS camadas:
      1) Trigger no banco que BLOQUEIA UPDATE e DELETE (ver migration).
      2) Encadeamento de hash (hash_registro depende do hash_anterior),
         tornando qualquer adulteração detectável — se alguém alterar um
         registro direto no banco, a cadeia "quebra" e a verificação acusa.
  - NSR (Número Sequencial de Registro): sequência monotônica, exigida no
    formato de arquivo do ponto eletrônico.
  - Timestamp com timezone confiável (gravado pelo servidor, não pelo cliente).

A função de cálculo do hash vive em models/ledger.py para ser usada tanto na
gravação (router) quanto na verificação de integridade.
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.enums import TipoRegistro


class RegistroPonto(Base):
    __tablename__ = "registros_ponto"

    id: Mapped[int] = mapped_column(primary_key=True)

    # NSR — número sequencial de registro (monotônico, único).
    nsr: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)

    funcionario_id: Mapped[int] = mapped_column(
        ForeignKey("funcionarios.id"), index=True, nullable=False
    )
    tipo: Mapped[TipoRegistro] = mapped_column(
        Enum(TipoRegistro, name="tipo_registro",
             values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )

    # Momento do ponto (hora confiável do servidor, com timezone).
    momento: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    # Confiança do reconhecimento que originou o registro (0–1).
    confianca: Mapped[float] = mapped_column(Float, nullable=False)
    # Origem do registro (id do dispositivo/câmera/servidor local).
    origem: Mapped[str | None] = mapped_column(String(80))

    # --- Cadeia de integridade ---
    hash_anterior: Mapped[str | None] = mapped_column(String(64))   # sha256 hex
    hash_registro: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)

    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    funcionario: Mapped["Funcionario"] = relationship(back_populates="registros")  # noqa: F821
