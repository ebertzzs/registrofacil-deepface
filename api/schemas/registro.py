"""Schemas de registro de ponto e eventos de auditoria do dispositivo."""
from datetime import datetime

from pydantic import BaseModel, Field

from models.enums import EventoAuditoria, TipoRegistro


class PontoDispositivoIn(BaseModel):
    """
    Payload enviado pelo SERVIDOR LOCAL (worker) quando RECONHECE alguém.
    O tipo (entrada/saída) NÃO vem do dispositivo — é decidido pela API
    (alternância). A API também aplica o intervalo mínimo.
    """
    funcionario_id: int
    confianca: float = Field(ge=0.0, le=1.0)
    # Momento do reconhecimento (hora do servidor local). Se ausente, a API usa now().
    momento: datetime | None = None
    origem: str | None = None  # id do dispositivo/câmera


class PontoResultado(BaseModel):
    """Resposta ao dispositivo após tentar registrar o ponto."""
    registrado: bool
    motivo: str | None = None     # quando registrado=False (ex.: intervalo)
    nsr: int | None = None
    tipo: TipoRegistro | None = None
    momento: datetime | None = None


class EventoAuditoriaIn(BaseModel):
    """
    Payload do dispositivo para eventos SEM registro de ponto:
    face não identificada ou confiança abaixo do mínimo.
    """
    evento: EventoAuditoria
    funcionario_id: int | None = None
    confianca: float | None = None
    origem: str | None = None
    detalhes: dict | None = None


class RegistroOut(BaseModel):
    """Registro de ponto exibido no painel / consulta do funcionário."""
    id: int
    nsr: int
    funcionario_id: int
    funcionario_nome: str | None = None
    tipo: TipoRegistro
    momento: datetime
    confianca: float
    origem: str | None
    hash_registro: str

    model_config = {"from_attributes": True}
