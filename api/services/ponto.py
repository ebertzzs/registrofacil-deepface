"""
Núcleo do registro de ponto.

Aplica as regras de negócio e grava no ledger inalterável:
  - intervalo mínimo entre registros do mesmo funcionário (anti-duplicidade);
  - alternância entrada/saída (1º do dia = entrada, 2º = saída, ...);
  - NSR sequencial + encadeamento de hash.

Concorrência: o append no ledger é serializado por um advisory lock
transacional do Postgres (pg_advisory_xact_lock). Isso garante que dois
reconhecimentos simultâneos não "cruzem" o cálculo de hash_anterior nem o NSR.
O throughput de um relógio de ponto é baixo, então serializar é aceitável.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from config import settings
from models import EventoAuditoria, Funcionario, RegistroPonto, TipoRegistro
from models.ledger import calcular_hash_registro
from services import auditoria

# Chave arbitrária e fixa para o advisory lock do ledger de ponto.
_LOCK_LEDGER = 717_2021

_TZ = ZoneInfo(settings.TZ)


class ResultadoPonto:
    def __init__(self, registrado: bool, *, motivo=None, registro=None):
        self.registrado = registrado
        self.motivo = motivo
        self.registro = registro


def registrar_ponto(
    db: Session,
    *,
    funcionario_id: int,
    confianca: float,
    momento: datetime | None = None,
    origem: str | None = None,
) -> ResultadoPonto:
    """
    Tenta registrar um ponto. Retorna ResultadoPonto. NÃO faz commit —
    o chamador (router) commita após auditar.
    """
    momento = _normalizar(momento)

    funcionario = db.get(Funcionario, funcionario_id)
    if funcionario is None or not funcionario.ativo:
        auditoria.registrar(
            db, evento=EventoAuditoria.NAO_IDENTIFICADO,
            confianca=confianca, origem=origem,
            detalhes={"motivo": "funcionario_inexistente_ou_inativo",
                      "funcionario_id": funcionario_id},
        )
        return ResultadoPonto(False, motivo="funcionario inexistente ou inativo")

    # Serializa o append do ledger.
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_LEDGER})

    # --- Regra: intervalo mínimo ---
    ultimo = db.scalar(
        select(RegistroPonto)
        .where(RegistroPonto.funcionario_id == funcionario_id)
        .order_by(RegistroPonto.momento.desc())
        .limit(1)
    )
    if ultimo is not None:
        delta = momento - ultimo.momento
        if delta < timedelta(minutes=settings.MIN_INTERVAL_MINUTES):
            auditoria.registrar(
                db, evento=EventoAuditoria.REGISTRO_IGNORADO_INTERVALO,
                funcionario_id=funcionario_id, confianca=confianca, origem=origem,
                detalhes={"intervalo_min": settings.MIN_INTERVAL_MINUTES,
                          "desde_ultimo_seg": int(delta.total_seconds())},
            )
            return ResultadoPonto(
                False,
                motivo=f"intervalo menor que {settings.MIN_INTERVAL_MINUTES} min",
            )

    # --- Regra: alternância entrada/saída (por dia local) ---
    tipo = _proximo_tipo(db, funcionario_id, momento)

    # --- NSR + hash encadeado ---
    nsr = db.scalar(select(func.nextval("registros_ponto_nsr_seq")))
    hash_anterior = db.scalar(
        select(RegistroPonto.hash_registro)
        .order_by(RegistroPonto.nsr.desc())
        .limit(1)
    )
    hash_registro = calcular_hash_registro(
        nsr=nsr, funcionario_id=funcionario_id, tipo=tipo.value,
        momento=momento, confianca=confianca, hash_anterior=hash_anterior,
    )

    registro = RegistroPonto(
        nsr=nsr,
        funcionario_id=funcionario_id,
        tipo=tipo,
        momento=momento,
        confianca=confianca,
        origem=origem,
        hash_anterior=hash_anterior,
        hash_registro=hash_registro,
    )
    db.add(registro)
    db.flush()  # garante id/persistência antes de auditar

    auditoria.registrar(
        db, evento=EventoAuditoria.REGISTRO_CRIADO,
        funcionario_id=funcionario_id, confianca=confianca, origem=origem,
        detalhes={"nsr": nsr, "tipo": tipo.value},
    )
    return ResultadoPonto(True, registro=registro)


def _proximo_tipo(db: Session, funcionario_id: int, momento: datetime) -> TipoRegistro:
    """Alterna pelo nº de marcações do funcionário NO DIA local do `momento`."""
    dia_local = momento.astimezone(_TZ).date()
    inicio = datetime.combine(dia_local, datetime.min.time(), tzinfo=_TZ)
    fim = inicio + timedelta(days=1)
    qtd_hoje = db.scalar(
        select(func.count(RegistroPonto.id)).where(
            RegistroPonto.funcionario_id == funcionario_id,
            RegistroPonto.momento >= inicio,
            RegistroPonto.momento < fim,
        )
    )
    return TipoRegistro.ENTRADA if qtd_hoje % 2 == 0 else TipoRegistro.SAIDA


def _normalizar(momento: datetime | None) -> datetime:
    """Garante datetime timezone-aware; sem tz, assume UTC do servidor."""
    if momento is None:
        return datetime.now(timezone.utc)
    if momento.tzinfo is None:
        return momento.replace(tzinfo=timezone.utc)
    return momento
