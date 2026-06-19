"""
Log de auditoria.

Registra TODO evento relevante de segurança e de reconhecimento — inclusive
faces NÃO identificadas (exigência do projeto e boa prática LGPD). É um log
append-only, mas sem cadeia de hash (não é peça de ponto; serve para trilha
de auditoria e investigação).

LGPD: aqui também NÃO guardamos imagem. Em `detalhes` vão apenas metadados
(confiança, origem, motivo), nunca o frame.
"""
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.enums import EventoAuditoria


class LogAuditoria(Base):
    __tablename__ = "logs_auditoria"

    id: Mapped[int] = mapped_column(primary_key=True)
    evento: Mapped[EventoAuditoria] = mapped_column(
        Enum(EventoAuditoria, name="evento_auditoria",
             values_callable=lambda e: [m.value for m in e]),
        index=True, nullable=False,
    )

    # Pode ser nulo: face não identificada ou evento de sistema sem funcionário.
    funcionario_id: Mapped[int | None] = mapped_column(
        ForeignKey("funcionarios.id"), index=True
    )
    # Pode ser nulo: usuário do RH em eventos de login.
    usuario_rh_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios_rh.id"), index=True
    )

    confianca: Mapped[float | None] = mapped_column(Float)
    origem: Mapped[str | None] = mapped_column(String(80))   # device/câmera
    ip_origem: Mapped[str | None] = mapped_column(String(45))  # IPv4/IPv6
    detalhes: Mapped[dict | None] = mapped_column(JSONB)     # metadados extras

    momento: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )
