"""
Cálculo de jornada para relatórios.

A partir das marcações (ledger), agrupa por dia local e soma pares
entrada->saída. Dias com nº ímpar de marcações são sinalizados como
inconsistentes (ex.: esqueceu de bater a saída) em vez de "inventar" horário.
"""
from collections import defaultdict
from datetime import date, datetime
from zoneinfo import ZoneInfo

from config import settings
from models import RegistroPonto, TipoRegistro
from schemas.relatorio import DiaJornada, MarcacaoItem

_TZ = ZoneInfo(settings.TZ)


def _hhmm(segundos: int) -> str:
    h, resto = divmod(max(segundos, 0), 3600)
    m = resto // 60
    return f"{h:02d}:{m:02d}"


def montar_dias(registros: list[RegistroPonto]) -> tuple[list[DiaJornada], int]:
    """Recebe registros ORDENADOS por momento; devolve (dias, total_seg)."""
    por_dia: dict[date, list[RegistroPonto]] = defaultdict(list)
    for r in registros:
        dia_local = r.momento.astimezone(_TZ).date()
        por_dia[dia_local].append(r)

    dias: list[DiaJornada] = []
    total_periodo = 0

    for dia in sorted(por_dia):
        marcacoes = sorted(por_dia[dia], key=lambda r: r.momento)
        seg_dia = 0
        # Soma pares consecutivos (entrada, saída).
        for i in range(0, len(marcacoes) - 1, 2):
            entrada, saida = marcacoes[i], marcacoes[i + 1]
            seg_dia += int((saida.momento - entrada.momento).total_seconds())

        inconsistente = len(marcacoes) % 2 != 0
        total_periodo += seg_dia

        dias.append(
            DiaJornada(
                dia=dia,
                marcacoes=[
                    MarcacaoItem(
                        nsr=m.nsr, tipo=m.tipo, momento=m.momento, confianca=m.confianca
                    )
                    for m in marcacoes
                ],
                horas_trabalhadas=_hhmm(seg_dia),
                inconsistente=inconsistente,
            )
        )

    return dias, total_periodo


def total_str(segundos: int) -> str:
    return _hhmm(segundos)
