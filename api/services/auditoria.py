"""
Serviço de auditoria — ponto único para gravar eventos na trilha.

Centralizar aqui garante formato consistente e que NENHUMA imagem entre em
`detalhes` (LGPD). O commit é responsabilidade do chamador (normalmente
acontece junto com a transação do evento que está sendo auditado).
"""
from sqlalchemy.orm import Session

from models import EventoAuditoria, LogAuditoria


def registrar(
    db: Session,
    *,
    evento: EventoAuditoria,
    funcionario_id: int | None = None,
    usuario_rh_id: int | None = None,
    confianca: float | None = None,
    origem: str | None = None,
    ip_origem: str | None = None,
    detalhes: dict | None = None,
) -> LogAuditoria:
    log = LogAuditoria(
        evento=evento,
        funcionario_id=funcionario_id,
        usuario_rh_id=usuario_rh_id,
        confianca=confianca,
        origem=origem,
        ip_origem=ip_origem,
        detalhes=detalhes,
    )
    db.add(log)
    return log
