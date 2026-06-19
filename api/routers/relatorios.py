"""
Router de relatórios de jornada.

- GET /relatorios/jornada       JSON estruturado (frontend monta a tela)
- GET /relatorios/jornada.csv   exportação CSV (PDF é gerado no frontend)
"""
import csv
import io
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth.deps import usuario_rh_atual
from config import settings
from database import get_db
from models import EventoAuditoria, Funcionario, RegistroPonto, UsuarioRH
from schemas.relatorio import RelatorioJornada
from services import auditoria, jornada

router = APIRouter(prefix="/relatorios", tags=["relatorios"])

_TZ = ZoneInfo(settings.TZ)


def _carregar(db: Session, funcionario_id: int, inicio: date, fim: date):
    f = db.get(Funcionario, funcionario_id)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Funcionário não encontrado")

    # Converte o intervalo [inicio, fim] (datas locais) para limites aware.
    ini_dt = datetime.combine(inicio, time.min, tzinfo=_TZ)
    fim_dt = datetime.combine(fim, time.max, tzinfo=_TZ)

    registros = db.scalars(
        select(RegistroPonto)
        .where(
            RegistroPonto.funcionario_id == funcionario_id,
            RegistroPonto.momento >= ini_dt,
            RegistroPonto.momento <= fim_dt,
        )
        .order_by(RegistroPonto.momento.asc())
    ).all()
    return f, registros


@router.get("/jornada", response_model=RelatorioJornada)
def jornada_json(
    funcionario_id: int,
    inicio: date,
    fim: date,
    request: Request,
    db: Session = Depends(get_db),
    user: UsuarioRH = Depends(usuario_rh_atual),
):
    f, registros = _carregar(db, funcionario_id, inicio, fim)
    dias, total_seg = jornada.montar_dias(registros)

    auditoria.registrar(
        db, evento=EventoAuditoria.ACESSO_RELATORIO,
        funcionario_id=funcionario_id, usuario_rh_id=user.id,
        ip_origem=request.client.host if request.client else None,
        detalhes={"inicio": inicio.isoformat(), "fim": fim.isoformat()},
    )
    db.commit()

    return RelatorioJornada(
        funcionario_id=f.id, funcionario_nome=f.nome,
        inicio=inicio, fim=fim, dias=dias,
        total_periodo=jornada.total_str(total_seg),
    )


@router.get("/jornada.csv")
def jornada_csv(
    funcionario_id: int,
    inicio: date,
    fim: date,
    request: Request,
    db: Session = Depends(get_db),
    user: UsuarioRH = Depends(usuario_rh_atual),
):
    f, registros = _carregar(db, funcionario_id, inicio, fim)
    dias, total_seg = jornada.montar_dias(registros)

    auditoria.registrar(
        db, evento=EventoAuditoria.ACESSO_RELATORIO,
        funcionario_id=funcionario_id, usuario_rh_id=user.id,
        ip_origem=request.client.host if request.client else None,
        detalhes={"formato": "csv", "inicio": inicio.isoformat(), "fim": fim.isoformat()},
    )
    db.commit()

    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Funcionário", f.nome])
    w.writerow(["Período", f"{inicio} a {fim}"])
    w.writerow([])
    w.writerow(["Dia", "Marcações", "Horas trabalhadas", "Inconsistente"])
    for d in dias:
        marc = " | ".join(
            f"{m.tipo.value} {m.momento.astimezone(_TZ).strftime('%H:%M')}"
            for m in d.marcacoes
        )
        w.writerow([d.dia.isoformat(), marc, d.horas_trabalhadas, "sim" if d.inconsistente else ""])
    w.writerow([])
    w.writerow(["Total do período", jornada.total_str(total_seg)])

    buf.seek(0)
    nome_arq = f"jornada_{f.cpf}_{inicio}_{fim}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{nome_arq}"'},
    )
