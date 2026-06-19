"""Schemas de relatório de jornada."""
from datetime import date, datetime

from pydantic import BaseModel

from models.enums import TipoRegistro


class MarcacaoItem(BaseModel):
    nsr: int
    tipo: TipoRegistro
    momento: datetime
    confianca: float


class DiaJornada(BaseModel):
    dia: date
    marcacoes: list[MarcacaoItem]
    # Total trabalhado no dia (formato HH:MM), somando pares entrada->saída.
    horas_trabalhadas: str
    # Sinaliza dia com nº ímpar de marcações (entrada sem saída, p. ex.).
    inconsistente: bool


class RelatorioJornada(BaseModel):
    funcionario_id: int
    funcionario_nome: str
    inicio: date
    fim: date
    dias: list[DiaJornada]
    total_periodo: str  # HH:MM somando todos os dias
