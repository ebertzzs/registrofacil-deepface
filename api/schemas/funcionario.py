"""Schemas de funcionário (cadastro, saída, leitura) e encodings."""
from datetime import date, datetime

from pydantic import BaseModel, field_validator


class FuncionarioCreate(BaseModel):
    nome: str
    cpf: str
    matricula: str | None = None
    email: str | None = None
    cargo: str | None = None
    data_admissao: date | None = None

    # LGPD: consentimento expresso é OBRIGATÓRIO no cadastro.
    consentimento_lgpd: bool
    consentimento_versao: str

    @field_validator("cpf")
    @classmethod
    def cpf_somente_digitos(cls, v: str) -> str:
        digitos = "".join(c for c in v if c.isdigit())
        if len(digitos) != 11:
            raise ValueError("CPF deve ter 11 dígitos")
        return digitos

    @field_validator("consentimento_lgpd")
    @classmethod
    def exige_consentimento(cls, v: bool) -> bool:
        if v is not True:
            raise ValueError(
                "Cadastro biométrico exige consentimento expresso (LGPD)."
            )
        return v


class FuncionarioOut(BaseModel):
    id: int
    nome: str
    cpf: str
    matricula: str | None
    email: str | None
    cargo: str | None
    ativo: bool
    data_admissao: date | None
    data_desligamento: date | None
    consentimento_lgpd: bool
    consentimento_em: datetime | None
    qtd_encodings: int = 0

    model_config = {"from_attributes": True}


class EncodingOut(BaseModel):
    """Encoding entregue ao servidor local (worker baixa para reconhecer)."""
    funcionario_id: int
    nome: str | None = None
    vetor: list[float]
    dimensao: int
    modelo: str


class EncodingResultado(BaseModel):
    """Resposta do cadastro de encoding a partir de uma foto."""
    encoding_id: int
    funcionario_id: int
    dimensao: int
    modelo: str
