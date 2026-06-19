"""
Router de registros de ponto.

- POST /registros/ponto      (dispositivo) grava ponto aplicando as regras
- POST /registros/auditoria  (dispositivo) registra evento sem ponto
- GET  /registros            (RH) consulta com filtros
- GET  /registros/integridade(admin) verifica a cadeia de hash do ledger
"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth.deps import exigir_dispositivo, exigir_papel, usuario_rh_atual
from database import get_db
from models import EventoAuditoria, Funcionario, PapelUsuario, RegistroPonto, UsuarioRH
from models.ledger import calcular_hash_registro
from schemas.registro import (
    EventoAuditoriaIn,
    PontoDispositivoIn,
    PontoResultado,
    RegistroOut,
)
from services import auditoria, ponto

router = APIRouter(prefix="/registros", tags=["registros"])


@router.post("/ponto", response_model=PontoResultado)
def registrar_ponto(
    dados: PontoDispositivoIn,
    db: Session = Depends(get_db),
    _: str = Depends(exigir_dispositivo),
):
    resultado = ponto.registrar_ponto(
        db,
        funcionario_id=dados.funcionario_id,
        confianca=dados.confianca,
        momento=dados.momento,
        origem=dados.origem,
    )
    db.commit()

    if not resultado.registrado:
        return PontoResultado(registrado=False, motivo=resultado.motivo)

    r = resultado.registro
    return PontoResultado(
        registrado=True, nsr=r.nsr, tipo=r.tipo, momento=r.momento
    )


@router.post("/auditoria", status_code=202)
def registrar_evento(
    dados: EventoAuditoriaIn,
    db: Session = Depends(get_db),
    _: str = Depends(exigir_dispositivo),
):
    """Eventos do dispositivo sem ponto: não identificado, baixa confiança."""
    auditoria.registrar(
        db,
        evento=dados.evento,
        funcionario_id=dados.funcionario_id,
        confianca=dados.confianca,
        origem=dados.origem,
        detalhes=dados.detalhes,
    )
    db.commit()
    return {"ok": True}


@router.get("", response_model=list[RegistroOut])
def listar(
    funcionario_id: int | None = None,
    inicio: datetime | None = None,
    fim: datetime | None = None,
    limite: int = Query(default=100, le=1000),
    offset: int = 0,
    db: Session = Depends(get_db),
    user: UsuarioRH = Depends(usuario_rh_atual),
):
    stmt = (
        select(RegistroPonto, Funcionario.nome)
        .join(Funcionario, Funcionario.id == RegistroPonto.funcionario_id)
    )
    if funcionario_id is not None:
        stmt = stmt.where(RegistroPonto.funcionario_id == funcionario_id)
    if inicio is not None:
        stmt = stmt.where(RegistroPonto.momento >= inicio)
    if fim is not None:
        stmt = stmt.where(RegistroPonto.momento <= fim)
    stmt = stmt.order_by(RegistroPonto.momento.desc()).limit(limite).offset(offset)

    saida = []
    for r, nome in db.execute(stmt).all():
        item = RegistroOut.model_validate(r)
        item.funcionario_nome = nome
        saida.append(item)
    return saida


@router.get("/integridade")
def verificar_integridade(
    db: Session = Depends(get_db),
    user: UsuarioRH = Depends(exigir_papel(PapelUsuario.ADMIN)),
):
    """
    Recalcula a cadeia de hash do ledger inteiro e aponta o 1º ponto de
    divergência, se houver. Prova de inalterabilidade para auditoria.
    """
    registros = db.scalars(
        select(RegistroPonto).order_by(RegistroPonto.nsr.asc())
    ).all()

    hash_anterior = None
    for r in registros:
        esperado = calcular_hash_registro(
            nsr=r.nsr, funcionario_id=r.funcionario_id, tipo=r.tipo.value,
            momento=r.momento, confianca=r.confianca, hash_anterior=hash_anterior,
        )
        if esperado != r.hash_registro or (r.hash_anterior or None) != hash_anterior:
            return {
                "integro": False,
                "quebra_no_nsr": r.nsr,
                "detalhe": "hash não confere — possível adulteração",
            }
        hash_anterior = r.hash_registro

    return {"integro": True, "total_registros": len(registros)}
